# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The Logitech G13's LCD."""
from . import g13hid
from .base import Display


class G13Display(Display):
    type = "g13"
    size = (g13hid.WIDTH, g13hid.HEIGHT)

    def __init__(self, options):
        super().__init__(options)
        self.lcd = None

    def open(self):
        self.lcd = g13hid.LCD(self.options["device"] or None)

    def show(self, img):
        self.lcd.show(img)

    def clear(self):
        self.lcd.show(g13hid.new_image())

    def close(self):
        if self.lcd is not None:
            lcd, self.lcd = self.lcd, None
            lcd.close()

    def where(self):
        return self.lcd.path if self.lcd else "none"
