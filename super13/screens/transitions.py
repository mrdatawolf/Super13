# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Animated changes from one full-screen 1-bit picture to the next.

Each one draws on img, a blank picture of the same size as old and new. t goes
from 0 to 1. The same t always gives the same picture, so frames can be
skipped on a slow display.
"""
import functools
import math
import random

from PIL import Image, ImageChops, ImageDraw

SCROLL_GAP = 4          # blank rows between the two pictures
RAIN_TIME = 2.0         # seconds of rain washing the old picture away
WIPE_TIME = 1.2         # seconds for the wipe that brings in the new one
RAIN_LANE = 2           # columns washed clean by one falling line
RAIN_FALL = 0.45        # how much of the rain one line takes to fall

# Lightning. Flashing faster than three times a second can cause seizures, so
# the strikes are well apart and only the last one lights the whole display.
STORM_TIME = 2.4
STRIKES = ((0.1, 0.24), (0.6, 0.76), (1.1, 0.47))   # seconds, and where along the display
STRIKE_TIME = 0.32      # seconds a bolt can be seen
CROSSING = (1.6, 1.73)  # when the large bolt from the side sets off and arrives

BLOSSOM_TIME = 4.0      # seconds of blossoms
BREEZE_EDGE = 50        # columns over which one picture thins out into the other

KUNAI_TIME = 3.4        # seconds for the throw and the pull
THROW = (0.05, 0.2)     # when the kunai sets off and hits, as parts of that
PULL = (0.46, 0.87)     # when the fighter is dragged back

# The fighter's limbs, from where the kunai hit: (x, y, thickness) at each
# joint, on a display 43 pixels high.
FIGHTER = (((9, -14, 10),),                                     # head
           ((2, -2, 7), (4, 5, 7), (8, 10, 6)),                 # body
           ((9, 10, 5), (18, 12, 4), (27, 8, 3)),               # legs
           ((8, 11, 5), (15, 18, 4), (25, 18, 3)))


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


def _bolt(rng, start, end, step, sway):
    """A jagged line of points from start to end."""
    (x0, y0), (x1, y1) = start, end
    n = max(2, round(max(abs(x1 - x0), abs(y1 - y0)) / step))
    across = abs(x1 - x0) > abs(y1 - y0)
    points = [start]
    for i in range(1, n):
        x, y, off = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, rng.uniform(-sway, sway)
        points.append((x, y + off) if across else (x + off, y))
    return [*points, end]


def _draw_bolt(d, points, width):
    # Dark around it, so it shows up against lit letters.
    if len(points) > 1:
        d.line(points, fill=0, width=width + 4)
        d.line(points, fill=1, width=width)


def lightning(img, old, new, t):
    """Bolts strike old, then a large one from the side leaves new in a flash."""
    d = ImageDraw.Draw(img)
    seconds, (w, h) = t * STORM_TIME, img.size
    leaves, lands = CROSSING
    rng = random.Random(21)
    side = _bolt(rng, (0, h * 0.25), (w - 1, h * 0.7), 9, h * 0.2)
    if seconds >= lands:
        since = seconds - lands
        if since < 0.1:
            img.paste(1, (0, 0, w, h))
        elif since < 0.2:
            img.paste(ImageChops.invert(new.convert("L")).convert("1"))
        else:
            img.paste(new)
            if since < 0.36:
                _draw_bolt(d, side, 1)
        return
    img.paste(old)
    for at, along in STRIKES:
        x, y = w * along, h * rng.uniform(0.45, 0.7)
        points = _bolt(rng, (x + rng.uniform(-0.1, 0.1) * w, 0), (x, y), 7, 6)
        fork = points[len(points) // 2]
        branch = _bolt(rng, fork, (fork[0] + rng.choice((-1, 1)) * h * 0.35, y), 4, 2)
        sparks = [(rng.uniform(-60, 60), rng.uniform(-50, 5)) for _ in range(6)]
        age = seconds - at
        if not 0 <= age < STRIKE_TIME:
            continue
        if age > 0.04:
            _draw_bolt(d, branch, 1)
        _draw_bolt(d, points[:max(2, round(len(points) * min(1, age / 0.06)))], 3 if age < 0.2 else 1)
        for dx, dy in sparks if age > 0.06 else ():
            sx, sy = x + dx * age, y + dy * age + 160 * age * age
            d.rectangle([sx - 1, sy - 1, sx + 1, sy + 1], fill=0)
            d.point([sx, sy], fill=1)
    if seconds >= leaves:
        grown = (seconds - leaves) / (lands - leaves)
        _draw_bolt(d, side[:max(2, round(len(side) * grown))], 3)


@functools.lru_cache(maxsize=256)
def _flower(petals, size, turn, thin):
    """(shape, outline) of a cherry blossom, or of one loose petal, as masks.
    turn is in steps of 15 degrees. thin is its height in quarters, for one
    seen partly edge on."""
    big = 8 * size
    img = Image.new("L", (big, big))
    d = ImageDraw.Draw(img)
    for i in range(petals):
        way = math.radians(turn * 15 + i * 360 / petals)
        reach, middle = (0.27, 0.23) if petals > 1 else (0, 0.4)
        x, y = big / 2 + math.cos(way) * reach * big, big / 2 + math.sin(way) * reach * big
        points = []
        for a in range(0, 360, 20):
            r = middle * big * (0.72 if a == 0 else 1)      # the notch at the tip
            u, v = math.cos(math.radians(a)) * r, math.sin(math.radians(a)) * r * 0.72
            points.append((x + u * math.cos(way) - v * math.sin(way),
                           y + u * math.sin(way) + v * math.cos(way)))
        d.polygon(points, fill=255)
    if petals > 1:
        r = big * 0.1
        d.ellipse([big / 2 - r, big / 2 - r, big / 2 + r, big / 2 + r], fill=0)
    high = max(2, round(size * thin / 4))
    shape = Image.new("L", (size + 2, size + 2))
    shape.paste(img.resize((size, high), Image.BOX), (1, 1 + (size - high) // 2))
    shape = shape.point(lambda v: 255 if v >= 110 else 0)
    outline = shape.copy()
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        outline = ImageChops.lighter(outline, ImageChops.offset(shape, dx, dy))
    return shape.convert("1"), outline.convert("1")


@functools.lru_cache(maxsize=2)
def _breeze(width, height):
    """How far along the breeze reaches each pixel: a rough edge, not a line."""
    rng = random.Random(8)
    img = Image.new("F", (width, height))
    img.putdata([x + rng.uniform(0, BREEZE_EDGE) for _ in range(height) for x in range(width)])
    return img


def blossoms(img, old, new, t):
    """Cherry blossoms drift past; old thins out on the breeze, then new thickens."""
    w, h = img.size

    def reached(start, end):
        far = (t - start) / (end - start) * (w + BREEZE_EDGE)
        return _breeze(w, h).point(lambda v: v * -1 + far).convert("L").point(
            lambda v: 255 if v else 0).convert("1")
    if t < 0.62:
        img.paste(old)
        img.paste(0, (0, 0), reached(0.1, 0.62))
    if t > 0.36:
        img.paste(new, (0, 0), reached(0.36, 0.9))
    rng = random.Random(31)
    for i in range(17):
        petals, size = (5, rng.choice((13, 15, 17))) if i % 3 == 0 else (1, rng.choice((6, 7, 8)))
        takes = rng.uniform(0.4, 0.55)
        start, x, drift = rng.uniform(0, 1 - takes), rng.uniform(-0.2, 0.85) * w, rng.uniform(20, 45)
        phase, turn, spin = rng.uniform(0, 6.3), rng.randrange(24), rng.uniform(-9, 9)
        age = (t - start) / takes
        if not 0 < age < 1:
            continue
        thin = 4 if petals > 1 else (4, 3, 2, 3)[int(age * 9 + phase) % 4]
        shape, outline = _flower(petals, size, round(turn + spin * age) % 24, thin)
        at = (round(x + drift * age + 5 * math.sin(age * 9 + phase)), round(-size - 2 + (h + size + 4) * age))
        img.paste(0, at, outline)       # dark around it, to show against a lit picture
        img.paste(1, at, shape)


def _draw_fighter(d, x, y):
    """The fighter being dragged: lit, with a dark edge and mask."""
    for grow, color in ((2, 0), (0, 1)):
        for limb in FIGHTER:
            for (ax, ay, a), (bx, by, b) in zip(limb, limb[1:] or limb):
                for i in range(9):
                    r = (a + (b - a) * i / 8 + grow) / 2
                    cx, cy = x + ax + (bx - ax) * i / 8, y + ay + (by - ay) * i / 8
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    d.line([(x + 4, y - 14), (x + 9, y - 17)], fill=0, width=2)     # eyes
    d.line([(x + 3, y - 2), (x + 6, y + 4), (x + 10, y + 9)], fill=0)   # an arm at the side


def _draw_chain(d, x, y, slack, t):
    """A chain from the left edge to x."""
    for i in range(max(0, round(x))):
        far = x - i
        cy = round(y + slack * math.sin(far / 9 - t * 60) * min(1, far / 14))
        d.line([(i, cy - 2), (i, cy + 2)], fill=0)
        link = round(far) % 6
        if link < 4:
            d.point([(i, cy - 1), (i, cy + 1)] if link in (1, 2) else (i, cy), fill=1)
        else:
            d.point((i, cy), fill=1)


def kunai(img, old, new, t):
    """A kunai on a chain flies across old, then drags a fighter back over it,
    leaving new behind them."""
    w, h = img.size
    img.paste(old)
    d = ImageDraw.Draw(img)
    y = h // 2 - 1
    if t >= PULL[1]:
        img.paste(new)
    elif t >= PULL[0]:
        age = (t - PULL[0]) / (PULL[1] - PULL[0])
        x = w + 6 - (w + 46) * (0.5 * age + 0.5 * age * age)
        edge = max(0, min(w, round(x + 13)))
        if edge < w:
            img.paste(new.crop((edge, 0, w, h)), (edge, 0))
        rng = random.Random(int(t * 45))
        for row in range(h):            # a ragged, burning edge
            reach = rng.randrange(1, 7)
            d.line([(edge - 2, row), (edge + reach, row)], fill=0)
            if rng.random() < 0.6:
                d.point((edge + reach + rng.randrange(5), row), fill=1)
        bob = round(math.sin(age * 12))
        _draw_fighter(d, round(x), y + bob)
        _draw_chain(d, x - 3, y + bob, 0, t)
    elif t >= THROW[0]:
        age = (t - THROW[0]) / (THROW[1] - THROW[0])
        x = min(w + 20, (w + 20) * age)
        _draw_chain(d, x - 17, y, 2 if age < 1.1 else 0, t)
        for grow, color in ((2, 0), (0, 1)):
            d.line([(x - 18, y), (x - 9, y)], fill=color, width=3 + grow)
            d.polygon([(x - 11 - grow, y), (x - 8, y - 4 - grow), (x + grow * 2, y),
                       (x - 8, y + 4 + grow)], fill=color)


# name: (function, seconds)
TRANSITIONS = {
    "scroll": (scroll, 2.0),
    "rain": (rain, RAIN_TIME + WIPE_TIME),
    "lightning": (lightning, STORM_TIME),
    "blossoms": (blossoms, BLOSSOM_TIME),
    "kunai": (kunai, KUNAI_TIME),
}

# When a module's `shout` appears, as a part of the transition. For any other,
# it's there with the first picture, before that.
SHOUT_AT = {"kunai": THROW[1]}
