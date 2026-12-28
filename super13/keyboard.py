# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A Razer keyboard whose lights join in with easter eggs.

It uses the files that OpenRazer's kernel driver has for each keyboard; its
background service isn't needed. The lights are only touched during an
opening, and afterwards get the lighting chosen in the settings.
"""
import glob
import os

from . import lights, openings
from .screens.transitions import TRANSITIONS
from .sources.media import POLL_TIME
from .workers import WORKERS, Worker

DRIVER = "/sys/bus/hid/drivers/razerkbd"
ROWS, COLUMNS = 6, 22
FRAME_TIME = 0.06       # sending one takes a Cynosa Chroma 0.055 seconds


def find():
    """The folder with the lights' files, or None."""
    return next((os.path.dirname(p) for p in sorted(glob.glob(f"{DRIVER}/*/matrix_custom_frame"))), None)


def rgb(color):
    return bytes.fromhex(color[1:])


class KeyboardWorker(Worker):
    type = "razer"
    shows_pictures = False

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self._folder = None
        self._after = None          # the lighting to go back to
        self._entries = []
        self._playing_id = None     # what the last opening was for
        self._waiting = False       # for the track to start playing
        self._opening = None        # what lights.frame() needs, and when it started

    # ---------------------------------------------- the keyboard

    def _write(self, name, data):
        # One write() is one command to the driver, so it can't be buffered.
        fd = os.open(os.path.join(self._folder, name), os.O_WRONLY)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)

    def _draw(self, keys):
        width = COLUMNS * 3
        self._write("matrix_custom_frame", b"".join(
            bytes((row, 0, COLUMNS - 1)) + keys[row * width:(row + 1) * width] for row in range(ROWS)))
        self._write("matrix_effect_custom", b"1")

    def _restore(self):
        if self._after == "off":
            self._write("matrix_effect_none", b"1")
        elif openings.COLOR.fullmatch(self._after):
            self._write("matrix_effect_static", rgb(self._after))
        else:
            self._write(f"matrix_effect_{self._after}", b"1")

    # ---------------------------------------------- the worker thread

    def _load(self, settings, sources):
        self._sources = sources
        self._entries = [{**e, **openings.prepare(e)} for e in settings["nowplaying"]["eggs"]]
        self._playing_id = None     # play the opening again, as other displays do
        before, self._after = self._after, self.options["after"]
        if self.is_open and before != self._after and not self._opening:
            self._restore()         # so that a new choice can be seen

    def _step(self, now):
        if not self.is_open:
            self._folder = find()
            if not self._folder:
                raise OSError("no Razer keyboard found, or OpenRazer's driver isn't installed")
            self.is_open = True
            self._last_error = None
        self._look(now)
        if self._opening:
            started, *timing = self._opening
            if now - started < timing[3]:
                self._showing("lights")
                transition, start, length, end, color = timing
                self._draw(lights.frame(ROWS, COLUMNS, transition, now - started, start, length, end, color))
                return FRAME_TIME
            self._end()
        self._showing("nothing")
        return POLL_TIME

    def _look(self, now):
        """Start an opening if there's a new track that has one."""
        media, _ = self._sources.media.get(now)
        if not media:
            self._playing_id = None
            self._end()
            return
        entry, name = openings.find(self._entries, media)
        playing = openings.playing_id(media, entry)
        if playing != self._playing_id:
            self._playing_id, self._waiting = playing, True
            self._end()
        if self._waiting and media["status"] == "Playing":     # it may have been loading
            self._waiting = False
            self._opening = self._plan(entry, name, now) if entry else None

    def _plan(self, entry, name, now):
        """(when it starts, transition, its start, its length, the end, color)"""
        count = bool(name) + sum(bool(entry[k]) and os.path.isfile(os.path.expanduser(entry[k]))
                                 for k in ("intro", "splash"))
        if not count:
            return None
        _, length = TRANSITIONS.get(entry["transition"], (None, 0.0))
        ends = openings.timeline(count, max(0.0, entry["splash_seconds"]), length)
        if count == 1:
            length = 0.0
        color = openings.name_color(entry)
        return (now, entry["transition"], ends[0] - length, length, ends[-1] + openings.SLIDE_TIME,
                tuple(v / 255 for v in rgb(color)) if color else None)

    def _end(self):
        if self._opening:
            self._opening = None
            self._restore()

    def _where(self):
        return self._folder

    def _close(self):
        try:
            if self.is_open:
                self._end()
        except OSError:
            pass                    # unplugged
        self._opening = None
        self._playing_id = None
        self.is_open = False
        self.shown = None


WORKERS["razer"] = KeyboardWorker
