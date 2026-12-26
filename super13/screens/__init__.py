# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Screens a display can show. To add one, subclass base.Screen and register
it in SCREENS (and give it a config table in config.DEFAULTS)."""
from .base import Screen
from .clock import ClockScreen
from .color import COLOR_SCREENS
from .nowplaying import NowPlayingScreen
from .stats import StatsScreen

SCREENS = {cls.name: cls for cls in (ClockScreen, NowPlayingScreen, StatsScreen)}

# What "auto" mode tries, in order, before a display's idle screens.
AUTO_ORDER = ["nowplaying"]

# What a display's `idle` can be, and the screens it takes turns showing.
IDLE = {"clock": ("clock",), "stats": ("stats",), "both": ("clock", "stats")}
IDLE_TURN = 10.0        # seconds for each


def idle_screen(options, now):
    """The screen a display shows in auto mode when nothing else wants it."""
    turns = IDLE[options["idle"]]
    return turns[int(now // IDLE_TURN) % len(turns)]


__all__ = ["Screen", "SCREENS", "COLOR_SCREENS", "AUTO_ORDER", "IDLE", "idle_screen"]
