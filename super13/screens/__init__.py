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

LOW_RES = (160, 43)     # the size SCREENS are laid out for, and drawn at for eight_bit

# What "auto" mode tries, in order, before a display's idle screens.
AUTO_ORDER = ["nowplaying"]

# What a display's `idle` can be, and the screens it takes turns showing.
IDLE = {"clock": ("clock",), "stats": ("stats",), "both": ("clock", "stats")}
IDLE_TURN = 10.0        # seconds for each


def idle_screen(options, now):
    """The screen a display shows in auto mode when nothing else wants it."""
    turns = IDLE[options["idle"]]
    return turns[int(now // IDLE_TURN) % len(turns)]


def pick(screens, mode, options, now):
    """The one of screens, by name, that a display should show."""
    if mode != "auto":
        return screens[mode]
    for name in AUTO_ORDER:
        if screens[name].wants_focus(now):
            return screens[name]
    return screens[idle_screen(options, now)]


__all__ = ["Screen", "SCREENS", "COLOR_SCREENS", "AUTO_ORDER", "IDLE", "LOW_RES", "idle_screen", "pick"]
