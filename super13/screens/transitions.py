# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Animated changes from one full-screen 1-bit picture to the next.

Each one draws on img, a blank picture of the same size as old and new. t goes
from 0 to 1. The same t always gives the same picture, so frames can be
skipped on a slow display.
"""
import random

from PIL import ImageDraw

SCROLL_GAP = 4          # blank rows between the two pictures
RAIN_TIME = 2.0         # seconds of rain washing the old picture away
WIPE_TIME = 1.2         # seconds for the wipe that brings in the new one
RAIN_LANE = 2           # columns washed clean by one falling line
RAIN_FALL = 0.45        # how much of the rain one line takes to fall


def scroll(img, old, new, t):
    """old moves up off the top with new following from below."""
    distance = img.height + SCROLL_GAP
    up = round(distance * t)
    img.paste(old, (0, -up))
    img.paste(new, (0, distance - up))


def _drops(d, width, height, seconds):
    """Loose rain that falls without washing anything away."""
    rng = random.Random(13)
    for _ in range(width // 5):
        x, length = rng.randrange(width), rng.randint(4, 9)
        speed, wait = rng.uniform(35, 55), rng.uniform(0, RAIN_TIME / 2)
        if seconds < wait:
            continue    # the rain sets in gradually
        y = (seconds - wait) * speed % (height + length)
        # Dark on both sides, so the line shows up against lit letters.
        d.rectangle([x - 1, y - length, x + 1, y], fill=0)
        d.line([x, y - length, x, y], fill=1)


def rain(img, old, new, t):
    """Falling lines wash old away, then a wipe from the left leaves new."""
    d = ImageDraw.Draw(img)
    seconds = t * (RAIN_TIME + WIPE_TIME)
    washed = seconds / RAIN_TIME
    if washed < 1:
        img.paste(old)
        rng = random.Random(49)
        for x in range(0, img.width, RAIN_LANE):
            start, length = rng.uniform(0, 1 - RAIN_FALL), rng.randint(6, 12)
            fallen = (washed - start) / RAIN_FALL
            if fallen <= 0:
                continue
            head = round(fallen * (img.height + length))
            d.rectangle([x, 0, x + RAIN_LANE - 1, head + 1], fill=0)
            d.line([x, head - length, x, head], fill=1)
        _drops(d, img.width, img.height, seconds)
        return
    _drops(d, img.width, img.height, seconds)
    edge = round((seconds - RAIN_TIME) / WIPE_TIME * (img.width + 4))
    if edge > 0:
        img.paste(new.crop((0, 0, min(edge, img.width), img.height)))
        d.rectangle([edge - 4, 0, edge + 1, img.height], fill=0)
        d.rectangle([edge - 2, 0, edge - 1, img.height], fill=1)


# name: (function, seconds)
TRANSITIONS = {
    "scroll": (scroll, 2.0),
    "rain": (rain, RAIN_TIME + WIPE_TIME),
}
