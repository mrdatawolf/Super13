# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Short announcements that every display shows over whatever it's showing."""
import collections
import itertools
import threading

SECONDS = 6.0
GAP = 0.5               # between one and the next

# kind is "achievement", "ready" or "back"; notes is a list of short texts, the
# more important first; rare is for the few that deserve the most attention.
Notice = collections.namedtuple("Notice", "id kind head text notes rare after started")


class Notices:
    def __init__(self, look=None):
        self._look = look           # called first, so it can add some
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._waiting = []
        self._shown = None
        self._free_at = float("-inf")

    def post(self, kind, head, text, notes=(), rare=False, after=float("-inf")):
        """Announce something, but not before the time in after."""
        with self._lock:
            self._waiting.append(Notice(next(self._ids), kind, head, " ".join(text.split())[:80],
                                        list(notes), rare, after, None))

    def get(self, now):
        """The Notice to show now, or None."""
        if self._look:
            self._look(now)
        with self._lock:
            if self._shown and now >= self._shown.started + SECONDS:
                self._shown = None
            if not self._shown and now >= self._free_at:
                due = next((n for n in self._waiting if now >= n.after), None)
                if due:
                    self._waiting.remove(due)
                    self._shown = due._replace(started=now)
                    self._free_at = now + SECONDS + GAP
            return self._shown


def current(sources, now):
    """The Notice to show now, or None. Previews have sources without any."""
    notices = getattr(sources, "notices", None)
    return notices.get(now) if notices else None
