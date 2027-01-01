# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Data that screens show. Collected once and shared by every display."""
from .media import MediaSource
from .notices import Notices
from .playing import PlayingSource
from .stats import StatsSource
from .steam import SteamSource


class Sources:
    def __init__(self, settings):
        # Tracks and games both, as displays treat them alike.
        s = settings["steam"]
        self.notices = Notices(lambda now: self.media.get(now))
        steam = SteamSource(s["enabled"], self.notices, s["achievements"], s["downloads"], s["welcome_back"])
        self.media = PlayingSource(MediaSource(settings["nowplaying"]["player"]), steam,
                                   settings["nowplaying"]["eggs"], s["show_game"], self.notices,
                                   settings["nowplaying"]["show_paused"])
        self.stats = StatsSource()
