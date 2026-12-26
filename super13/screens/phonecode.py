# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A QR code of the phone page's address. It isn't one of the screens to choose
from: it's shown for a while when someone is setting up a phone."""
from PIL import Image, ImageDraw, ImageOps

from .. import qr
from .base import MONO_BOLD, SANS_BOLD, Screen, fit_font, font_path


class PhoneCodeScreen(Screen):
    name = "phonecode"

    def __init__(self, host, port, size, color=False):
        super().__init__(None, size, None)
        rows = qr.code(qr.small_address(host, port), qr.SMALL)
        scale = max(1, min(self.height, self.width * 11 // 20) // len(rows))
        side = len(rows) * scale
        code = Image.new("1", (len(rows),) * 2)
        code.putdata([int(dark) for row in rows for dark in row])
        self.image = self.new_image()
        # Scanners need a blank border. There's no room above and below, where
        # the LCD's own edge has to do.
        left = qr.QUIET * scale
        self.image.paste(code.resize((side, side), Image.NEAREST), (left, (self.height - side) // 2))
        left += side + qr.QUIET * scale
        d, width = ImageDraw.Draw(self.image), self.width - left
        unit = max(1, self.height // 43)
        width -= 2 * (unit - 1)
        for text, y, fonts in (("Scan with a phone", 7, SANS_BOLD), (host, 22, MONO_BOLD),
                               (f":{port}", 35, MONO_BOLD)):
            font = fit_font(font_path(fonts, "*Bold*.ttf"), text, width, 12 * unit, start=12 * unit)
            d.text((left, y * self.height // 43), text, font=font, fill=1, anchor="lm")

        if color:           # dark on light, unlike the G13's LCD
            self.image = ImageOps.invert(self.image.convert("L")).convert("RGB")

    def render(self, now):
        return self.image
