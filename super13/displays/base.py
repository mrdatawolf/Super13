# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What every display provides."""
from abc import ABC, abstractmethod


class Display(ABC):
    """One physical or virtual screen.

    Each display is used by a single worker thread, so methods may block
    without holding up other displays. Raise OSError when the device is
    missing or goes away: the worker closes it and tries again later.
    """

    type = ""               # the name used for `type` in the config
    size = (0, 0)           # width, height in pixels
    color = False           # whether it gets the color screens

    def __init__(self, options):
        self.options = options

    @abstractmethod
    def open(self):
        """Find and open the device."""

    @abstractmethod
    def show(self, img):
        """Draw a full-size PIL image."""

    @abstractmethod
    def clear(self):
        """Blank the display."""

    def tend(self, now):
        """Look after anything besides the picture, such as a light. Called
        after opening, before the first picture, and then regularly. Returns
        the seconds until it's next needed, or None. An error here is logged
        but doesn't stop the display."""

    def close(self):
        pass

    def where(self):
        """Where the open device is, for logs and status."""
        return self.type
