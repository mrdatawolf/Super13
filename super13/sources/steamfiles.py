# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What Steam keeps on this computer about games: achievements, playing times,
who made them, and downloads.

Only reads files. None of them are documented, so anything that's missing or
makes no sense is treated as not known.
"""
import glob
import json
import os
import re
import struct
import time
from datetime import datetime

NUMBERS = {2: "<i", 3: "<f", 4: "<I", 6: "<I", 7: "<Q", 10: "<q"}
MAX_DEPTH = 20


def _binary(data, at=0, depth=0):
    """(a dictionary, where it ends) from Steam's binary format."""
    out = {}
    while at < len(data) and depth < MAX_DEPTH:
        kind, at = data[at], at + 1
        if kind == 8:
            return out, at
        end = data.index(0, at)
        key, at = data[at:end].decode(errors="replace"), end + 1
        if kind == 0:
            out[key], at = _binary(data, at, depth + 1)
        elif kind == 1:
            end = data.index(0, at)
            out[key], at = data[at:end].decode(errors="replace"), end + 1
        elif kind in NUMBERS:
            out[key] = struct.unpack_from(NUMBERS[kind], data, at)[0]
            at += struct.calcsize(NUMBERS[kind])
        else:
            raise ValueError(f"unknown kind {kind}")
    return out, at


def _text(data):
    """A dictionary from Steam's text format, with lower case keys."""
    top = {}
    inside, key = [top], None
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([{}])', data):
        if m[2] == "{":
            inside.append({})
            inside[-2][key], key = inside[-1], None
        elif m[2]:
            if len(inside) > 1:
                inside.pop()
            key = None
        elif key is None:
            key = m[1].lower()
        else:
            inside[-1][key], key = m[1], None
    return top


def _inner(data, *keys):
    """data[key][key]..., or {} if it isn't there."""
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data if isinstance(data, dict) else {}


def _stamp(path):
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def _load_binary(path):
    try:
        with open(path, "rb") as f:
            return _binary(f.read())[0]
    except (OSError, ValueError, struct.error):
        return {}


def user(root):
    """The folder name of the account that was used last, or None."""
    found = [(stamp, p) for p in glob.glob(f"{glob.escape(root)}/userdata/*/config/localconfig.vdf")
             if (stamp := _stamp(p))]
    return max(found)[1].split(os.sep)[-3] if found else None


# ------------------------------------------------------------- playing times

def times_path(root, account):
    return f"{root}/userdata/{account}/config/localconfig.vdf"


def playing_times(root, account):
    """{app: (minutes played, when it was last played or 0)}"""
    try:
        with open(times_path(root, account), encoding="utf-8", errors="replace") as f:
            data = _text(f.read())
    except OSError:
        return {}
    out = {}
    for app, about in _inner(data, *data, "software", "valve", "steam", "apps").items():
        try:
            out[app] = int(about.get("playtime", 0)), int(about.get("lastplayed", 0))
        except (AttributeError, ValueError):
            pass
    return out


# --------------------------------------------------- achievements and makers

def _page(root, account, app):
    """What's behind the game's page in Steam's library."""
    try:
        with open(f"{root}/userdata/{account}/config/librarycache/{app}.json", encoding="utf-8") as f:
            # Steam can leave the end of an older, longer version after it.
            parts, _ = json.JSONDecoder().raw_decode(f.read())
        return {key: about["data"] for key, about in parts if isinstance(about, dict) and "data" in about}
    except (OSError, ValueError, TypeError, RecursionError):
        return {}


def makers(root, account, app):
    """The names of the game's developers, publishers and franchises."""
    about = _inner(_page(root, account, app), "associations")
    return list(dict.fromkeys(
        m["strName"] for kind in ("rgDevelopers", "rgPublishers", "rgFranchises")
        for m in about.get(kind) or () if isinstance(m, dict) and isinstance(m.get("strName"), str)))


def _paths(root, account, app):
    stats = f"{root}/appcache/stats/UserGameStats"
    return (f"{stats}_{account}_{app}.bin", f"{stats}Schema_{app}.bin",
            f"{root}/userdata/{account}/config/librarycache/{app}.json")


def achievements_stamp(root, account, app):
    """Changes whenever achievements() might."""
    return [_stamp(p) for p in _paths(root, account, app)]


def _name(about, fallback):
    name = _inner(about, "display").get("name")
    if isinstance(name, dict):
        name = name.get("english") or next((v for k, v in name.items() if k != "token"), None)
    return name if isinstance(name, str) and name.strip() else fallback


def achievements(root, account, app):
    """{id: (name, when it was unlocked or 0, the % of players who have it or
    None)} for all of a game's achievements. Two files know about unlocks, and
    either could be the first to hear of one."""
    done, schema, _ = _paths(root, account, app)
    mine = _inner(_load_binary(done), "cache")
    out = {}
    for group, about in _inner(_load_binary(schema), str(app), "stats").items():
        have = _inner(mine, group)
        for bit, a in _inner(about, "bits").items():
            if not isinstance(a, dict) or not bit.isdigit() or int(bit) > 31:
                continue
            on = isinstance(have.get("data"), int) and have["data"] >> int(bit) & 1
            at = _inner(have, "AchievementTimes").get(bit)
            ident = str(a.get("name", f"{group}/{bit}"))
            # 1 is long ago: it's unlocked, but not known when.
            out[ident] = _name(a, ident), (at if isinstance(at, int) and at > 0 else 1) if on else 0, None
    known = _inner(_page(root, account, app), "achievements")
    for kind in ("vecHighlight", "vecUnachieved", "vecAchievedHidden"):
        for a in known.get(kind) or ():
            if not isinstance(a, dict) or a.get("strID") not in out:
                continue
            name, at, _ = out[a["strID"]]
            when, share = a.get("rtUnlocked"), a.get("flAchieved")
            if not at and a.get("bAchieved"):
                at = when if isinstance(when, int) and when > 0 else 1
            out[a["strID"]] = name, at, share if isinstance(share, (int, float)) and share > 0 else None
    return out


# ----------------------------------------------------------------- downloads

LOG_TAIL = 512 * 1024   # of the log, read at the start to see how things stand
QUIET = 300             # a download the log says nothing about for this many seconds has stopped
LINE = re.compile(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] (?:AppID (\d+) (.*)|Current download rate: ([\d.]+) Mbps)")
STARTED = re.compile(r"update started : download (\d+)/(\d+)")


class Downloads:
    """Follows Steam's log, which says when a download starts and ends and, once
    a minute, how fast it is. How far it is isn't in there, so that's worked
    out from the speed."""

    def __init__(self, root):
        self.path = f"{root}/logs/content_log.txt"
        self._file = None           # (inode, how much has been read)
        self._states = {}           # app: what was last said about it
        self._shaders = {}          # app: whether its update is only of shaders
        self._heard = 0.0           # when the log last said anything about downloads
        self.now = None             # [app, bytes so far, bytes in all, as of when, bytes per second]

    def read(self):
        """Take in what's new. Returns the apps that have just been installed."""
        ready = []
        try:
            with open(self.path, "rb") as f:
                st = os.fstat(f.fileno())
                first = self._file is None
                inode, at = self._file or (st.st_ino, max(0, st.st_size - LOG_TAIL))
                if inode != st.st_ino or st.st_size < at:
                    at = 0          # a new log has been started
                f.seek(at)
                data = f.read(4 * LOG_TAIL)
        except OSError:
            return ready
        whole = data.rfind(b"\n") + 1       # the last line may not be finished
        self._file = st.st_ino, at + whole
        for line in data[:whole].decode(errors="replace").splitlines():
            m = LINE.match(line)
            if m:
                try:
                    when = datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S").timestamp()
                except (ValueError, OverflowError):
                    continue
                app = self._rate(when, float(m[4])) if m[4] else self._about(when, m[2], m[3])
                if app and not first:
                    ready.append(app)
        return ready

    def _rate(self, when, mbps):
        if self.now:
            self._heard = when
            _, done, _, since, _ = self.now
            speed = mbps * 1e6 / 8
            self.now[1:2] = [done + speed * max(0.0, when - since)]
            self.now[3:] = [when, speed]

    def _about(self, when, app, text):
        """Returns app if this says it has just been installed."""
        if text.startswith(("Shader update changed", "App update changed")):
            self._shaders[app] = text.startswith("Shader")
        elif text.startswith("state changed : "):
            before, self._states[app] = self._states.get(app), text
            if self.now and self.now[0] == app and "Update Running" not in text:
                self.now = None
            return app if before and "Fully Installed" not in before and "Fully Installed" in text else None
        started = STARTED.match(text)
        if started and not self._shaders.get(app):
            self.now = [app, float(started[1]), float(started[2]), when, 0.0]
            self._heard = when
        elif self.now and self.now[0] == app and text.startswith(("finished update", "update canceled")):
            self.now = None
        return None

    def current(self, clock=None):
        """(app, bytes so far or None if that isn't known, bytes in all) of the
        download that's running, or None."""
        clock = time.time() if clock is None else clock
        if not self.now or clock - self._heard > QUIET:
            return None
        app, done, total, since, speed = self.now
        done += speed * max(0.0, clock - since)
        return app, min(done, total * 0.99) if done else None, total
