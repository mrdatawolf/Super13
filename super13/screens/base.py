# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What every screen provides, plus shared font helpers."""
import glob
import math
import os
import time
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

SANS_BOLD = [
    "/usr/share/fonts/google-noto/NotoSans-SemiCondensedBold.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSansCondensed-Bold.ttf",
    "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
]
MONO_BOLD = [
    "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/google-noto/NotoSansMono-Bold.ttf",
    "/usr/share/fonts/liberation-mono/LiberationMono-Bold.ttf",
]


CONDENSED_BLACK = [
    "/usr/share/fonts/google-noto/NotoSans-ExtraCondensedBlack.ttf",
    "/usr/share/fonts/google-noto/NotoSans-CondensedBlack.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSansCondensed-Bold.ttf",
]


def font_path(candidates, pattern):
    """First existing font in candidates, else the first match of pattern, else None."""
    for p in candidates:
        if os.path.exists(p):
            return p
    hits = sorted(glob.glob(f"/usr/share/fonts/**/{pattern}", recursive=True))
    return hits[0] if hits else None


def load_font(path, size):
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)


def fit_font(path, text, max_w, max_h, start=40):
    """Largest font size at which text fits inside max_w x max_h."""
    for size in range(start, 6, -1):
        font = load_font(path, size)
        l, t, r, b = font.getbbox(text)
        if r - l <= max_w and b - t <= max_h:
            return font
    return load_font(path, 7)


def lettering(text, box, max_lines=4, mode="1", largest=80):
    """text as a 1-bit (or, with mode "L", smooth) image, broken into lines so it's as large as fits box."""
    path = font_path(CONDENSED_BLACK, "*Bold*.ttf")
    words = text.split()
    draw = ImageDraw.Draw(Image.new("1", (1, 1)))
    layouts = [""]
    for i, word in enumerate(words):
        layouts = [t + sep + word for t in layouts for sep in ((" ", "\n") if i else ("",))
                   if (t + sep).count("\n") < max_lines]

    def measure(layout, size):
        font = load_font(path, size)
        l, t, r, b = draw.multiline_textbbox((0, 0), layout, font=font, spacing=0, align="center")
        return font, math.floor(l), math.floor(t), math.ceil(r), math.ceil(b)

    best, size = None, 6
    for layout in layouts:      # keep a layout only if it can be larger
        while size <= largest:
            m = measure(layout, size)
            if m[3] - m[1] > box[0] or m[4] - m[2] > box[1]:
                break
            best, size = (layout, m), size + 1
    layout, (font, l, t, r, b) = best or (text, measure(text, 6))
    img = Image.new(mode, (min(r - l, box[0]), min(b - t, box[1])))
    ImageDraw.Draw(img).multiline_text((-l, -t), layout, font=font, fill=1 if mode == "1" else 255, spacing=0,
                                       align="center")
    return img


def clock_text(twelve_hour, seconds=False):
    now = datetime.now()
    fmt = ("%I" if twelve_hour else "%H") + ":%M" + (":%S" if seconds else "")
    text = now.strftime(fmt)
    return text.lstrip("0") if twelve_hour else text


class Screen:
    """Base class. A screen draws a 1-bit image of the given size when asked.

    Each display has its own screen objects. settings is the whole config, so
    a screen can read other sections (now playing follows clock.twelve_hour,
    for example). sources is the shared data (see super13.sources). The
    layouts are designed for 160x43, the G13's size.
    """

    name = ""

    def __init__(self, settings, size, sources):
        self.settings = settings
        self.width, self.height = size
        self.sources = sources

    def new_image(self):
        return Image.new("1", (self.width, self.height))

    def wants_focus(self, now):
        """In auto mode, whether this screen has something to show right now."""
        return False

    def render(self, now):
        """Return a PIL image of width x height. now is time.monotonic()."""
        raise NotImplementedError

    def opening(self, now):
        """Whether an easter egg's opening is playing, as of the last render."""
        return False

    def next_update(self, now):
        """Seconds until this screen's picture may change. Default: the next
        wall-clock second, which suits anything that shows the time."""
        return 1.0 - (time.time() % 1.0) + 0.01

    def close(self):
        pass
