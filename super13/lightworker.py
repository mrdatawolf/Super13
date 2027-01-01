# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What displays that are only lights have in common: they do something while
an easter egg's opening plays, and are otherwise left alone."""
import os

from . import openings
from .screens.transitions import TRANSITIONS
from .sources.media import POLL_TIME
from .sources.notices import current
from .workers import Worker


def rgb(color):
    return bytes.fromhex(color[1:])


# The colors of announcements, and how long the lights join in for.
NOTICES = {"achievement": "#ffa010", "ready": "#20ff60"}
NOTICE_SWEEP, NOTICE_TIME = 1.4, 5.0


class Opening:
    """One opening. Times other than started are in seconds since then."""

    def __init__(self, started, transition, start, length, end, color, notice=None):
        self.started = started
        self.transition = transition    # its name, or "" if there isn't one
        self.start, self.length = start, length     # of the transition
        self.end = end
        self.color = color              # the module's, as three bytes, or None
        self.notice = notice            # the id of the announcement it's for, if it's for one


class LightWorker(Worker):
    shows_pictures = False
    plain_games = True      # whether to join in for games that have no module
    plain_notices = True    # whether to join in for more than the rare ones
    resting = False         # whether it's leaving easter eggs alone for now

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self._entries = []
        self._playing_id = None     # what the last opening was for
        self._waiting = False       # for the track to start playing
        self._opening = None
        self._noticed = None        # the last announcement that was seen

    # ---------------------------------------------- for each kind of light

    def _connect(self):
        """Find the device. Raises OSError if it isn't there."""
        raise NotImplementedError

    def _play(self, opening, now):
        """Called again and again during an opening. Returns the seconds until
        it's next needed."""
        raise NotImplementedError

    def _restore(self):
        """Go back to the usual lighting."""
        raise NotImplementedError

    # ---------------------------------------------- the worker thread

    def _load(self, settings, sources):
        self._sources = sources
        self._entries = [{**e, **openings.prepare(e)} for e in settings["nowplaying"]["eggs"]]

    def _step(self, now):
        if not self.is_open:
            self._connect()
            self.is_open = True
            self._last_error = None
        self._look(now)
        self._look_for_notices(now)
        if self._opening:
            if now - self._opening.started < self._opening.end:
                self._showing("lights")
                return self._play(self._opening, now)
            self._end()
        self._showing("nothing")
        return POLL_TIME

    def _look(self, now):
        """Start an opening if there's a new track that has one."""
        media, _ = self._sources.media.get(now)
        if not media:
            self._playing_id = None
            if not (self._opening and self._opening.notice):
                self._end()
            return
        entry, name = openings.find(self._entries, media)
        playing = openings.playing_id(media, entry)
        if playing != self._playing_id:
            self._playing_id, self._waiting = playing, not media.get("quiet")
            self._end()
        if self._waiting and media["status"] == "Playing":     # it may have been loading
            self._waiting = False
            wanted = entry and (self.plain_games or entry is not media.get("egg"))
            self._opening = self._plan(entry, name, now) if wanted else None

    def _look_for_notices(self, now):
        notice = current(self._sources, now)
        if not notice or notice.id == self._noticed:
            return
        self._noticed = notice.id
        if notice.kind in NOTICES and not self._opening and (self.plain_notices or notice.rare):
            self._opening = Opening(now, "trophy", 0.0, NOTICE_SWEEP, NOTICE_TIME,
                                    rgb(NOTICES[notice.kind]), notice.id)

    def _plan(self, entry, name, now):
        count = bool(name) + sum(bool(entry[k]) and os.path.isfile(os.path.expanduser(entry[k]))
                                 for k in ("intro", "splash"))
        if not count:
            return None
        _, length = TRANSITIONS.get(entry["transition"], (None, 0.0))
        ends = openings.timeline(count, max(0.0, entry["splash_seconds"]), length)
        if count == 1:
            length = 0.0
        color = openings.name_color(entry)
        return Opening(now, entry["transition"] if length else "", ends[0] - length, length,
                       ends[-1] + openings.SLIDE_TIME, rgb(color) if color else None)

    def _end(self):
        if self._opening:
            self._opening = None
            self._restore()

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
