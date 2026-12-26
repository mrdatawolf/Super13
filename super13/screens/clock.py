# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Clock screen: large time with the date underneath."""
from datetime import datetime

from PIL import ImageDraw

from .base import MONO_BOLD, Screen, clock_text, fit_font, font_path


class ClockScreen(Screen):
    name = "clock"

    def __init__(self, settings, size, sources):
        super().__init__(settings, size, sources)
        c = settings["clock"]
        self.twelve = c["twelve_hour"]
        self.seconds = c["seconds"]
        self.date_format = c["date_format"] if c["date"] else ""

        path = font_path(MONO_BOLD, "*Mono*Bold*.ttf")
        sample = "12:59" if self.twelve else "23:59"
        if self.seconds:
            sample += ":59"
        if self.twelve:
            sample += " PM"
        time_h = 28 if self.date_format else self.height - 4
        self.time_font = fit_font(path, sample, self.width - 4, time_h)
        if self.date_format:
            # Size the date for the widest date this format can produce.
            widest = datetime(2026, 9, 30, 23, 59, 59).strftime(self.date_format)
            self.date_font = fit_font(path, widest, self.width - 4, 10, start=14)

    def render(self, now):
        img = self.new_image()
        d = ImageDraw.Draw(img)
        t = clock_text(self.twelve, self.seconds)
        if self.twelve:
            t += datetime.now().strftime(" %p")

        l, tp, r, b = d.textbbox((0, 0), t, font=self.time_font)
        if self.date_format:
            y = 1 - tp
        else:
            y = (self.height - (b - tp)) // 2 - tp
        d.text(((self.width - (r - l)) // 2 - l, y), t, font=self.time_font, fill=1)

        if self.date_format:
            date = datetime.now().strftime(self.date_format)
            l, tp, r, b = d.textbbox((0, 0), date, font=self.date_font)
            d.text(((self.width - (r - l)) // 2 - l, self.height - (b - tp) - 1 - tp), date,
                   font=self.date_font, fill=1)
        return img
