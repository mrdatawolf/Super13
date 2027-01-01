# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Draws an announcement (see sources/notices.py) over the whole display."""
import functools

from PIL import Image, ImageDraw

from .base import MONO_BOLD, SANS_BOLD, font_path, lettering, load_font

SLAM = 0.3              # seconds for the words to land
SIZES = (1.7, 1.35, 1.1)    # how large they are on the way
COLORS = {"achievement": "#ffb020", "ready": "#4be08a", "back": "#6cb8ff"}
INK, DIM = "#f2f5f7", "#8b97a3"


def _icon(kind, high):
    """A trophy, a play sign or a clock, as a mask."""
    n = high * 4
    img = Image.new("L", (n, n))
    d = ImageDraw.Draw(img)

    def at(*xy):
        return [v * n for v in xy]
    if kind == "achievement":
        for x in (0.04, 0.60):
            d.ellipse(at(x, 0.10, x + 0.36, 0.48), outline=255, width=round(n * 0.08))
        d.rectangle(at(0.24, 0.02, 0.76, 0.32), fill=255)
        d.ellipse(at(0.24, 0.06, 0.76, 0.62), fill=255)
        d.rectangle(at(0.44, 0.58, 0.56, 0.82), fill=255)
        d.rectangle(at(0.26, 0.82, 0.74, 0.97), fill=255)
    elif kind == "ready":
        d.polygon(at(0.16, 0.04, 0.94, 0.5, 0.16, 0.96), fill=255)
    else:
        d.ellipse(at(0.03, 0.03, 0.97, 0.97), outline=255, width=round(n * 0.11))
        d.line(at(0.5, 0.24, 0.5, 0.53, 0.70, 0.64), fill=255, width=round(n * 0.1), joint="curve")
    return img.resize((high, high), Image.LANCZOS)


@functools.lru_cache(maxsize=8)
def _parts(kind, head, text, notes, size, color):
    """(everything but the words, the words as a mask, where their middle is)"""
    width, height = size
    small = height < 100
    icon_high = 27 if small else height // 3
    edge = 2 if small else 24
    left = edge + icon_high + (5 if small else 22)
    wide = width - left - edge
    path = font_path(MONO_BOLD, "*Mono*Bold*.ttf") if small else font_path(SANS_BOLD, "*Sans*Bold.ttf")
    img = Image.new("RGB" if color else "1", size)
    d = ImageDraw.Draw(img)
    tint = COLORS[kind] if color else 1

    icon = _icon(kind, icon_high)
    if not color:
        icon = icon.point(lambda v: 255 if v >= 128 else 0).convert("1")
    img.paste(tint, (edge, (height - icon_high) // 2), icon)

    font = load_font(path, 9 if small else 27)
    if font.getlength(head) > wide:
        font = load_font(path, 8 if small else 22)
    top, bottom = (5, height - 5) if small else (round(height * 0.22), round(height * 0.80))
    d.text((left + wide / 2, top), head, font=font, fill=tint, anchor="mm")
    note, font = "", load_font(path, 9 if small else 24)
    for more in notes:
        longer = f"{note}  {more}" if note else more
        if font.getlength(longer) <= wide:
            note = longer
    if note:
        d.text((left + wide / 2, bottom), note, font=font, fill=DIM if color else 1, anchor="mm")
    above, below = top + (6 if small else 22), (bottom - (6 if small else 22)) if note else height - edge
    words = lettering(text, (wide, below - above), 2 if small else 3, mode="1" if not color else "L",
                      largest=30 if small else 64)
    return img, words, (left + wide // 2, (above + below) // 2)


def draw(notice, age, size, color=False):
    """The picture for a notice that has been up for age seconds."""
    img, words, (x, y) = _parts(notice.kind, notice.head, notice.text, tuple(notice.notes), size, color)
    # On the way, the words have the display to themselves.
    img = Image.new(img.mode, size) if age < SLAM else img.copy()
    if age < SLAM:
        scale = SIZES[min(len(SIZES) - 1, int(age / SLAM * len(SIZES)))]
        words = words.convert("L").resize((round(words.width * scale), round(words.height * scale)),
                                          Image.BILINEAR)
        if not color:
            words = words.point(lambda v: 255 if v >= 128 else 0).convert("1")
    mask = Image.new(words.mode, size)
    mask.paste(words, (x - words.width // 2, y - words.height // 2))
    img.paste(INK if color else 1, (0, 0), mask)
    return img


def next_change(age, seconds):
    """Seconds until draw() gives something else."""
    step = SLAM / len(SIZES)
    return step - age % step if age < SLAM else max(0.0, seconds - age)
