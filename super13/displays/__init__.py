# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Display types. To add one, subclass base.Display and register it here."""
from .arduino import ArduinoDisplay
from .base import Display
from .file import FileDisplay
from .g13 import G13Display

DISPLAYS = {cls.type: cls for cls in (G13Display, ArduinoDisplay, FileDisplay)}

__all__ = ["Display", "DISPLAYS"]
