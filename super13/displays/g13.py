# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The Logitech G13's LCD."""
from . import g13hid, g13light
from .base import Display

# The desktop sets keyboard lights too, as it starts or when one is plugged in,
# so ours is checked for a while after opening. Later changes are left alone:
# they're likely to be the person using the G13's light key.
SETTLE_TIME = 30.0
SETTLE_CHECK = 2.0


class G13Display(Display):
    type = "g13"
    size = (g13hid.WIDTH, g13hid.HEIGHT)

    def __init__(self, options):
        super().__init__(options)
        self.lcd = None
        self._light = None          # the brightness last asked for
        self._settled = None        # when to stop checking it
        self._next_check = 0.0

    def open(self):
        self.lcd = g13hid.LCD(self.options["device"] or None)
        self._light = None

    def tend(self, now):
        level = self.options["brightness"]
        if level != self._light:
            self._light, self._settled, self._next_check = level, now + SETTLE_TIME, now
        if now > self._settled:
            return None
        if now >= self._next_check:
            self._next_check = now + SETTLE_CHECK
            g13light.set_brightness(level)
        return self._next_check - now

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
