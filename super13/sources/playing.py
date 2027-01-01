# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What's playing: the media player's track, or the Steam game or download.

A game that's just been started comes first, until its opening is over. After
that a playing track does, and the game is shown when there isn't one.
"""
import os
import random
import threading

from .. import openings
from ..screens.transitions import TRANSITIONS

MARGIN = 1.0            # displays notice a new game up to this much later
START_BY = 5.0          # a display that first sees a game later than this skips its opening


def opening_length(entry, name):
    """Seconds that an entry's opening takes, or 0 if it has nothing to show."""
    count = bool(name) + sum(bool(entry[k]) and os.path.isfile(os.path.expanduser(entry[k]))
                             for k in ("intro", "splash"))
    if not count:
        return 0.0
    _, length = TRANSITIONS.get(entry["transition"], (None, 0.0))
    return openings.timeline(count, max(0.0, entry["splash_seconds"]), length)[-1] + openings.SLIDE_TIME


def hours(minutes, seconds):
    """The time a game has been played in all, in words."""
    if minutes is None:
        return None
    total = int(minutes + seconds / 60)
    n, unit = (total, "minute") if total < 60 else (total // 60, "hour")
    return f"{n:,} {unit}{'' if n == 1 else 's'}"


class PlayingSource:
    """Has the same methods as MediaSource. States have more keys:

    game    the app id, if it's a game
    pick    a random number, the same for every display until the track changes
    makers  the names of the game's developers, publishers and franchises
    hours   how long the game has been played in all, such as "212 hours", or None
    progress (achievements unlocked, how many there are), or None
    download (the share done, 0 to 1, or None, a few words about it), if it's that
    quiet   it isn't new, only back after something else was shown, so its
            opening shouldn't play again
    """

    def __init__(self, media, steam, entries, show_game=True, notices=None, show_paused=True):
        self.media, self.steam, self.notices = media, steam, notices
        self._show_paused = show_paused
        self._entries = [{**e, **openings.prepare(e)} for e in entries]
        self._show_game = show_game
        self._lock = threading.Lock()
        self._opening = None, 0.0   # (the game, when its opening is over)
        self._pick = None, 0        # (what's playing, its random number)
        self._shown = None          # the last track that was shown playing
        self._away = False          # whether a game is shown in its place
        self._back = None           # the track that came back after a game

    @property
    def error(self):
        return self.media.error

    def control(self, action):
        return self.media.control(action)

    def get(self, now):
        track, at = self.media.get(now)
        game = self.steam.get(now)
        with self._lock:
            if game:
                state = self._game_state(game, now)
                if now < self._until(game, state) or (
                        self._show_game and not (track and track["status"] == "Playing")):
                    self._away = True
                    return state, now
            if not track or (track["status"] != "Playing" and not (
                    self._show_paused and track["status"] == "Paused")):
                download = self.steam.download(now)
                if download:
                    self._away = True
                    return self._download_state(download), now
            return self._track_state(track), at

    def _pick_for(self, key):
        if self._pick[0] != key:
            self._pick = key, random.randrange(1 << 30)
        return self._pick[1]

    def _game_state(self, game, now):
        return {"player": "steam", "bus_name": "", "status": "Playing", "title": game["name"],
                "file": "", "position": now - game["started"], "length": None,
                "game": game["app"], "egg": game["egg"], "pick": self._pick_for(("game", game["app"])),
                "makers": game["makers"], "progress": game["progress"],
                "hours": hours(game["minutes"], now - game["started"]),
                "quiet": not game["fresh"] or now - game["seen"] > START_BY}

    def _download_state(self, download):
        share, size = download["share"], f"{download['total'] / 1e9:.1f} GB"
        return {"player": "steam", "bus_name": "", "status": "Playing", "title": download["name"],
                "file": "", "position": None, "length": None, "pick": 0, "quiet": True,
                "download": (share, size if share is None else f"{int(share * 100)}% of {size}")}

    def _until(self, game, state):
        if self._opening[0] is not game:
            length = opening_length(*openings.find(self._entries, state)) if game["fresh"] else 0.0
            self._opening = game, game["seen"] + length + MARGIN if length else 0.0
            if game["fresh"] and game["away"] and self.notices:
                self.notices.post("back", "Welcome back", game["away"], after=self._opening[1])
        return self._opening[1]

    def _track_state(self, track):
        key = track and (track["file"] or track["title"])
        if self._away:
            self._away = False
            self._back = key if key == self._shown else None
        if key != self._back:
            self._back = None
        if track and track["status"] == "Playing":
            self._shown = key
        return track and {**track, "quiet": key == self._back, "pick": self._pick_for(key)}
