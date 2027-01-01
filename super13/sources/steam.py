# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The Steam game being played, and an opening made from Steam's own artwork.

Steam has no official way to ask. It starts every game through a program of
its own, though, whose command line has "SteamLaunch AppId=N" in it and which
runs until the game ends. The game's name and pictures are already on the
disk, so nothing here uses the network or changes any of Steam's files.
"""
import glob
import json
import os
import re
import sys
import threading
import time

from PIL import Image, ImageOps

from .. import config, openings, pictures
from ..screens.base import lettering

ROOTS = ("~/.local/share/Steam", "~/.steam/steam",
         "~/.var/app/com.valvesoftware.Steam/.local/share/Steam")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                     "super13", "steam")
PROC = "/proc"
POLL_TIME = 2.0         # seconds between looks at what's running
FRESH = 15.0            # a game running for longer than this was there before we were
NOT_GAMES = {"228980"}  # Steamworks Common Redistributables

G13 = (160, 43)
PANEL_WIDTH = config.EGG_DEFAULTS["panel_width"]
HERO = (1280, 720)      # the most that's kept of a background
LOGO_LEVEL = 96         # at least this bright is lit
LOW_LOGO = 16           # a logo lower than this can't be read in the G13's panel
TRANSITION = "beam"
SECONDS = 4.0
MADE = 1                # raise this when the pictures are made differently


def _log(text):
    print(f"steam: {text}", file=sys.stderr, flush=True)


# ------------------------------------------------------------ what's running

def app_id(cmdline):
    """The game that a command line, as in /proc, is Steam's launcher for."""
    args = cmdline.split(b"\0")
    for arg, following in zip(args, args[1:]):
        if arg == b"SteamLaunch":
            found = re.fullmatch(rb"AppId=(\d+)", following)
            return found[1].decode() if found else None
    return None


def _app_of(pid):
    try:
        with open(f"{PROC}/{pid}/cmdline", "rb") as f:
            return app_id(f.read())
    except OSError:
        return None             # it has just ended, or isn't ours to see


def _age(pid):
    """How many seconds a process has been running."""
    with open(f"{PROC}/{pid}/stat") as f:
        fields = f.read().rpartition(")")[2].split()    # its name may have spaces in it
    return max(0.0, time.clock_gettime(time.CLOCK_BOOTTIME)
               - int(fields[19]) / os.sysconf("SC_CLK_TCK"))


def running():
    """(process, app id, its age in seconds) of the newest game, or None."""
    found = []
    for pid in os.listdir(PROC):
        app = pid.isdigit() and _app_of(pid)
        if app and app not in NOT_GAMES:
            try:
                found.append((pid, app, _age(pid)))
            except (OSError, ValueError, IndexError):
                pass
    return min(found, key=lambda f: f[2], default=None)


# --------------------------------------------------------- Steam's own files

def _value(text, key):
    """Every value that key has in one of Steam's text files."""
    return [re.sub(r"\\(.)", r"\1", v)
            for v in re.findall(rf'"{key}"\s+"((?:[^"\\]|\\.)*)"', text)]


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def game_name(root, app):
    """A game's name, from whichever library it's in, or None. Games from
    elsewhere that were added to Steam aren't in any."""
    libraries = _value(_read(f"{root}/steamapps/libraryfolders.vdf"), "path")
    for library in dict.fromkeys([root, *libraries]):
        names = _value(_read(f"{library}/steamapps/appmanifest_{app}.acf"), "name")
        if names:
            return " ".join(re.sub("[\u2122\u00ae\u00a9]", "", names[0]).split()) or None
    return None


def _artwork(root, app, name):
    """One of the pictures Steam has kept for a game, or None."""
    folder = f"{glob.escape(root)}/appcache/librarycache/{app}"
    found = sorted(glob.glob(f"{folder}/**/{name}", recursive=True))
    return found[0] if found else None


# ------------------------------------------------------------- the pictures

def _make_hero(path, folder):
    img = pictures.read(path, HERO).convert("RGB")
    # Dots show the shades of a photo, which black and white alone would lose.
    small = ImageOps.fit(img.convert("L"), G13, Image.LANCZOS)
    ImageOps.autocontrast(small, cutoff=2).convert("1").save(f"{folder}/hero.{G13[0]}x{G13[1]}.png")
    img.thumbnail(HERO, Image.LANCZOS)
    img.save(f"{folder}/hero.jpg", quality=90)


def _make_logo(path, folder, name):
    img = pictures.read(path, HERO).convert("RGBA")
    box = img.getchannel("A").getbbox()
    if not box:
        raise pictures.PictureError("is empty")
    img = img.crop(box)
    bright = pictures._brightness(img)

    def lit(box):
        small = ImageOps.contain(bright, box, Image.LANCZOS)
        return small.point(lambda v: 255 if v >= LOGO_LEVEL else 0).convert(
            "1", dither=Image.Dither.NONE)
    large, panel = lit((G13[0] - 4, G13[1] - 2)), lit((PANEL_WIDTH, G13[1]))
    if not large.getbbox():
        raise pictures.PictureError("is too dark")
    if panel.height < LOW_LOGO or not panel.getbbox():
        panel = lettering(name.upper(), (PANEL_WIDTH - 2, G13[1] - 4))
    for kind, small in (("splash", large), ("logo", panel)):
        img.save(f"{folder}/{kind}.png")
        small.save(f"{folder}/{kind}.{G13[0]}x{G13[1]}.png")


def _make(kind, source, make, *args):
    """Whether there's a picture to use, making it if it's new or has changed."""
    if not source:
        return False
    folder = args[0]
    note = f"{folder}/{kind}.json"
    try:
        st = os.stat(source)
        stamp = [MADE, source, st.st_mtime_ns, st.st_size, *args[1:]]
        try:
            with open(note) as f:
                if json.load(f) == stamp:
                    return True
        except (OSError, ValueError):
            pass
        os.makedirs(folder, exist_ok=True)
        make(source, *args)
        with open(note, "w") as f:      # last, so it's only there if all went well
            json.dump(stamp, f)
        return True
    except (OSError, pictures.PictureError) as e:
        _log(f"{source} {e}")
        return False


def opening_for(root, app, name):
    """An entry like a module's, from Steam's artwork: the wide background,
    then the logo. The name is lettered if there's no logo."""
    folder = os.path.join(CACHE, app)
    hero = _make("hero", _artwork(root, app, "library_hero.jpg"), _make_hero, folder)
    logo = _make("logo", _artwork(root, app, "logo.png"), _make_logo, folder, name)
    background = f"{folder}/hero.jpg" if hero else ""
    entry = {**config.EGG_DEFAULTS, "match": name, "transition": TRANSITION,
             "splash_seconds": SECONDS,
             "intro": background if logo else "",
             "splash": f"{folder}/splash.png" if logo else background,
             "logo": f"{folder}/logo.png" if logo else ""}
    # Its own values stay as they are, as some displays prepare it themselves.
    return {**openings.prepare(entry), **entry, "name": None if logo else name.upper()}


# --------------------------------------------------------------- the source

class SteamSource:
    """Looks at most every POLL_TIME, however many displays ask."""

    def __init__(self, enabled=True):
        self._roots = [r for r in map(os.path.expanduser, ROOTS)
                       if enabled and os.path.isdir(f"{r}/steamapps")]
        self._lock = threading.Lock()
        self._polled_at = float("-inf")
        self._pid = self._app = self._game = None

    def get(self, now):
        """The game being played, or None: its `app`, `name` and `egg` (see
        opening_for), when it `started` and was `seen`, and whether it's
        `fresh`: only just started when it was seen."""
        if not self._roots:
            return None
        with self._lock:
            if now - self._polled_at >= POLL_TIME:
                self._polled_at = now
                self._look(now)
            return self._game

    def _look(self, now):
        if self._pid and _app_of(self._pid) == self._app:
            return
        found = running()
        if not found:
            self._pid = self._app = self._game = None
            return
        self._pid, app, age = found
        if app == self._app:
            return              # the same game, by way of another process
        self._app, self._game = app, None
        for root in self._roots:
            name = game_name(root, app)
            if name:
                self._game = {"app": app, "name": name, "egg": opening_for(root, app, name),
                              "started": now - age, "seen": now, "fresh": age < FRESH}
                _log(f"playing {name}")
                return
        _log(f"app {app} is running, but its name isn't known; ignored")
