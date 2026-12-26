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

WEB_TIME = 4.8          # seconds for a hero to leap in and web the display
SWUNG, HUNG = 0.17, 0.25        # when the hero is at the middle, and drops
LANDED, SHOT = 0.31, 0.45       # when they're in a crouch, and fire
STUCK, SPUN = 0.5, 0.67         # when the web hits, and covers everything
TEAR = (0.76, 0.97)             # when it's torn open, with new behind it

# The hero's two poses, (x, y, half the thickness) at each joint, back to
# front. They're the ones in web/hero-leap.svg and web/hero-shoot.svg.
LEAPING = (((20, 58, 25), (108, 62, 18), (62, 128, 12), (44, 162, 8)),
           ((-20, 58, 25), (-112, 24, 18), (-74, 108, 12), (-50, 140, 8)),
           ((54, -46, 18), (118, -92, 14), (156, -150, 11), (170, -180, 16)),
           ((-54, -42, 18), (-122, -62, 14), (-176, -14, 11), (-200, 14, 16)),
           ((0, -34, 46), (0, 14, 32), (0, 52, 32)))
CROUCHING = (((22, 66, 25), (104, 72, 18), (176, 128, 12), (212, 138, 9)),
             ((-22, 64, 25), (-96, 34, 19), (-84, 112, 13), (-116, 136, 9)),
             ((0, -14, 46), (4, 24, 32), (4, 60, 32)),
             ((58, -14, 18), (96, 46, 14), (74, 112, 11), (71, 136, 16)),
             ((-57, -16, 18), (-108, 8, 15), (-122, -34, 14), (-126, -74, 19)))
HEADS = ((0, -88, 40), (6, -62, 42))
HAND = (-126, -92)              # where the web leaves it

SAND_TIME = 5.0         # seconds for dunes to bury one picture and blow off the next
RISES, CLEARS = (0.06, 0.52), (0.6, 0.95)
# The dunes, back to front: (starts, height, length, drift, where in its
# length), the sizes as parts of the display.
DUNES = ((0, 0.2, 0.95, 0.35, 0.1), (0.12, 0.26, 1.25, 0.5, 0.62), (0.26, 0.3, 1.6, 0.7, 0.35))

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


def hero_at(t):
    """Where the hero is at t: (pose, x, y), from the middle of the display and
    as parts of its width and height. The poses are 0, leaping, and 1."""
    if t < SWUNG:
        left = (1 - t / SWUNG) ** 1.6
        return 0, 0.75 * left, -0.03 - 0.95 * left + 0.5 * left * (1 - left)
    if t < HUNG:
        return 0, 0, -0.03 - 0.02 * math.sin((t - SWUNG) / (HUNG - SWUNG) * math.pi)
    if t < LANDED:
        return 0, 0, -0.03 + 0.07 * ((t - HUNG) / (LANDED - HUNG)) ** 2
    return 1, 0, 0


@functools.lru_cache(maxsize=4)
def web_joints(width, height, spokes, rings):
    """Where a web's threads cross, for each spoke from the middle out:
    [(x, y, how far out)]. The last ones are beyond the corners."""
    rng = random.Random(62)
    reach = math.hypot(width, height) / 2 * 1.2
    out = []
    for i in range(spokes):
        way = math.tau * (i + rng.uniform(-0.22, 0.22)) / spokes
        far = [reach * ((k + (rng.uniform(-0.12, 0.12) if 0 < k < rings else 0)) / rings) ** 1.15
               for k in range(rings + 1)]
        out.append([(width / 2 + math.cos(way) * r, height / 2 + math.sin(way) * r, r) for r in far])
    return out


def web_threads(joints, inner, outer):
    """The parts of the web between those distances from the middle, as lines."""
    lines, middle = [], joints[0][0]
    for spoke, after in zip(joints, joints[1:] + joints[:1]):
        x, y, far = spoke[-1]
        ux, uy = (x - middle[0]) / far, (y - middle[1]) / far
        if inner < outer:
            lines.append([(middle[0] + ux * r, middle[1] + uy * r) for r in (inner, min(outer, far))])
        for a, b in zip(spoke[1:], after[1:]):
            if inner < min(a[2], b[2]) and max(a[2], b[2]) <= outer:
                # It sags towards the middle.
                bend = [(a[i] + b[i]) / 2 + (middle[i] - (a[i] + b[i]) / 2) * 0.24 for i in (0, 1)]
                lines.append([tuple(a[i] * (1 - q) ** 2 + 2 * bend[i] * q * (1 - q) + b[i] * q * q
                                    for i in (0, 1)) for q in (0, 0.25, 0.5, 0.75, 1)])
    return lines


def web_hole(joints, far):
    """The outline of a hole torn that far from the middle."""
    (mx, my, _), points = joints[0][0], []
    for spoke, after in zip(joints, joints[1:] + joints[:1]):
        ends = [(s[-1][0] - mx, s[-1][1] - my) for s in (spoke, after)]
        ways = [math.atan2(y, x) for x, y in ends]
        half = ways[0] + ((ways[1] - ways[0]) % math.tau) / 2
        points += [(mx + math.cos(ways[0]) * far * 0.86, my + math.sin(ways[0]) * far * 0.86),
                   (mx + math.cos(half) * far * 1.08, my + math.sin(half) * far * 1.08)]
    return points


def web_grown(t):
    """How much of the web there is at t, from 0 to 1: (torn away, spun)."""
    spun = max(0.0, min(1.0, (t - STUCK) / (SPUN - STUCK)))
    torn = max(0.0, min(1.0, (t - TEAR[0]) / (TEAR[1] - TEAR[0])))
    return torn ** 1.7, 1 - (1 - spun) ** 1.6


@functools.lru_cache(maxsize=4)
def _hero(pose, height):
    """(shape, outline, where the middle is, scale) of the hero, as masks."""
    scale = height / (370, 280)[pose]
    big, left, up = 6, round(215 * scale) + 2, round((195, 115)[pose] * scale) + 2
    size = left * 2 + 4, height + 8
    img, whole = (Image.new("L", (size[0] * big, size[1] * big)) for _ in range(2))
    d, o = ImageDraw.Draw(img), ImageDraw.Draw(whole)

    def limb(joints, grow, color, *draws):
        for (ax, ay, a), (bx, by, b) in zip(joints, joints[1:] or joints):
            for i in range(25):
                x, y, r = (p + (q - p) * i / 24 for p, q in ((ax, bx), (ay, by), (a, b)))
                x, y = (x * scale + left) * big, (y * scale + up) * big
                r = max(0.9, r * scale * 0.95) * big + grow * big
                for draw in draws:
                    draw.ellipse([x - r, y - r, x + r, y + r], fill=color)
    for joints in (LEAPING, CROUCHING)[pose]:
        limb(joints, 1, 0, d)       # a dark edge between limbs
        limb(joints, 0, 255, d)
        limb(joints, 1.3, 255, o)
    x, y, r = HEADS[pose]
    limb([(x, y, r + 4)], 1, 0, d)
    limb([(x, y - 4, r), (x, y + 10, r * 0.8)], 0, 255, d)
    limb([(x, y, r + 4)], 1.3, 255, o)
    for side in (-1, 1):            # eyes
        points = [(x + side * 5, y + 16), (x + side * 34, y - 14), (x + side * 30, y + 14), (x + side * 16, y + 24)]
        d.polygon([((px * scale + left) * big, (py * scale + up) * big) for px, py in points], fill=0)
    shape, outline = (i.resize(size, Image.BOX).point(lambda v: 255 if v > 120 else 0).convert("1")
                      for i in (img, whole))
    return shape, outline, (left, up), scale


def web(img, old, new, t):
    """A masked hero leaps in, lands and fires a web that covers old; it tears
    open on new."""
    w, h = img.size
    fallen = max(0.0, (t - LANDED) / 0.1)       # the landing shakes old loose
    if fallen < 1:
        img.paste(old, (0, round(h * fallen * fallen)))
    d = ImageDraw.Draw(img)
    pose, x, y = hero_at(t)
    shape, outline, (left, up), scale = _hero(pose, h - 3)
    cx, cy = round(w / 2 + x * w), round((0.52, 0.41)[pose] * h + y * h)
    if t > 0:
        img.paste(0, (cx - left, cy - up), outline)
        img.paste(1, (cx - left, cy - up), shape)
    if 0 < t < HUNG:                # swinging on a thread
        hx, hy = cx + 172 * scale, cy - 190 * scale
        _draw_bolt(d, [(hx, hy), (hx + 30, -20)], 1)
    hx, hy = cx + HAND[0] * scale, cy + HAND[1] * scale
    if SHOT <= t < STUCK + 0.03:
        age = min(1, (t - SHOT) / (STUCK - SHOT))
        bx, by, r = hx + (w / 2 - hx) * age, hy + (h / 2 - hy) * age, 1 + 3 * age
        _draw_bolt(d, [(hx, hy), (bx, by)], 1)
        d.ellipse([bx - r - 1, by - r - 1, bx + r + 1, by + r + 1], fill=0)
        d.ellipse([bx - r, by - r, bx + r, by + r], fill=1)
    torn, spun = web_grown(t)
    if torn >= 1:
        img.paste(new)
    elif spun > 0:
        joints = web_joints(w, h, 12, 5)
        reach = joints[0][-1][2]
        if torn:
            hole = Image.new("1", img.size)
            ImageDraw.Draw(hole).polygon(web_hole(joints, torn * reach), fill=1)
            img.paste(new, (0, 0), hole)
        lines = web_threads(joints, torn * reach, spun * reach)
        for color, width in ((0, 3), (1, 1)):
            for line in lines:
                d.line(line, fill=color, width=width)


def _smooth(n):
    n = max(0.0, min(1.0, n))
    return n * n * (3 - 2 * n)


def dune_top(dune, x, t):
    """Where a dune's surface is at x, as parts of the display from the top left."""
    starts, high, long, drift, phase = dune
    up = _smooth((t - RISES[0] - starts * 0.3) / (RISES[1] - RISES[0] - starts * 0.3))
    u = ((x - drift * t) / long + phase) % 1    # a long slope up, then a short drop
    shape = _smooth(u / 0.72) if u < 0.72 else 1 - _smooth((u - 0.72) / 0.28)
    return 1.04 + high - up * (1.12 + high) - high * shape


def sand_cleared(y, t):
    """How far the wind has cleared a row, as a part of the width."""
    front = -0.28 + 1.5 * max(0.0, min(1.0, (t - CLEARS[0]) / (CLEARS[1] - CLEARS[0]))) ** 1.25
    return (front + 0.07 * math.sin(y * 9 + t * 14) + 0.045 * math.sin(y * 23 - t * 31)
            + 0.022 * math.sin(y * 61 + t * 47))


def sand_storm(t):
    """How much is in the air, from 0 to 1."""
    return _smooth(t / 0.4) * (1 - _smooth((t - 0.72) / 0.26))


@functools.lru_cache(maxsize=4)
def _speckle(width, height, every):
    """Scattered dots for sand, no two together."""
    img = Image.new("1", (width, height))
    img.putdata([(x + 2 * y + (y // 3) % 2) % every == 0 for y in range(height) for x in range(width)])
    return img


def sand(img, old, new, t):
    """Dunes rise and bury old, then the wind strips them off new."""
    w, h = img.size
    if t >= CLEARS[1]:
        img.paste(new)
    else:
        img.paste(old)
        d = ImageDraw.Draw(img)
        for i, dune in enumerate(DUNES):
            line = [(x, round(dune_top(dune, x / w, t) * h)) for x in range(0, w + 2, 2)]
            if min(y for _, y in line) > h:
                continue
            body = Image.new("1", (w, h))
            ImageDraw.Draw(body).polygon([*line, (w + 2, h + 2), (0, h + 2)], fill=1)
            img.paste(_speckle(w, h, (5, 4, 3)[i]), (0, 0), body)
            d.line([(x, y - 1) for x, y in line], fill=0, width=3)
            d.line(line, fill=1)
        if t >= CLEARS[0]:
            clear = Image.new("1", (w, h))
            c = ImageDraw.Draw(clear)
            for y in range(h):
                edge = sand_cleared(y / h, t) * w
                if edge >= 0:
                    c.line([(0, y), (edge, y)], fill=1)
            img.paste(new, (0, 0), clear)
    d = ImageDraw.Draw(img)
    rng = random.Random(65)
    for _ in range(round(70 * sand_storm(t)) if t < 1 else 0):
        x, y, speed = rng.random(), rng.randrange(h), rng.uniform(0.9, 2.0)
        left = ((x + t * SAND_TIME * speed) % 1.1 - 0.05) * w
        long = round(speed * 3)
        d.line([(left - long - 1, y), (left + 1, y)], fill=0)
        d.line([(left - long, y), (left, y)], fill=1)


# name: (function, seconds)
TRANSITIONS = {
    "scroll": (scroll, 2.0),
    "rain": (rain, RAIN_TIME + WIPE_TIME),
    "lightning": (lightning, STORM_TIME),
    "blossoms": (blossoms, BLOSSOM_TIME),
    "kunai": (kunai, KUNAI_TIME),
    "web": (web, WEB_TIME),
    "sand": (sand, SAND_TIME),
}

# When a module's `shout` appears, as a part of the transition. For any other,
# it's there with the first picture, before that.
SHOUT_AT = {"kunai": THROW[1]}
