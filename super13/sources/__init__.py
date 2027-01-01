# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Data that screens show. Collected once and shared by every display."""
from .media import MediaSource
from .playing import PlayingSource
from .stats import StatsSource
from .steam import SteamSource


class Sources:
    def __init__(self, settings):
        # Tracks and games both, as displays treat them alike.
        self.media = PlayingSource(MediaSource(settings["nowplaying"]["player"]),
                                   SteamSource(settings["steam"]["enabled"]),
                                   settings["nowplaying"]["eggs"], settings["steam"]["show_game"])
        self.stats = StatsSource()
