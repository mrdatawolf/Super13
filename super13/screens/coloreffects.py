# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Animated changes between full-screen pictures on a small color display.

Such a display gets about 58 KB a second, so what counts is how little changes
from one frame to the next, and how few colors it has. Things that move are
flat, large and few. Like the ones in transitions.py, each effect is a function
of old, new and t, from 0 to 1, and frames can be skipped.
"""
import functools
import math
import os
import random
import re

from PIL import Image, ImageChops, ImageDraw

from .. import svg
from . import transitions as timing

NIGHT = (0, 0, 0)


def plain(img):
    """img with few colors and no faint glow, for while it moves."""
    made = getattr(img, "_plain", None)
    if made is None:
        made = img._plain = img.point([0 if v < 96 else 170 if v < 214 else 255 for v in range(256)] * 3)
    return made


def _rows(img):
    """The first and last rows with anything on them."""
    box = img.getbbox() or (0, 0, 1, 1)
    return box[1], box[3]


# ----------------------------------------------------------------- scroll

def scroll(old, new, t):
    """old moves up off the top with new following from below."""
    img = Image.new("RGB", old.size)
    old, new = plain(old), plain(new)
    # Only as far apart as the pictures need, so there's no empty time.
    (_, bottom), (top, _) = _rows(old), _rows(new)
    apart = min(img.height, bottom - top + 50)
    before, after = -round((bottom + 4) * t), round(max(apart, img.height - top) * (1 - t))
    img.paste(old.crop((0, 0, img.width, bottom)), (0, before))
    img.paste(new.crop((0, top, *new.size)), (0, top + after))
    return img


# ------------------------------------------------------------------- rain

LANE = 8                # columns washed clean by one drop
WATER = ((60, 92, 132), (150, 190, 226))


def _lanes(width):
    rng = random.Random(49)
    return [(x, rng.uniform(0, 0.55), rng.randint(26, 60)) for x in range(0, width, LANE)]


def rain(old, new, t):
    """Falling water washes old away, then a wiper leaves new."""
    w, h = old.size
    seconds = t * (timing.RAIN_TIME + timing.WIPE_TIME)
    washed = seconds / timing.RAIN_TIME
    img = old.copy() if washed < 1 else Image.new("RGB", old.size)
    d = ImageDraw.Draw(img)
    if washed < 1:
        colors = plain(old)
        top, bottom = _rows(old)
        for x, start, long in _lanes(w):
            fallen = (washed - start) / 0.45
            if fallen <= 0:
                continue
            head = round(fallen * (h + long))
            d.rectangle((x, 0, x + LANE - 1, head), fill=NIGHT)
            # It takes some of the color with it.
            at = min(bottom - 1, max(top, head))
            strip = colors.crop((x, top, x + LANE, max(top + 1, at))).resize((1, 1), Image.BOX)
            dye = tuple(min(255, 2 * v) for v in strip.getpixel((0, 0))) if head > top else NIGHT
            d.line((x + 3, head - long, x + 3, head), fill=dye if max(dye) > 40 else WATER[0], width=4)
            d.line((x + 3, head - 9, x + 3, head), fill=WATER[1], width=4)
    rng = random.Random(13)
    for _ in range(16):         # loose drops
        x, long, speed, wait = rng.randrange(w), rng.randint(14, 30), rng.uniform(330, 480), rng.uniform(0, 1.2)
        if seconds > wait:
            y = (seconds - wait) * speed % (h + long)
            d.line((x, y - long, x, y), fill=WATER[rng.random() < 0.3], width=2)
    if washed >= 1:
        # The wiper leans, and turns a little on its way across.
        age = (seconds - timing.RAIN_TIME) / timing.WIPE_TIME
        foot, tip = -60 + (w + 130) * age, -110 + (w + 180) * age
        clear = Image.new("1", (w, h))
        ImageDraw.Draw(clear).polygon([(-200, 0), (tip, 0), (foot, h), (-200, h)], fill=1)
        img.paste(new, (0, 0), clear)
        d.line((tip, 0, foot, h), fill=(38, 44, 52), width=13)
        d.line((tip - 3, 0, foot - 3, h), fill=(120, 132, 146), width=3)
    return img


# -------------------------------------------------------------- lightning

def _draw_bolt(d, points, width, power=1.0):
    if len(points) < 2:
        return
    for color, wide in (((24, 40, 110), width * 4), ((96, 140, 255), width * 2), ((255, 255, 255), width)):
        d.line(points, fill=tuple(round(v * power) for v in color), width=wide, joint="curve")


def lightning(old, new, t):
    """Bolts strike old, then a large one from the side leaves new in a flash."""
    w, h = old.size
    seconds, (leaves, lands) = t * timing.STORM_TIME, timing.CROSSING
    rng = random.Random(21)
    side = timing._bolt(rng, (0, h * 0.25), (w - 1, h * 0.7), 26, h * 0.16)
    if seconds >= lands:
        since = seconds - lands
        if since < 0.12:        # the only time the whole screen lights up
            return Image.new("RGB", (w, h), (200, 218, 255))
        img = new.copy()
        if since < 0.3:
            _draw_bolt(ImageDraw.Draw(img), side, 3)
        return img
    img = old.copy()
    d = ImageDraw.Draw(img)
    for at, along in timing.STRIKES:
        x, y = w * along, h * rng.uniform(0.45, 0.6)
        points = timing._bolt(rng, (x + rng.uniform(-0.12, 0.12) * w, 0), (x, y), 22, 20)
        limbs = []
        for part in (0.35, 0.65):
            fork = points[round(part * (len(points) - 1))]
            end = fork[0] + rng.choice((-1, 1)) * h * rng.uniform(0.14, 0.24), fork[1] + h * 0.17
            limbs.append(timing._bolt(rng, fork, end, 16, 9))
        sparks = [(rng.uniform(-260, 260), rng.uniform(-260, 20)) for _ in range(9)]
        age = seconds - at
        if not 0 <= age < 0.42:
            continue
        if age < 0.3:
            power = 1.0 if age < 0.18 else 0.5
            for limb in limbs:
                _draw_bolt(d, limb, 1, power)
            _draw_bolt(d, points, 3, power)
        for dx, dy in sparks if age > 0.05 else ():
            sx, sy = x + dx * age, y + dy * age + 700 * age * age
            d.rectangle((sx - 2, sy - 2, sx + 2, sy + 2), fill=(255, 214, 120))
    if seconds >= leaves:
        grown = (seconds - leaves) / (lands - leaves)
        _draw_bolt(d, side[:max(2, round(len(side) * grown))], 4)
    return img


# --------------------------------------------------------------- blossoms

PETAL, DEEP, HEART = (255, 188, 212), (236, 120, 164), (196, 48, 100)
CELLS = 12              # size of the squares that one picture gives way to the other in
STEPS = 12              # how many ways round a flower is drawn


@functools.lru_cache(maxsize=128)
def _flower(petals, size, turn, thin):
    """(picture, mask) of a blossom or a loose petal. turn is in steps, thin
    its height in quarters for one seen partly edge on."""
    big = 4 * size
    img, mask = Image.new("RGB", (big, big), DEEP), Image.new("L", (big, big))
    d, m = ImageDraw.Draw(img), ImageDraw.Draw(mask)
    for i in range(petals):
        way = math.tau * (turn / STEPS / petals + i / petals) if petals > 1 else math.tau * turn / STEPS
        reach, middle = (0.27, 0.23) if petals > 1 else (0, 0.44)
        x, y = big / 2 + math.cos(way) * reach * big, big / 2 + math.sin(way) * reach * big

        def shape(scale):
            points = []
            for a in range(0, 360, 20):
                r = middle * big * scale * (0.75 if a == 0 else 1)      # the notch at the tip
                u, v = math.cos(math.radians(a)) * r, math.sin(math.radians(a)) * r * 0.74
                points.append((x + u * math.cos(way) - v * math.sin(way),
                               y + u * math.sin(way) + v * math.cos(way)))
            return points
        m.polygon(shape(1), fill=255)
        d.polygon(shape(0.86), fill=PETAL)
    if petals > 1:
        r = big * 0.085
        d.ellipse((big / 2 - r, big / 2 - r, big / 2 + r, big / 2 + r), fill=HEART)
    high = max(3, size * thin // 4)
    mask = mask.resize((size, high), Image.BOX).point(lambda v: 255 if v > 127 else 0)
    # Few colors: no blending where they meet.
    return img.resize((size, high), Image.NEAREST), mask


@functools.lru_cache(maxsize=2)
def _breeze(columns, rows):
    """How far along the breeze reaches each square."""
    rng = random.Random(8)
    return [x + y * 0.25 + rng.uniform(0, 9) for y in range(rows) for x in range(columns)]


def _reached(size, start, end, t):
    """A mask of what the breeze has passed."""
    columns, rows = -(-size[0] // CELLS), -(-size[1] // CELLS)
    squares = _breeze(columns, rows)
    far = (t - start) / (end - start) * (max(squares) + 0.01)
    mask = Image.new("L", (columns, rows))
    mask.putdata([255 if v <= far else 0 for v in squares])
    return mask.resize((columns * CELLS, rows * CELLS), Image.NEAREST).crop((0, 0, *size))


def blossoms(old, new, t):
    """Cherry blossoms drift past on a breeze that takes old and brings new."""
    w, h = old.size
    img = old.copy()
    if t > 0.08:
        img.paste(NIGHT, (0, 0), _reached(old.size, 0.08, 0.55, t))
    if t > 0.4:
        img.paste(new, (0, 0), _reached(old.size, 0.4, 0.92, t))
    rng = random.Random(31)
    for i in range(13):
        petals, size = (5, rng.choice((44, 54, 66))) if i % 2 == 0 else (1, rng.choice((18, 24)))
        takes = rng.uniform(0.42, 0.55)
        start, x, drift = rng.uniform(0, 1 - takes), rng.uniform(-0.2, 0.85) * w, rng.uniform(60, 130)
        phase, turn, spin = rng.uniform(0, 6.3), rng.randrange(STEPS), rng.uniform(-8, 8)
        age = (t - start) / takes
        if not 0 < age < 1:
            continue
        thin = 4 if petals > 1 else (4, 3, 2, 3)[int(age * 9 + phase) % 4]
        shape, mask = _flower(petals, size, round(turn + spin * age) % STEPS, thin)
        img.paste(shape, (round(x + drift * age + 14 * math.sin(age * 9 + phase)),
                          round(-size + (h + size) * age)), mask)
    return img


# ------------------------------------------------------------------ kunai

# The fighter, as in web/kunai.js: from where the kunai hit, (x, y, thickness)
# at each joint, for one about 300 high.
HEAD = (50, -80, 25)
BODY = ((14, -12, 33), (38, 34, 27), (62, 74, 27))
ARMS = (((36, -24, 15), (70, 14, 12), (88, 56, 9)), ((24, -18, 17), (50, 28, 13), (82, 62, 10)))
LEGS = (((66, 80, 23), (128, 106, 17), (190, 88, 12)), ((60, 84, 26), (112, 128, 19), (178, 128, 13)))
SCALE = 0.86
DARK, BLUE, DEEP_BLUE, SKIN, STEEL = (28, 36, 50), (30, 116, 208), (18, 74, 142), (204, 146, 106), (150, 170, 192)
FIRE = ((190, 36, 8), (255, 112, 16), (255, 200, 70))


def _limb(d, a, b, color):
    (ax, ay, ar), (bx, by, br) = a, b
    way = math.atan2(by - ay, bx - ax) + math.pi / 2
    u, v = math.cos(way), math.sin(way)
    d.polygon([(ax + u * ar, ay + v * ar), (bx + u * br, by + v * br),
               (bx - u * br, by - v * br), (ax - u * ar, ay - v * ar)], fill=color)
    for x, y, r in (a, b):
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _between(a, b, at):
    return tuple(p + (q - p) * at for p, q in zip(a, b))


@functools.lru_cache(maxsize=1)
def _fighter():
    """(picture, mask, where the kunai is in it)."""
    zoom, left, up = 2, 40, 125
    img = Image.new("RGB", (260 * zoom, 290 * zoom), NIGHT)

    def at(*joints):
        return [tuple(v * zoom for v in (x + left, y + up, r)) for x, y, r in joints]
    d = ImageDraw.Draw(img)

    def hand(a, b, color):
        way = math.atan2(b[1] - a[1], b[0] - a[0])
        far = b[0] + math.cos(way) * b[2] * 1.7, b[1] + math.sin(way) * b[2] * 1.7, b[2] * 0.72
        _limb(d, b, far, color)

    def arm(joints, skin, sleeve, edge):
        a, b, c = at(*joints)
        if edge:
            wider = [(x, y, r + 4 * zoom) for x, y, r in (a, b, c)]
            _limb(d, wider[0], wider[1], NIGHT)
            _limb(d, wider[1], wider[2], NIGHT)
        _limb(d, a, b, skin)
        _limb(d, b, c, sleeve)
        _limb(d, _between(b, c, 0.4), _between(b, c, 0.55), STEEL)
        hand(b, c, DARK)

    def leg(joints, guard):
        a, b, c = at(*joints)
        _limb(d, a, b, DARK)
        _limb(d, b, c, DARK)
        hand(b, c, DARK)
        _limb(d, _between(b, c, 0.22), _between(b, c, 0.86), guard)

    def polygon(points, color):
        d.polygon([((x + left) * zoom, (y + up) * zoom) for x, y in points], fill=color)
    arm(ARMS[0], (160, 108, 76), DEEP_BLUE, False)
    leg(LEGS[0], DEEP_BLUE)
    leg(LEGS[1], BLUE)
    body = at(*BODY)
    _limb(d, body[0], body[1], DARK)
    _limb(d, body[1], body[2], DARK)
    _limb(d, body[0], at((42, -66, 13))[0], DARK)
    polygon([(-10, -36), (12, -45), (36, -42), (44, 2), (74, 56), (52, 84), (18, 40), (-4, 0)], BLUE)
    _limb(d, *at((32, 74, 5), (88, 50, 5)), STEEL)
    arm(ARMS[1], SKIN, BLUE, True)
    x, y, r = at(HEAD)[0]
    d.ellipse((x - r, y - r * 1.15, x + r, y + r * 1.15), fill=DARK)
    polygon([(26, -87), (34, -96), (52, -92), (50, -82), (30, -79)], SKIN)
    polygon([(29, -88), (37, -90), (37, -85), (30, -84)], (255, 255, 255))
    polygon([(25, -78), (44, -76), (62, -80), (58, -58), (40, -50), (28, -58)], BLUE)
    # An outline: cold light in front and firelight behind.
    shape = img.convert("L").point(lambda v: 255 if v else 0)
    size = round(img.width / zoom * SCALE), round(img.height / zoom * SCALE)
    small = img.resize(size, Image.NEAREST)      # adds no colors
    shape = shape.resize(size, Image.BOX).point(lambda v: 255 if v > 127 else 0)
    out = Image.new("RGB", size)
    whole = Image.new("L", size)
    for dx, dy, color in ((3, 1, FIRE[1]), (2, 2, FIRE[1]), (-2, -1, (150, 205, 255)), (-1, -2, (150, 205, 255))):
        moved = ImageChops.offset(shape, dx, dy)
        out.paste(color, (0, 0), moved)
        whole = ImageChops.lighter(whole, moved)
    out.paste(small, (0, 0), shape)
    return out, ImageChops.lighter(whole, shape), (round(left * SCALE), round(up * SCALE))


def _chain(d, x, y, slack, t):
    """A chain from the left edge to x."""
    def at(far):
        return y + slack * math.sin(far / 60 - t * 60) * min(1, far / 80)
    links = max(0, math.ceil(x / 13))
    d.line([(x - far, at(far)) for far in range(0, math.ceil(x) + 13, 13)] or [(x, y)] * 2, fill=NIGHT, width=13)
    for i in range(links):
        far = 13 * i + 6
        cx, cy = x - far, at(far)
        if i % 2:
            d.line((cx - 7, cy, cx + 7, cy), fill=(132, 140, 152), width=3)
        else:
            d.ellipse((cx - 8, cy - 5, cx + 8, cy + 5), outline=(208, 214, 224), width=2)


def _kunai(d, x, y, hit):
    """The kunai with its point at x, y, or its blade out of sight."""
    x += 44 if hit else 0
    d.ellipse((x - 120, y - 10, x - 100, y + 10), fill=NIGHT, outline=(208, 214, 224), width=4)
    d.rectangle((x - 100, y - 7, x - 58, y + 7), fill=NIGHT)
    d.rectangle((x - 100, y - 5, x - 58, y + 5), fill=(150, 44, 26))
    for i in range(4):
        d.line((x - 96 + i * 10, y + 5, x - 91 + i * 10, y - 5), fill=(224, 168, 66), width=2)
    if hit:
        d.polygon([(x - 62, y), (x - 50, y - 13), (x - 40, y - 13), (x - 40, y + 13), (x - 50, y + 13)],
                  fill=(186, 196, 208))
        return
    blade = [(x - 62, y), (x - 48, y - 17), (x, y), (x - 48, y + 17)]
    d.polygon(blade, fill=(140, 150, 164))
    d.polygon(blade[:3], fill=(236, 242, 250))
    d.line([*blade, blade[0]], fill=NIGHT, width=3)


def kunai(old, new, t):
    """A kunai on a chain flies across old, then drags a fighter back over it,
    leaving new behind them."""
    w, h = old.size
    (throws, hits), (pulls, ends), y = timing.THROW, timing.PULL, h // 2 - 16
    if t >= ends:
        return new.copy()
    if t < pulls:
        img = old.copy()
        if t < throws:
            return img
        d = ImageDraw.Draw(img)
        age = (t - throws) / (hits - throws)
        x = min(w + 34, (w + 34) * age)
        _chain(d, x - 119, y, 10 if age < 1 else 0, t)
        _kunai(d, x, y, False)
        since = (t - hits) * timing.KUNAI_TIME
        if 0 < since < 0.35:
            rng = random.Random(5)
            for _ in range(10):
                way, speed = rng.uniform(-1.1, 1.1), rng.uniform(150, 420)
                sx, sy = w - math.cos(way) * speed * since, y + math.sin(way) * speed * since
                d.rectangle((sx - 2, sy - 2, sx + 3, sy + 2), fill=FIRE[2])
        return img
    age = (t - pulls) / (ends - pulls)
    x = w + 30 - (w + 260) * (0.5 * age + 0.5 * age * age)
    edge = max(0, min(w, round(x + 80)))
    img = old.copy()
    img.paste(new.crop((edge, 0, w, h)), (edge, 0))
    d = ImageDraw.Draw(img)
    rng = random.Random(int(t * 40))
    for row in range(0, h, 20):         # fire along the edge between the pictures
        reach = rng.randint(16, 46)
        for color, part in zip(FIRE, (1, 0.62, 0.28)):
            d.polygon([(edge - 8, row - 3), (edge - 8, row + 23), (edge + reach * part, row + rng.randint(2, 14))],
                      fill=color)
    shape, mask, (fx, fy) = _fighter()
    bob = round(4 * math.sin(age * 12))
    img.paste(shape, (round(x) - fx, y - fy + bob), mask)
    _chain(d, x - 78, y + bob, 0, t)
    _kunai(d, x - 3, y + bob, True)
    return img


# -------------------------------------------------------------------- web

HEROES = tuple(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", name)
               for name in ("hero-leap.svg", "hero-shoot.svg"))
MIDDLES = ((236 / 446, 212 / 402), (196 / 430, 134 / 296))      # where 0, 0 is in them
SILK = (228, 236, 246)
SUIT = ((7, 8, 13), (138, 10, 24), (211, 20, 31), (245, 67, 74), (13, 39, 102), (27, 80, 196), (74, 140, 255),
        (185, 210, 238), (255, 255, 255))


@functools.lru_cache(maxsize=4)
def _hero(pose, height):
    """(picture, mask, scale) of the hero in few colors, or None if this
    computer can't draw SVGs."""
    try:
        with open(HEROES[pose], "rb") as f:
            # Without the finest lines, which take long to send.
            plainer = re.sub(rb'<path [^>]*stroke-width="1\.[12]"[^>]*/>', b"", f.read())
        img = svg.render(plainer, (4 * height, height)).convert("RGBA")
    except (OSError, svg.SvgError):
        return None
    mask = img.getchannel("A").point(lambda v: 255 if v > 127 else 0)
    palette = Image.new("P", (1, 1))
    palette.putpalette([v for color in SUIT for v in color])
    few = img.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE).convert("RGB")
    return few, mask, img.height / (402, 296)[pose]


def web(old, new, t):
    """A masked hero leaps in, lands and fires a web that covers old; it tears
    open on new."""
    torn, spun = timing.web_grown(t)
    if torn >= 1:
        return new.copy()
    w, h = old.size
    # The landing knocks old out, so that the hero stands out.
    img = old.copy() if t < timing.LANDED else Image.new("RGB", old.size)
    if t <= 0:
        return img
    d = ImageDraw.Draw(img)
    pose, x, y = timing.hero_at(t)
    hero = _hero(pose, round(h * (0.72, 0.7)[pose]))
    cx, cy, scale = round(w / 2 + x * w), round((0.5, 0.52)[pose] * h + y * h), 0.62
    if hero:
        shape, mask, scale = hero
        if t < timing.HUNG:         # swinging on a thread
            hx, hy = cx + 172 * scale, cy - 186 * scale
            _thread(d, [(hx, hy), (hx + 60, -60)])
        img.paste(shape, (round(cx - MIDDLES[pose][0] * shape.width),
                          round(cy - MIDDLES[pose][1] * shape.height)), mask)
    since = (t - timing.LANDED) * timing.WEB_TIME
    if 0 <= since < 0.3:            # dust
        for side in (-1, 1):
            for i in range(4):
                px, py = cx + side * (70 + i * 34 + 190 * since), cy + 150 * scale - i * 5 - 40 * since
                r = (9 - i) * (1 - since / 0.3)
                d.ellipse((px - r, py - r, px + r, py + r), fill=(120, 128, 140))
    if timing.SHOT <= t < timing.STUCK + 0.02:
        age = min(1, (t - timing.SHOT) / (timing.STUCK - timing.SHOT))
        hx, hy = cx + timing.HAND[0] * scale, cy + timing.HAND[1] * scale
        bx, by, r = hx + (w / 2 - hx) * age, hy + (h / 2 - hy) * age, 5 + 17 * age * age
        _thread(d, [(hx, hy), (bx, by)])
        d.ellipse((bx - r, by - r, bx + r, by + r), fill=SILK, outline=NIGHT, width=2)
    return _webbed(img, new, torn, spun)


def webbing(old, new, t):
    """A web spins out over old, then tears open on new."""
    torn, spun = timing.web_grown(timing.web_alone(t))
    return new.copy() if torn >= 1 else _webbed(old.copy(), new, torn, spun)


def _webbed(img, new, torn, spun):
    """img with that much of a web over it, and new where it's torn."""
    (w, h), d = img.size, ImageDraw.Draw(img)
    if spun > 0:
        joints = timing.web_joints(w, h, 14, 7)
        reach = joints[0][-1][2]
        if torn:
            hole = Image.new("1", img.size)
            ImageDraw.Draw(hole).polygon(timing.web_hole(joints, torn * reach), fill=1)
            img.paste(new, (0, 0), hole)
        lines = timing.web_threads(joints, torn * reach, spun * reach)
        for line in lines:
            d.line(line, fill=NIGHT, width=6)
        for line in lines:
            d.line(line, fill=SILK, width=3)
    return img


def _thread(d, line):
    d.line(line, fill=NIGHT, width=7)
    d.line(line, fill=SILK, width=3)


# ------------------------------------------------------------------- sand

# Each dune's crest, and its sand from the top down.
SAND = (((214, 160, 98), (132, 88, 46)), ((232, 176, 106), (156, 100, 48)), ((255, 212, 142), (182, 120, 58)))
SHADE = (108, 66, 28)       # its ripples


def sand(old, new, t):
    """Dunes rise and bury old, then the wind strips them off new."""
    w, h = old.size
    if t >= timing.CLEARS[1]:
        img = new.copy()
    else:
        img = old.copy()
        d = ImageDraw.Draw(img)
        for dune, (crest, body) in zip(timing.DUNES, SAND):
            line = [(x, round(timing.dune_top(dune, x / w, t) * h)) for x in range(0, w + 8, 8)]
            if min(y for _, y in line) > h:
                continue
            d.polygon([*line, (w + 8, h + 8), (0, h + 8)], fill=body)
            for down in (34, 78, 130, 190, 258):
                d.line([(x, y + down) for x, y in line], fill=SHADE, width=2)
            d.line(line, fill=crest, width=3)
        if t >= timing.CLEARS[0]:
            edge = [(timing.sand_cleared(y / h, t) * w, y) for y in range(0, h + 6, 6)]
            clear = Image.new("1", (w, h))
            ImageDraw.Draw(clear).polygon([(-300, 0), *edge, (-300, h + 6)], fill=1)
            img.paste(new, (0, 0), clear)
            d.line(edge, fill=SAND[2][0], width=3)
    d = ImageDraw.Draw(img)
    rng = random.Random(65)
    for _ in range(round(34 * timing.sand_storm(t)) if t < 1 else 0):
        x, y, speed = rng.random(), rng.randrange(h), rng.uniform(0.7, 1.5)
        left = ((x + t * timing.SAND_TIME * speed) % 1.15 - 0.08) * w
        d.line((left - 20 * speed, y, left, y), fill=SAND[2][0], width=2 + (speed > 1.2))
    return img


# ------------------------------------------------------------------ speed

CAR = os.path.join(os.path.dirname(HEROES[0]), "car.svg")
PAINT = ((4, 8, 10), (24, 30, 34), (74, 85, 92), (150, 162, 170), (255, 255, 255), (11, 106, 23), (31, 174, 34),
         (79, 224, 54), (182, 255, 140), (29, 95, 208), (106, 168, 255), (255, 246, 207))
AIR = ((52, 66, 78), (128, 150, 166), (226, 238, 246))      # speed lines, the nearest last
BAND = 10               # rows of a torn edge that move together


@functools.lru_cache(maxsize=2)
def _car(width):
    """(picture, mask) of the car in few colors, or None if this computer
    can't draw SVGs."""
    try:
        with open(CAR, "rb") as f:
            img = svg.render(f.read(), (width, width)).convert("RGBA")
    except (OSError, svg.SvgError):
        return None
    palette = Image.new("P", (1, 1))
    palette.putpalette([v for color in PAINT for v in color])
    few = img.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE).convert("RGB")
    return few, img.getchannel("A").point(lambda v: 255 if v > 127 else 0)


def speed(old, new, t):
    """A car tears old away as it arrives, races along, then leaves new behind it."""
    if t >= 1:
        return new.copy()
    img = old.copy()
    if t <= 0:
        return img
    w, h = img.size
    d = ImageDraw.Draw(img)
    for i, (gone, there) in enumerate(zip(*timing.torn_edges(t, math.ceil(h / BAND)))):
        y = i * BAND
        if gone > 0:
            d.rectangle((0, y, gone * w, y + BAND - 1), fill=NIGHT)
            if gone < 1.15:
                d.line(((gone - 0.14) * w, y + 4, gone * w, y + 4), fill=AIR[i % 3], width=3)
        if there > 0:
            img.paste(new.crop((0, y, min(w, round(there * w)), y + BAND)), (0, y))
            if there < 1.15:
                d.line((there * w, y + 4, (there + 0.16) * w, y + 4), fill=AIR[i % 3], width=3)
    for left, right, y, near in timing.speed_lines(t, 20):
        d.line((left * w, y * h, right * w, y * h), fill=AIR[min(2, int(near * 3))], width=2 + round(3 * near))
    car = _car(round(w * 0.74))
    if car:
        shape, mask = car
        img.paste(shape, (round((0.5 + timing.car_at(t)) * w - shape.width / 2), (h - shape.height) // 2), mask)
    return img


# ------------------------------------------------------------------- beam

BEAM = ((70, 130, 255), (255, 206, 92), (255, 255, 255))    # sparkles, the brightest last
GRAIN = 8               # the size of the pieces a picture breaks into


@functools.lru_cache(maxsize=2)
def _pieces(across, down):
    rng = random.Random(1701)
    return [[rng.random() for _ in range(across)] for _ in range(down)]


def beam(old, new, t):
    """old breaks up into rising sparkles, then new forms out of falling ones."""
    if t <= 0 or t >= 1:
        return (new if t else old).copy()
    w, h = old.size
    img = Image.new("RGB", old.size)
    pieces = _pieces(math.ceil(w / GRAIN), math.ceil(h / GRAIN))
    places = timing.lit_part(old), timing.lit_part(new)
    rows = timing.beam_rows(len(pieces), t, *places)
    for which, picture in enumerate((old, new)):
        mask = Image.new("1", (len(pieces[0]), len(pieces)))
        mask.putdata([255 * (piece < there[which]) for line, there in zip(pieces, rows) for piece in line])
        mask = mask.resize((mask.width * GRAIN, mask.height * GRAIN), Image.NEAREST).crop((0, 0, w, h))
        img.paste(picture, (0, 0), mask)
    d = ImageDraw.Draw(img)
    for i, (x, y, bright) in enumerate(timing.beam_sparks(t, 110, *places)):
        x, y, long = x * w, y * h, 3 + 13 * bright
        color = BEAM[2] if bright > 0.8 else BEAM[i % 2]
        d.line((x, y - long, x, y + long), fill=color, width=2)
        d.line((x - long / 3, y, x + long / 3, y), fill=color, width=2)
    return img


# --------------------------------------------------------------- pullback

HALL = ((255, 62, 120), (255, 196, 46), (52, 208, 232))     # the frames, in turn


def _dimmed(img, light):
    """img at one of a few brightnesses, so that few frames differ."""
    light = round(light * 5) / 5
    return img if light >= 1 else img.point(lambda v: round(v * light))


def pullback(old, new, t):
    """We're drawn back down a hall as old shrinks away, then new fades in."""
    if t <= 0 or t >= 1:
        return (new if t else old).copy()
    (light, shown), (depth, frames) = timing.hall_light(t), timing.hall(t)
    img = Image.new("RGB", old.size)
    if light:
        w, h = img.size
        left, top, right, bottom = timing.hall_box(img.size, depth)
        img.paste(old.resize((max(1, right - left + 1), max(1, bottom - top + 1)), Image.BILINEAR), (left, top))
        d = ImageDraw.Draw(img)
        if depth > 1.02:
            for x, y, u, v in ((0, 0, left, top), (w, 0, right, top), (0, h, left, bottom), (w, h, right, bottom)):
                d.line((x, y, u, v), fill=(70, 78, 92), width=2)
            for far, i in [(depth, 0), *frames]:
                d.rectangle(timing.hall_box(img.size, far), outline=HALL[i % 3], width=max(1, round(6 / far)))
        img = _dimmed(img, light)
    return ImageChops.lighter(img, _dimmed(new, shown)) if shown else img


# ------------------------------------------------------------ inscription

HOT, FIRE, EMBER = (255, 240, 170), (255, 150, 30), (190, 60, 0)


def inscription(old, new, t):
    """Letters of fire are written across old, burning it away, then cool as
    new appears."""
    if t <= 0 or t >= 1:
        return (new if t else old).copy()
    w, h = old.size
    shown = timing._smooth(timing._part(t, timing.COOLED))
    img = Image.new("RGB", old.size)
    d = ImageDraw.Draw(img)
    pen = timing.written(t) * w
    if t < timing.WRITTEN[1]:
        step = 10
        for i, r in enumerate(timing._rows_torn(-(-h // step), 33)):
            edge = max(0, min(w, round(pen + 24 * r)))
            box = (edge, i * step, w, min(h, (i + 1) * step))
            if edge < w:
                img.paste(plain(old).crop(box), box[:2])
                if edge:
                    d.rectangle((edge - 4, box[1], edge, box[3] - 1), fill=FIRE)
    flaring = timing.FLARE[0] < t < timing.FLARE[1]
    size = max(1, round(timing.script(w, h)[1] / 11))
    for age, thick, points in timing.strokes_at(old.size, t):
        color = HOT if flaring or age < 0.08 else FIRE if t < timing.COOLED[0] + 0.05 else EMBER
        d.line(points, fill=color, width=size * thick + flaring, joint="curve")
    if not shown:
        return img
    return ImageChops.lighter(_dimmed(img, 1 - shown), _dimmed(new, shown))


# ----------------------------------------------------------------- katana

INK_OF = {"suit": (196, 22, 34), "dark": (22, 22, 28), "eye": (255, 255, 255), "steel": (205, 214, 226)}


def katana(old, new, t):
    """A masked swordsman looks up over the bottom edge, waves, and cuts old
    into four. Three pieces fall; he has to kick the last one off new."""
    w, h = old.size
    seconds, scale = t * timing.KATANA_TIME, timing.katana_scale(w, h)
    if seconds < timing.FALLS:
        img = old.copy()
        d = ImageDraw.Draw(img)
    else:
        img = new.copy()
        d = ImageDraw.Draw(img)
        for piece in timing.katana_pieces(seconds, w, h):
            a, b, c = timing.paste_piece(img, old, piece)
            d.line([b, a, c], fill=INK_OF["steel"], width=2)
    for start, end, age in timing.katana_cuts(seconds, w, h):
        if seconds < timing.FALLS:
            d.line([start, end], fill=NIGHT, width=7)
            d.line([start, end], fill=INK_OF["eye"], width=5 if age < 0.1 else 1)
    up, across, shapes = timing.swordsman(seconds, max(70, min(150, 0.29 * w / scale)))
    if up > -60:
        x0, y0 = w / 2 + across * scale, h - up * scale
        for color, shape in shapes:
            if color != "eye":
                timing._solid(d, shape, x0, y0, scale, 3, NIGHT)
            timing._solid(d, shape, x0, y0, scale, 0, INK_OF[color])
    return img


# ------------------------------------------------------------------ trunk

SKY = (246, 190, 92)
IN_VIEW = {"suit": (20, 17, 20), "skin": (214, 150, 108), "shirt": (250, 244, 230)}


def trunk(old, new, t):
    """A lid slams on old. It opens, two people in suits look in at us from
    above, and it's slammed again with new on it."""
    if t <= 0 or t >= 1:
        return (new if t > 0 else old).copy()
    w, h = old.size
    seconds, scale = t * timing.TRUNK_TIME, timing.trunk_scale(w, h)
    lid = timing.trunk_lid(seconds)
    edge = round(h * lid)
    if seconds < timing.OPENS[0]:
        img = old.copy()
        d = ImageDraw.Draw(img)
    else:
        img = Image.new("RGB", old.size, SKY)
        d = ImageDraw.Draw(img)
        if lid < 0.9:
            for color, shape in timing.trunk_people(seconds, max(46, min(78, 0.17 * w / scale))):
                if color != "suit":
                    timing._solid(d, shape, w / 2, h, scale, 2, IN_VIEW["suit"])
                timing._solid(d, shape, w / 2, h, scale, 0, IN_VIEW[color])
            img.paste(NIGHT, (0, 0), timing.trunk_sides(old.size, 13, 36))
    if edge > 0:
        d.rectangle((0, 0, w, edge), fill=NIGHT)
        if seconds >= timing.SLAMS[1]:
            img.paste(plain(new) if lid < 1 else new, (0, edge - h))
        if edge < h and seconds < timing.SLAM_TIME:
            d.line((0, edge, w, edge), fill=SKY, width=3)
    return img


# ------------------------------------------------------------------ montage

TRIP = {"dark": (28, 26, 28), "taxi": (244, 196, 48), "lamp": (255, 236, 160), "glass": (226, 238, 236),
        "sky": (92, 168, 206), "haze": (70, 142, 182), "cloud": (238, 246, 248), "plane": (250, 248, 240), "wing": (196, 48, 40),
        "porthole": (44, 74, 98), "bar": (206, 112, 62), "whiskey": (150, 66, 14), "page": (224, 218, 190), "photo": (186, 200, 190),
        "line": (150, 146, 128), "rim": (224, 218, 190), "stamp": (74, 38, 24), "ink": (176, 24, 30)}


def montage(old, new, t):
    """A taxi, a plane, a drink and a passport slam in, one after the other.
    The stamp comes down on everything, and leaves new."""
    if t <= 0 or t >= 1:
        return (new if t > 0 else old).copy()
    w, h = old.size
    seconds, scale = t * timing.MONTAGE_TIME, timing.montage_scale(w, h)
    if seconds >= timing.STAMPS[1]:
        img, edge = new.copy(), round(h * timing.montage_stamp(seconds))
        if edge > 0:
            d = ImageDraw.Draw(img)
            d.rectangle((0, 0, w, edge), fill=TRIP["stamp"])
            d.rectangle((0, edge - 8, w, edge), fill=TRIP["ink"])
        return img
    img = old.copy()
    for shot, age, off in timing.montage_shots(seconds):
        back, shapes = timing.montage_shot(shot, age)
        view = Image.new("RGB", (w, h), TRIP[back])
        d = ImageDraw.Draw(view)
        for color, shape in shapes:
            timing._solid(d, shape, w / 2, h / 2, scale, 0, TRIP[color])
        x, y = (round(side * off * size) for side, size in zip(timing.SHOT_FROM[shot], (w, h)))
        if off:
            ImageDraw.Draw(img).rectangle((x - 6, y - 6, x + w + 5, y + h + 5), fill=TRIP["dark"])
        img.paste(view, (x, y))
    return img


# ------------------------------------------------------------------ breath

LIZARD = {"edge": (112, 160, 176), "hide": (26, 34, 40), "spine": (62, 78, 88), "lit": (120, 220, 255)}
BRUSH, BURNING, BEAM_GLOW = (196, 24, 32), (80, 190, 255), (40, 120, 230)


def breath(old, new, t):
    """Footsteps shake old. A giant lizard comes up, its spines light up, and
    its breath burns old away from new."""
    if t <= 0 or t >= 1:
        return (new if t > 0 else old).copy()
    (w, h), seconds = old.size, t * timing.BREATH_TIME
    scale, (x0, y0) = timing.breath_scale(w, h), timing.breath_place(w, h)
    shake = round(h * timing.breath_shake(seconds) / 2) * 2
    if shake:
        img = Image.new("RGB", old.size)
        img.paste(old, (0, shake))
    else:
        img = old.copy()
    d = ImageDraw.Draw(img)
    for strokes, x, y, size in timing.breath_letters((w, h), seconds):
        for grow, color in ((3, NIGHT), (0, BRUSH)):
            for stroke in strokes:
                timing._solid(d, list(stroke), x, y + shake, size, grow, color)
    if seconds >= timing.SWEEPS[0]:
        low, high = timing.breath_burnt(seconds)
        if high - low >= 359.9:
            img.paste(new)
        else:
            wedge, corners = Image.new("1", (w, h)), timing.breath_wedge(w, h, low, high)
            ImageDraw.Draw(wedge).polygon(corners, fill=1)
            img.paste(new, (0, 0), wedge)
            for corner in (corners[1], corners[-1]):
                d.line((corners[0], corner), fill=BURNING, width=6)
    beam = timing.breath_beam(w, h, seconds)
    if beam:
        (ax, ay), (bx, by), thick = beam
        for part, color in ((1.35, BEAM_GLOW), (1, BURNING), (0.5, (255, 255, 255))):
            timing._solid(d, [(ax, ay, thick * part), (bx, by, thick * 1.5 * part)], 0, 0, 1, 0, color)
    sunk = timing.breath_sunk(seconds)
    if sunk < 125:
        shapes, place = timing.lizard(seconds), (x0, y0 + sunk * scale, scale)
        for _, shape in shapes:
            if isinstance(shape, tuple) and isinstance(shape[0], tuple):
                line = [(place[0] + x * scale, place[1] + y * scale) for x, y in shape]
                d.line(line + line[:2], fill=LIZARD["edge"], width=5, joint="curve")
            else:
                timing._solid(d, shape, *place, 2.5, LIZARD["edge"])
        for color, shape in shapes:
            timing._solid(d, shape, *place, 0, LIZARD[color])
    return img


# ------------------------------------------------------------------ gust

FLOATER = {"stick": (92, 62, 44), "canopy": (222, 62, 52), "rib": (160, 34, 34), "skin": (246, 204, 168), "boot": (120, 54, 40),
           "dress": (250, 206, 74), "hair": (78, 48, 36)}
LEAVES = ((126, 186, 72), (86, 152, 60), (186, 206, 88))
BLADES = ((74, 148, 62), (98, 172, 72), (54, 122, 58))
WIND = (226, 242, 250)


def gust(old, new, t):
    """Someone floats in under an umbrella. A gust turns it inside out, and
    takes them, a lot of leaves and old away."""
    if t <= 0 or t >= 1:
        return (new if t > 0 else old).copy()
    (w, h), seconds = old.size, t * timing.GUST_TIME
    left = timing.gust_old((w, h), seconds)
    img = old.copy() if left is None else Image.composite(old, new, left.convert("L"))
    d = ImageDraw.Draw(img)
    for line in timing.gust_lines(w, h, seconds):
        d.line(line, fill=WIND, width=4, joint="curve")
    for blade, color in timing.gust_grass(w, h, seconds):
        timing._solid(d, blade, 0, 0, 1, 0, BLADES[color])
    for leaf, color in timing.gust_leaves(w, h, seconds):
        d.polygon(leaf, fill=LEAVES[color])
    x, y, tilt = timing._between(timing.FLOATS, seconds)
    if -0.2 < x < 1.25:
        place = (x * w, y * h, timing.gust_scale(w, h))
        for color, shape in timing.floater(seconds):
            timing._solid(d, timing.turned_shape(shape, tilt), *place, 0, FLOATER[color])
    return img


# ------------------------------------------------------------------ overwrite

PHOSPHOR, CIRCUIT = (250, 232, 234), (24, 140, 104)


def overwrite(old, new, t):
    """Solid blocks land wherever old or new has something, and crumble away
    in small pixels to leave new, as on an old terminal."""
    if t <= 0 or t >= 1:
        return (new if t > 0 else old).copy()
    img, blocks = old.copy(), timing.overwrite_blocks(old, new, t, 5)
    d = ImageDraw.Draw(img)
    for box, written, mask in blocks:
        if written:
            img.paste(new.crop(box), box)
    for (left, top, right, bottom), _, mask in blocks:      # a green glow around the blocks
        if mask:
            d.rectangle((left - 3, top - 3, right + 2, bottom + 2), outline=CIRCUIT, width=3)
    for box, _, mask in blocks:
        if mask:
            img.paste(PHOSPHOR, box, mask)
    return img


# ------------------------------------------------------------------ slime

GOO = {"edge": (44, 104, 24), "goo": (118, 206, 60), "shine": (212, 250, 150), "dark": (48, 14, 26), "tongue": (226, 96, 120), "tooth": (252, 248, 224)}


def slime(old, new, t):
    """A greedy ghost flies around, sees us and comes right at us. Its slime
    covers everything, then runs off new."""
    if t <= 0 or t >= 1:
        return (new if t > 0 else old).copy()
    (w, h), seconds = old.size, t * timing.SLIME_TIME
    img = (new if seconds >= timing.SPLATS[1] else old).copy()
    d = ImageDraw.Draw(img)
    if seconds < timing.SPLATS[1]:
        x, y, size, tilt, gape = timing._between(timing.HAUNTS, seconds)
        place = (x * w, y * h, size * timing.slime_scale(w, h))
        shapes = [(color, timing.turned_shape(shape, tilt)) for color, shape in timing.slimy_ghost(seconds, gape)]
        for color, shape in shapes:
            if color == "goo":
                timing._solid(d, shape, *place, 4, GOO["edge"])
        for color, shape in shapes:
            timing._solid(d, shape, *place, 0, GOO[color])
        splat = timing.slime_splat(w, h, seconds)
        for grow, color in ((5, "edge"), (0, "goo")):
            for shape in splat:
                timing._solid(d, shape, w / 2, h / 2, 1, grow, GOO[color])
        return img
    ooze, run = timing.slime_ooze(w, h, seconds)
    for shape in ooze[1:]:
        timing._solid(d, shape, 0, 0, 1, 4, GOO["edge"])
    d.line(ooze[0][:-2], fill=GOO["edge"], width=9)
    for shape in ooze:
        timing._solid(d, shape, 0, 0, 1, 0, GOO["goo"])
    for x, y, r, q in timing.slime_spots(w, h):
        timing._solid(d, (x, y + run, r, q), 0, 0, 1, 0, GOO["shine"])
        timing._solid(d, (x + 3, y + run + 4, r, q), 0, 0, 1, 0, GOO["goo"])
    return img


EFFECTS = {"scroll": scroll, "rain": rain, "lightning": lightning, "blossoms": blossoms, "kunai": kunai, "web": web, "webbing": webbing,
           "sand": sand, "speed": speed, "beam": beam, "pullback": pullback, "inscription": inscription,
           "katana": katana, "trunk": trunk, "montage": montage, "breath": breath, "gust": gust, "overwrite": overwrite, "slime": slime}
