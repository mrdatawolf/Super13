# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What a keyboard's lights do during an easter egg's opening. Each effect goes
with one of the transitions in screens/transitions.py, and keeps time with it.

An effect is a function (x, y, s, t, color) giving one key's light as (red,
green, blue), each 0 to 1 or beyond, which is cut off:
    x, y    where the key is, 0 to 1 from the top left
    s       seconds since the opening started
    t       how far through the transition it is: below 0 before it, over 1 after
    color   the module's own color, or None
"""
import functools
import math
import random

from .openings import SLIDE_TIME
from .screens.transitions import (BREATHED, BREATH_TIME, BURNS, CHARGED, COOLED, CROSSING, CRUMBLES, CUTS, CUT_TIME, FALLS, FLARE,
                                  FLOATS, GUST, GUST_TIME, HAUNTS, KATANA_TIME, KICKS, LANDS, MONTAGE_TIME, OOZES, OPENS,
                                  OVERWRITE_TIME, PULL, SHOTS, SHOT_FROM, SHOT_TIME, SLAMS, SLAM_TIME, SLIME_TIME, SPLATS, SPUN,
                                  STAMPS, STAYS, STOMPS, STORM_TIME, STRIKES, STUCK, SWEEPS, TEAR, THROW, TRUNK_TIME, WRITTEN,
                                  _between, gust_wind, montage_stamp, trunk_lid, web_alone, written)

FADE = 0.4              # seconds to fade in
WHITE = (1.0, 1.0, 1.0)
GOLD = (1.0, 0.62, 0.08)
BLUE = (0.1, 0.4, 1.0)
PINK = (1.0, 0.16, 0.42)
AMBER = (1.0, 0.45, 0.05)


def _mix(*parts):
    """The sum of (light, how much) pairs."""
    return tuple(sum(c[i] * n for c, n in parts) for i in range(3))


def _part(t, start, end):
    return max(0.0, min(1.0, (t - start) / (end - start)))


def _near(a, b, width):
    """1 where a is at b, less with distance."""
    return math.exp(-((a - b) / width) ** 2)


@functools.lru_cache(maxsize=512)
def _chance(*key):
    """Some numbers from 0 to 1 that are always the same for this key."""
    rng = random.Random(repr(key))
    return tuple(rng.random() for _ in range(4))


def _twinkle(x, y, s, rate=1.6):
    """A key's own sparkle, now and then."""
    a, b, _, _ = _chance("twinkle", round(x * 100), round(y * 100))
    return max(0.0, math.sin((s * rate * (0.6 + a) + b) * math.tau)) ** 4


def _streams(at, along, s, name, speed, tail):
    """Drops running down lanes. at picks the lane; along is how far down it
    this is. Returns (how bright, how much of that is the drop's front)."""
    a, b, c, _ = _chance(name, round(at * 100))
    best = front = 0.0
    for i in range(2):
        head = (s * speed * (0.75 + 0.5 * a) + b + i * (0.45 + 0.2 * c)) % 1.0 * (1.2 + tail)
        behind = head - along
        if 0 <= behind < tail:
            best = max(best, (1 - behind / tail) ** 1.5)
            front = max(front, 1.0 if behind < 0.17 else 0.0)
    return best, front


def plain(x, y, s, t, color):
    """For openings with no transition: a slow glow."""
    return _mix((color or GOLD, 0.55 + 0.35 * math.sin(s * 2.2 - x * 3)))


def scroll(x, y, s, t, color):
    """Bands crawl up through the stars."""
    band = max(0.0, math.sin((y * 1.5 + s * 0.55) * math.tau)) ** 2
    return _mix((color or GOLD, band), (WHITE, 0.5 * _twinkle(x, y, s) * (1 - band)))


def rain(x, y, s, t, color):
    """Rain falls, hardest while it washes the first picture away."""
    hard = 0.6 + 0.4 * (_part(t, -0.2, 0.1) - _part(t, 0.8, 1.1))
    drop, front = _streams(x, y, s, "rain", 1.1, 0.75)
    return _mix(((0.0, 0.05, 0.12), 1), ((0.0, 0.45, 0.85), drop * hard), (WHITE, 0.5 * front * hard))


def lightning(x, y, s, t, color):
    """Bolts strike, then a large one crosses in a flash."""
    light = [((0.06, 0.03, 0.2), 1.0)]
    age = t * STORM_TIME
    for at, where in STRIKES:
        if age >= at:
            glow = math.exp(-(age - at) * 6)
            light += [(WHITE, 1.6 * glow * _near(x, where + 0.06 * math.sin(y * 9), 0.06)),
                      ((0.45, 0.4, 1.0), 0.5 * glow)]
    if CROSSING[0] <= age < CROSSING[1]:
        light.append((WHITE, float(x > 1 - _part(age, *CROSSING))))
    elif age >= CROSSING[1]:
        light += [(WHITE, 1.3 * math.exp(-(age - CROSSING[1]) * 2.5)),
                  (color or (0.5, 0.45, 1.0), 0.45 + 0.35 * _twinkle(x, y, s))]
    return _mix(*light)


def blossoms(x, y, s, t, color):
    """Petals drift down, swaying."""
    petals = 0.0
    for i in range(16):
        a, b, c, d = _chance("petal", i)
        fall = (s * (0.2 + 0.14 * a) + b) % 1.0 * 1.4 - 0.2
        across = (c + 0.12 * fall + 0.05 * math.sin(s * 1.7 + d * 9)) % 1.0
        petals = max(petals, _near(x, across, 0.035) * _near(y, fall, 0.13))
    return _mix((PINK, 0.13 + petals), (WHITE, 0.35 * petals ** 3))


def kunai(x, y, s, t, color):
    """A blade on a chain flies to the right; then Sub-Zero, a bar of blue, is
    dragged back to the left, leaving ice behind."""
    embers = _mix(((1.0, 0.3, 0.02), 0.16 + 0.2 * _twinkle(x, y, s, 0.9)))
    chain = 0.5 if 0.3 < y < 0.7 else 0.0
    if t < THROW[0]:
        return embers
    if t < PULL[0]:
        head = 1.1 * (t - THROW[0]) / (THROW[1] - THROW[0])
        shake = 1 if t < THROW[1] else 0.75 + 0.25 * math.sin(s * 40 + x * 20)
        return _mix((embers, 1), (GOLD, chain * shake if x < head else 0), (WHITE, 1.5 * _near(x, head, 0.05)))
    age = _part(t, *PULL)
    at = 1.04 - 1.4 * (0.5 * age + 0.5 * age * age)     # as in transitions.kunai
    bar = min(1.0, 1.6 * _near(x, at, 0.075))
    if x < at:
        return _mix((embers, 1 - bar), (GOLD, chain * (1 - bar)), (BLUE, 1.2 * bar), (WHITE, 0.2 * bar))
    ice = max(0.18, 0.45 - (x - at) * 0.5) if t < 1 else 0.18
    return _mix((BLUE, max(ice, 1.2 * bar)), (WHITE, 0.2 * bar + 0.3 * _twinkle(x, y, s)))


def web(x, y, s, t, color):
    """A web spins out from the middle over red, then tears open on blue."""
    dx, dy = x - 0.5, (y - 0.5) * 0.4
    far = math.hypot(dx, dy) * 2
    spun, torn = 1.2 * _part(t, 0.25, 0.6), 1.2 * _part(t, *TEAR)
    if far < torn:
        return _mix(((0.05, 0.15, 1.0), 0.65 + 0.2 * math.sin(s * 2 + x * 4)), (WHITE, _near(far, torn, 0.1) if t < 1 else 0))
    threads = max(max(0.0, math.cos(far * 22)) ** 2, max(0.0, math.cos(math.atan2(dy, dx) * 8)) ** 6)
    covered = threads if far < spun else 0.0
    glow = 0.5 + 0.2 * math.sin(s * 2 + x * 4)
    return _mix(((1.0, 0.02, 0.02), glow * (1 - 0.7 * covered)), (WHITE, 0.8 * covered))


def webbing(x, y, s, t, color):
    """A pale web spins out from the middle, then tears open on a dim glow."""
    dx, dy = x - 0.5, (y - 0.5) * 0.4
    far, at = math.hypot(dx, dy) * 2, web_alone(t)
    spun, torn = 1.2 * _part(at, STUCK, SPUN), 1.2 * _part(at, *TEAR)
    glow = 0.16 + 0.08 * math.sin(s * 2 + x * 4) + 0.2 * _twinkle(x, y, s, 0.8)
    threads = max(max(0.0, math.cos(far * 22)) ** 2, max(0.0, math.cos(math.atan2(dy, dx) * 8)) ** 6)
    silk = 0.9 * threads if torn <= far < spun else 0.0
    return _mix((color or WHITE, glow), (WHITE, silk), (WHITE, _near(far, torn, 0.1) if 0 < torn < 1.2 else 0))


def sand(x, y, s, t, color):
    """Dunes rise, then the wind strips them away to the right."""
    dunes = 0.3 + 0.75 * _part(t, 0, 0.45) - 0.55 * _part(t, 0.55, 1)
    top = 1 - dunes - 0.1 * math.sin(x * 7 - s * 0.9)
    wind = _near(y, _chance("wind", int(s * 5 - x * 4))[0], 0.15) * (0.25 + 0.5 * (0 < t < 1))
    solid = _part(y, top - 0.1, top + 0.1)
    return _mix((AMBER, solid * (0.5 + 0.3 * math.sin(x * 11 - s * 2 + y * 5))), ((1.0, 0.7, 0.3), wind))


def speed(x, y, s, t, color):
    """Streaks race from left to right."""
    racing = _part(t, -0.1, 0.1) - _part(t, 0.85, 1.1)
    streak, front = _streams(y, x, s, "speed", 1.5, 0.45)
    return _mix((color or GOLD, 0.08 + streak * (0.45 + 0.75 * racing)), (WHITE, front * (0.2 + 0.6 * racing)))


def beam(x, y, s, t, color):
    """Gold and blue sparkles rise as one picture goes, then fall as the next
    arrives."""
    if t < 0:
        return _mix((GOLD, 0.22 + 0.25 * _twinkle(x, y, s)))
    if t >= 1:
        return _mix((color or BLUE, 0.25 + 0.3 * _twinkle(x, y, s)))
    up = t < 0.5
    spark, front = _streams(x, 1 - y if up else y, s, "beam", 0.9, 0.6)
    light = GOLD if _chance("beam color", round(x * 100), up)[0] < 0.55 else BLUE
    strength = 0.35 + 1.0 * math.sin(math.pi * (2 * t % 1))
    return _mix((light, strength * spark + 0.08), (WHITE, 0.8 * strength * front * _twinkle(x, y, s, 4)))


def pullback(x, y, s, t, color):
    """Pink, yellow and blue frames rush in towards the middle."""
    far = max(abs(x - 0.5), abs(y - 0.5) * 0.9) * 2
    at = far * 2.2 + 0.5 * s + 7 * _part(t, 0, 1)
    frame = ((1.0, 0.08, 0.45), (1.0, 0.7, 0.0), (0.05, 0.35, 1.0))[int(at) % 3]
    return _mix((frame, 0.15 + 0.85 * math.sin(at % 1 * math.pi)))


def inscription(x, y, s, t, color):
    """Letters of fire are written from left to right, flare, then cool."""
    flicker = 0.5 + 0.5 * _twinkle(x, y, s, 2.5)
    if t < 0:       # a gleam goes around the ring
        gleam = _near((math.atan2(y - 0.5, x - 0.5) / math.tau - s * 0.35) % 1, 0.5, 0.16)
        return _mix((GOLD, 0.15 + 0.85 * gleam), (WHITE, 0.25 * gleam))
    pen = written(t)
    letter = 0.25 + 0.75 * (_chance("letter", round(x * 100), round(y * 100))[0] < 0.55)
    fire = _mix((AMBER, letter * (0.35 + 0.5 * flicker)))
    if t < WRITTEN[1]:
        light = _mix((fire, float(x < pen)), (GOLD, 0.9 * _near(x, pen, 0.07)), (WHITE, 0.9 * _near(x, pen, 0.03)))
        return light
    flare = _part(t, WRITTEN[1], WRITTEN[1] + 0.05) - _part(t, FLARE[1], COOLED[1])
    return _mix((fire, 1 - _part(t, *COOLED)), (GOLD, 0.9 * flare), (WHITE, 0.25 * flare),
                (color or GOLD, _part(t, *COOLED) * (0.3 + 0.25 * _twinkle(x, y, s))))


def katana(x, y, s, t, color):
    """Two white cuts cross over red, then what's left of it falls away."""
    red, now = color or (1.0, 0.02, 0.03), t * KATANA_TIME
    glow = _mix((red, 0.4 + 0.2 * math.sin(s * 2.4 + x * 3)))
    if now >= KICKS[1]:             # the last of it is kicked off to the right
        gone = _part(now, KICKS[1], KICKS[1] + 0.45)
        return _mix((red, (0.45 + 0.35 * _twinkle(x, y, s)) * min(1.0, 0.3 + gone)), (WHITE, _near(x, 0.6 + 0.5 * gone, 0.07) if gone < 1 else 0))
    if now >= FALLS:
        return _mix((glow, 1 if y > (now - FALLS) * 2.5 or x > 0.5 + abs(y - 0.5) else 0.12))
    light = [(glow, 1)]
    for when, across in zip(CUTS, (1 - x, x)):
        if now > when and across < (now - when) / CUT_TIME:
            light.append((WHITE, 1.5 * _near(across, y, 0.1) * max(0.25, math.exp(-(now - when) * 4))))
    return _mix(*light)


def trunk(x, y, s, t, color):
    """A lid comes down and it's dark. Light gets in from the bottom as it
    opens, until it's slammed again."""
    now, gold = t * TRUNK_TIME, color or GOLD
    glow = _mix((gold, 0.35 + 0.2 * math.sin(s * 2 + x * 3)), ((1.0, 0.03, 0.03), 0.5 * _twinkle(x, y, s)))
    if now <= 0:
        return glow
    shut = _part(y, trunk_lid(now) - 0.1, trunk_lid(now) + 0.02)
    if now < OPENS[0]:
        return _mix((glow, shut if now < SLAM_TIME else 0))
    if now < SLAMS[1] + SLAM_TIME:
        return _mix(((1.0, 0.55, 0.14), shut * (0.85 + 0.1 * math.sin(s * 1.3 + x * 5))))
    return _mix((glow, _part(now, SLAMS[1] + SLAM_TIME, TRUNK_TIME)), (WHITE, 0.5 * math.exp(-(now - SLAMS[1] - SLAM_TIME) * 7)))


TRIP = ((1.0, 0.62, 0.04), (0.05, 0.4, 1.0), (1.0, 0.22, 0.02), (0.5, 0.75, 0.4))      # a light for each shot


def montage(x, y, s, t, color):
    """A color slams in for each shot, from the side it comes from. The stamp
    makes it dark, and lifts off a glow."""
    now, gold = t * MONTAGE_TIME, color or GOLD
    glow = _mix((gold, 0.4 + 0.2 * math.sin(s * 2 + x * 3)))
    if now >= STAMPS[1]:
        return _mix((glow, _part(y, montage_stamp(now) - 0.1, montage_stamp(now) + 0.02)))
    light = glow
    for at, (across, down), shade in zip(SHOTS, SHOT_FROM, TRIP):
        if now > at:
            far = x if across < 0 else 1 - x if across else y if down < 0 else 1 - y
            there = _part((now - at) / SHOT_TIME * 1.3 - far, 0, 0.3)
            light = _mix((light, 1 - there), (shade, there * (0.7 + 0.15 * math.sin(s * 3 + x * 5))))
    return _mix((light, 1 - _part(now, STAMPS[0], STAMPS[1])))


def breath(x, y, s, t, color):
    """Red thumps, then blue creeps across and is breathed out, up over all the
    keys."""
    now, blue = t * BREATH_TIME, (0.08, 0.55, 1.0)
    embers = _mix((color or (1.0, 0.2, 0.03), 0.4 + 0.2 * math.sin(s * 2 + x * 4)))
    if now <= 0:
        return embers
    thump = sum(math.exp(-(now - at) * 4) for at in STOMPS if now >= at)
    if now < BREATHED[0]:
        crept = _part(now, *CHARGED) * 1.15
        lit = _part(crept - x, 0, 0.15) * (0.75 + 0.2 * math.sin(s * 8 + x * 9)) if now > CHARGED[0] else 0
        return _mix(((1.0, 0.03, 0.02), (0.12 + 0.8 * min(1, thump)) * (1 - lit)), (blue, lit))
    at = 1.1 - 1.3 * _part(now, *SWEEPS)
    left = 1 - _part(now, *BURNS)
    return _mix((blue, 0.7 * left * (0.8 + 0.2 * math.sin(s * 9 + x * 6))), (WHITE, _near(y, at, 0.25) * left),
                (embers, _part(now, *BURNS)))


def gust(x, y, s, t, color):
    """Grass in a breeze, with the red of an umbrella over it. Then the wind
    pushes a line of that red across the keys, and leaves blue sky."""
    now, red = t * GUST_TIME, (1.0, 0.03, 0.02)
    sky = ((0.1, 0.5, 1.0), 0.45 + 0.15 * math.sin(s * 1.5 - x * 4))
    if now <= 0:
        return _mix(sky)
    wind, front = gust_wind(now), -0.15 + 1.3 * _part(now, *GUST)
    line = min(1, 1.6 * _near(x, front, 0.085)) * (1 - _part(now, GUST[1] - 0.1, GUST[1] + 0.2)) if now > GUST[0] else 0
    if x < front:
        return _mix((sky[0], sky[1] * (1 - line)), (red, line))
    across = _between(FLOATS, now)[0]
    spot = 0.9 * _near(x, across, 0.16) * (1 - 0.7 * y) * (1 - _part(now, GUST[0], GUST[0] + 0.3))
    grass = (0.3 + 0.5 * (0.5 + 0.5 * math.sin(x * 7 - s * (2 + 5 * wind) + y)) * (0.5 + 0.5 * y)) * (1 - max(line, spot))
    return _mix(((0.12, 0.9, 0.15), grass), (red, max(line, spot)), (WHITE, 0.3 * wind * _twinkle(x, y, s) * (1 - line)))


def overwrite(x, y, s, t, color):
    """Keys go white one by one, mostly from the left, and fade to green."""
    now, green = t * OVERWRITE_TIME, color or (0.0, 0.9, 0.35)
    dim = 0.1 + 0.25 * _twinkle(x, y, s)
    if now <= 0:
        return _mix((green, dim))
    chance = _chance("overwrite", round(x * 100), round(y * 100))[0]
    age = now - (OVERWRITE_TIME - LANDS - STAYS - CRUMBLES - 0.1) * (0.62 * x + 0.38 * chance)
    if age < 0:
        return _mix((green, dim))
    white = _part(age, 0, LANDS) * (1 - _part(age, LANDS + STAYS, LANDS + STAYS + CRUMBLES))
    return _mix((WHITE, white), (green, (1 - white) * (0.45 + 0.15 * math.sin(s * 2 + y * 5))))


def slime(x, y, s, t, color):
    """A green glow flies around over dim violet, and bursts. Then the green
    runs down off the keys."""
    now, green = t * SLIME_TIME, (0.3, 1.0, 0.04)
    after = (color or (1.0, 0.05, 0.03), 0.5 + 0.2 * math.sin(s * 2 + x * 4))
    if now <= 0:
        return _mix(after)
    if now < SPLATS[1]:
        across, down, size = _between(HAUNTS, now)[:3]
        far = math.hypot(x - across, (y - down) * 0.5)
        ghost = max(math.exp(-(far / (0.08 + 0.16 * min(size, 1))) ** 2), _part(1.2 * _part(now, *SPLATS) - far, 0, 0.15))
        return _mix(((0.35, 0.05, 0.8), (0.14 + 0.2 * _twinkle(x, y, s)) * (1 - ghost)), (green, ghost))
    lag = _chance("slime", round(x * 100))[0]
    top = -0.15 + 1.7 * _part(now, *OOZES) ** 1.5 - 0.35 * lag
    left = _part(y - top, 0, 0.15)
    return _mix((after[0], after[1] * (1 - left)), (green, left * (0.8 + 0.2 * math.sin(s * 3 - y * 6 + lag * 6))))


EFFECTS = {f.__name__: f for f in (scroll, rain, lightning, blossoms, kunai, web, webbing, sand, speed, beam, pullback,
                                  inscription, katana, trunk, montage, breath, gust, overwrite, slime)}


def trophy(x, y, s, t, color):
    """For announcements: one bright sweep, which leaves a glow with sparkles."""
    color = color or GOLD
    front = -0.2 + 1.4 * t
    passed = _part(front - x, 0, 0.15)
    return _mix((color, passed * (0.35 + 0.65 * _twinkle(x, y, s, 0.7))), (color, _near(x, front, 0.12)),
                (WHITE, 0.6 * _near(x, front, 0.05)))


NOTICES = {"trophy": trophy}


def frame(rows, columns, transition, s, start, length, end, color=None):
    """Every key's light as bytes, one row after another. The transition runs
    from start for length seconds, and the opening ends at end, all in seconds
    since it began."""
    effect = (EFFECTS.get(transition) or NOTICES.get(transition, plain)) if length else plain
    t = (s - start) / length if length else 0.0
    strength = min(_part(s, 0, FADE), 1 - _part(s, end - SLIDE_TIME, end))
    return bytes(max(0, min(255, round(255 * strength * v)))
                 for r in range(rows) for c in range(columns)
                 for v in effect((c + 0.5) / columns, (r + 0.5) / rows, s, t, color))
