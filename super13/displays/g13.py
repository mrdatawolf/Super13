# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The Logitech G13's LCD."""
from . import g13hid, g13light
from .base import Display


class G13Display(Display):
    type = "g13"
    size = (g13hid.WIDTH, g13hid.HEIGHT)

    def __init__(self, options):
        super().__init__(options)
        self.lcd = None
        self._opening = False
        self._raised = None         # (level before, level we set), while it's raised

    def open(self):
        self.lcd = g13hid.LCD(self.options["device"] or None)

    def tend(self, opening):
        """Raise the light for an easter egg's opening. With dim_again, put it
        back afterwards."""
        if opening == self._opening:
            return
        self._opening = opening     # first, so that a failure isn't retried on every frame
        if not opening:
            self._lower()
            return
        before, level = g13light.brightness(), self.options["brightness"]
        if before < level:
            g13light.set_brightness(level)
            self._raised = before, level

    def _lower(self):
        raised, self._raised = self._raised, None
        # If it isn't as we left it, someone has chosen another level since.
        if raised and self.options["dim_again"] and g13light.brightness() == raised[1]:
            g13light.set_brightness(raised[0])

    def show(self, img):
        self.lcd.show(img)

    def clear(self):
        self.lcd.show(g13hid.new_image())

    def close(self):
        self._opening = False
        try:
            self._lower()
        except OSError:
            pass                    # unplugged
        if self.lcd is not None:
            lcd, self.lcd = self.lcd, None
            lcd.close()

    def where(self):
        return self.lcd.path if self.lcd else "none"
