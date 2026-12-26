# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Screens a display can show. To add one, subclass base.Screen and register
it in SCREENS (and give it a config table in config.DEFAULTS)."""
from .base import Screen
from .clock import ClockScreen
from .nowplaying import NowPlayingScreen

SCREENS = {cls.name: cls for cls in (ClockScreen, NowPlayingScreen)}

# What "auto" mode tries, in order; the last one is the fallback.
AUTO_ORDER = ["nowplaying", "clock"]

__all__ = ["Screen", "SCREENS", "AUTO_ORDER"]
