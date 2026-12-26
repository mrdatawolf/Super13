# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Data that screens show. Collected once and shared by every display."""
from .media import MediaSource


class Sources:
    def __init__(self, settings):
        self.media = MediaSource(settings["nowplaying"]["player"])
