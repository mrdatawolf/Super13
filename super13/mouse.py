# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A Redragon M908 Impact mouse whose light joins in with easter eggs.

The mouse has no way to change its light for a moment: every change is saved in
its own memory, which wears out in the end. So an opening makes just two
changes, to one of the mouse's own effects and back, and only the first few
openings or rare achievements each day do. Nothing but the light's color, effect and speed is ever
written: not the buttons, DPI or profiles.

What it was like before is kept in a file until it's been put back, in case
super13 is stopped or the mouse is unplugged in between.

The commands were worked out by the OpenRGB and mouse_m908 projects.
"""
import datetime
import fcntl
import glob
import json
import os

from .lightworker import LightWorker
from .workers import WORKERS, log

ID = "000004D9:0000FC4D"            # only this model: others keep things in other places
SETTINGS_PAGE = b"\x06\xa0\xff"     # in the descriptor of the part that takes commands
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                     "super13", "mouse.json")
PER_DAY = 3             # openings

REPORT, SIZE = 2, 16
READ, WRITE, APPLY = 0xF2, 0xF3, bytes((REPORT, 0xF1, 0x02, 0x04)) + bytes(12)
PROFILE = 0x002C        # where the number of the profile in use is
PROFILES = 5
LIGHT = 0x0449          # the first profile's light: red, green, blue, kind, speed, effect
LIGHT_STEP = 8          # from one profile's to the next
LIGHT_SIZE = 6

# (kind, effect), as the mouse has them
BREATHING, FLASHING, MANY_COLORS = (1, 0x04), (1, 0x10), (1, 0x01)
GOLD = bytes((255, 170, 0))
# What goes with each transition: its effect, its color, and whether the
# module's own color is used instead if it has one.
EFFECTS = {
    "scroll": (BREATHING, GOLD, True),
    "rain": (BREATHING, bytes((0, 90, 255)), False),
    "lightning": (FLASHING, bytes((190, 180, 255)), False),
    "blossoms": (BREATHING, bytes((255, 60, 130)), False),
    "kunai": (FLASHING, bytes((0, 80, 255)), False),
    "web": (BREATHING, bytes((255, 0, 0)), False),
    "webbing": (BREATHING, bytes((255, 255, 255)), True),
    "sand": (BREATHING, bytes((255, 110, 10)), False),
    "speed": (FLASHING, bytes((95, 232, 60)), True),
    "beam": (BREATHING, GOLD, False),
    "pullback": (MANY_COLORS, bytes((255, 20, 120)), False),
    "inscription": (BREATHING, bytes((255, 130, 20)), False),
    "katana": (BREATHING, bytes((255, 0, 0)), False),
    "trunk": (BREATHING, GOLD, True),
    "montage": (BREATHING, GOLD, True),
    "breath": (BREATHING, bytes((20, 140, 255)), False),
    "gust": (BREATHING, bytes((255, 10, 5)), False),
    "overwrite": (BREATHING, bytes((0, 230, 90)), True),
    "slime": (BREATHING, bytes((70, 255, 10)), False),
    "": (BREATHING, GOLD, True),
}


def find():
    """The mouse's device file, or None."""
    for path in sorted(glob.glob("/sys/class/hidraw/*")):
        try:
            with open(f"{path}/device/uevent") as f:
                if ID not in f.read():
                    continue
            with open(f"{path}/device/report_descriptor", "rb") as f:
                if SETTINGS_PAGE in f.read():
                    return "/dev/" + os.path.basename(path)
        except OSError:
            pass
    return None


def _ioctl(number, size):
    return 3 << 30 | size << 16 | ord("H") << 8 | number


class Mouse:
    """The mouse's light. Raises OSError if the mouse goes away or makes no sense."""

    def __init__(self, path):
        self._fd = os.open(path, os.O_RDWR)

    def close(self):
        os.close(self._fd)

    def _send(self, report):
        fcntl.ioctl(self._fd, _ioctl(6, SIZE), report)      # HIDIOCSFEATURE

    def _receive(self):
        reply = bytearray(SIZE)
        reply[0] = REPORT
        fcntl.ioctl(self._fd, _ioctl(7, SIZE), reply)       # HIDIOCGFEATURE
        return bytes(reply)

    def _read(self, address, size):
        def once():
            self._send(bytes((REPORT, READ, address & 255, address >> 8, size)) + bytes(SIZE - 5))
            reply = self._receive()
            if reply[0] != REPORT or reply[4] != size:
                raise OSError("the mouse gave an answer that makes no sense")
            return reply[8:8 + size]
        data = once()
        if once() != data:      # what's read gets written back later, so be sure
            raise OSError("the mouse gave two different answers")
        return data

    def profile(self):
        number = self._read(PROFILE, 1)[0]
        if number >= PROFILES:
            raise OSError(f"the mouse says it's using profile {number + 1}, which it doesn't have")
        return number

    def light(self, profile):
        return self._read(LIGHT + LIGHT_STEP * profile, LIGHT_SIZE)

    def set_light(self, profile, light):
        if not 0 <= profile < PROFILES or len(light) != LIGHT_SIZE:
            raise ValueError("not a light setting")
        address = LIGHT + LIGHT_STEP * profile
        self._send(bytes((REPORT, WRITE, address & 255, address >> 8, LIGHT_SIZE, 0, 0, 0)) + light + bytes(2))
        self._send(APPLY)


def today():
    return datetime.date.today().isoformat()


class State:
    """What has to be remembered even if super13 stops: how many openings
    there have been today, and what to put back."""

    def __init__(self, path=None):
        self.path = path or STATE
        self.day, self.count, self.undo = "", 0, None
        try:
            with open(self.path) as f:
                data = json.load(f)
            self.day, self.count = str(data["day"]), int(data["count"])
            if data["undo"]:
                profile, before, ours = data["undo"]
                before, ours = bytes.fromhex(before), bytes.fromhex(ours)
                if profile in range(PROFILES) and len(before) == len(ours) == LIGHT_SIZE:
                    self.undo = profile, before, ours
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as e:
            log(f"mouse: can't use {self.path}: {e}")

    def save(self):
        undo = self.undo and [self.undo[0], self.undo[1].hex(), self.undo[2].hex()]
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(f"{self.path}.tmp", "w") as f:
            json.dump({"day": self.day, "count": self.count, "undo": undo}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f"{self.path}.tmp", self.path)

    def left(self):
        return PER_DAY - (self.count if self.day == today() else 0)

    def use(self):
        if self.day != today():
            self.day, self.count = today(), 0
        self.count += 1


class MouseWorker(LightWorker):
    type = "redragon"
    plain_games = plain_notices = False     # they would use up the day's openings

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self._path = None
        self._mouse = None
        self._state = State()
        self._done = None       # the opening that's been dealt with

    def _connect(self):
        self._path = find()
        if not self._path:
            raise OSError("no Redragon M908 mouse found")
        self._mouse = Mouse(self._path)
        self._restore()         # if it was left as an opening had it

    def _play(self, opening, now):
        # The mouse animates its effect by itself, so there's one thing to do.
        if opening is not self._done:
            self._done = opening
            if self._state.left() > 0:
                self._change(opening)
        return max(0.05, min(0.5, opening.started + opening.end - now))

    def _change(self, opening):
        effect, color, own = EFFECTS.get(opening.transition, EFFECTS[""])
        profile = self._mouse.profile()
        before = self._mouse.light(profile)
        color = opening.color if own and opening.color else color
        ours = color + bytes((effect[0], before[4], effect[1]))
        if ours == before:
            return
        self._state.use()
        self._state.undo = profile, before, ours
        self._state.save()      # first: if this fails, the mouse isn't touched
        self._mouse.set_light(profile, ours)

    def _restore(self):
        if not self._state.undo:
            return
        profile, before, ours = self._state.undo
        # If it isn't as we left it, someone has chosen something else since.
        if self._mouse.light(profile) == ours:
            self._mouse.set_light(profile, before)
        self._state.undo = None
        self._state.save()

    @property
    def resting(self):
        """Whether it has done its share for today."""
        return self._state.left() <= 0

    def _where(self):
        return self._path

    def _close(self):
        super()._close()
        if self._mouse:
            mouse, self._mouse = self._mouse, None
            mouse.close()


WORKERS["redragon"] = MouseWorker
