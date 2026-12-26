# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""PC stats screen: processor, graphics and memory, one line each."""
from PIL import ImageDraw

from ..sources.stats import degrees
from .base import MONO_BOLD, Screen, font_path, load_font

ROW = 14
BAR = (25, 86)          # left and right edges
PERCENT, DETAIL = 118, 159      # right edges
GB = 1024 ** 3


def rate(speed):
    """Bytes a second in at most five characters: "850K", "1.2M"."""
    for unit in "KMG":
        speed /= 1000
        if speed < 1000:
            break
    return f"{speed:.1f}{unit}" if speed < 9.95 and unit != "K" else f"{speed:.0f}{unit}"


class StatsScreen(Screen):
    name = "stats"

    def __init__(self, settings, size, sources):
        super().__init__(settings, size, sources)
        self.fahrenheit = settings["stats"]["fahrenheit"]
        self.font = load_font(font_path(MONO_BOLD, "*Mono*Bold*.ttf"), 11)

    def _rows(self, stats):
        """(label, percent, detail) for each line."""
        def warmth(part):
            temp = degrees(part["temp"], self.fahrenheit)
            return "" if temp is None else f"{temp}\N{DEGREE SIGN}"
        cpu, gpu, mem, net = (stats[k] for k in ("cpu", "gpu", "memory", "network"))
        yield "CPU", cpu["percent"], warmth(cpu)
        if gpu:
            yield "GPU", gpu["percent"], warmth(gpu)
        if mem:
            yield "RAM", round(100 * mem["used"] / mem["total"]), f"{mem['used'] / GB:.0f}GB"
        if not gpu and net:
            yield "NET", None, f"{rate(net['down'])} down"

    def render(self, now):
        img = self.new_image()
        d = ImageDraw.Draw(img)
        rows = list(self._rows(self.sources.stats.get(now)))
        top = (self.height - ROW * len(rows)) // 2
        for i, (label, percent, detail) in enumerate(rows):
            y = top + i * ROW + ROW // 2
            d.text((0, y), label, font=self.font, fill=1, anchor="lm")
            d.text((DETAIL, y), detail, font=self.font, fill=1, anchor="rm")
            if label == "NET":
                continue
            d.rectangle((BAR[0], y - 4, BAR[1], y + 4), outline=1)
            if percent is not None:
                width = round((BAR[1] - BAR[0] - 4) * min(100, percent) / 100)
                if width:
                    d.rectangle((BAR[0] + 2, y - 2, BAR[0] + 1 + width, y + 2), fill=1)
            d.text((PERCENT, y), "--" if percent is None else f"{percent}%", font=self.font,
                   fill=1, anchor="rm")
        return img
