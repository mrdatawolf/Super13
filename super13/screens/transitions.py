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
WEBBING_TIME = 3.2      # seconds for the web alone, which is all of that from STUCK on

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

SPEED_TIME = 3.6        # seconds for a car to arrive, race along and leave
COMES, GOES = (0.04, 0.3), (0.62, 0.86)     # when it arrives, and shoots off
RAGGED = 0.4            # how far apart the rows of a torn edge are, in widths

BEAM_TIME = 4.4         # seconds to beam one picture up and the next one down
BEAMS_UP, BEAMS_DOWN = (0.03, 0.5), (0.47, 0.95)
BEAM_EDGE = 0.45        # how much of a picture is partly there at once
BEAM_RISE = 0.4         # how far above its place a sparkle goes, in heights of the display

PULLBACK_TIME = 4.2     # seconds to be drawn away from one picture, and see the next
PULLED, FAR = (0.03, 0.74), 15          # when we move, and how far
DIMMED, FADED_IN = (0.52, 0.72), (0.7, 0.96)
HALL_GAP = 0.85         # between the frames we pass

# The car in web/car.svg, simplified for one color: (lit or not, corners),
# in that file's units, back to front.
CAR_LEFT, CAR_TOP, CAR_WIDE, CAR_HIGH = 190, 30, 1080, 410
INSCRIPTION_TIME = 4.8  # seconds to write a line of fire over one picture, and see the next
WRITTEN = (0.03, 0.6)   # when the writing starts and ends, as parts of that
FLARE = (0.6, 0.74)     # when the letters burn brightest
COOLED = (0.74, 0.95)   # when they fade, and the new picture arrives
LETTERS = 12
# The strokes of each letter, as (width, curves); a curve is four points. One
# unit is the height of a small letter, y goes down and 0 is the line they're on.
_BOW = ((0.22, -0.72), (0.5, -1.2), (0.95, -1.0), (0.86, -0.45)), ((0.86, -0.45), (0.78, 0.05), (0.42, 0.08), (0.46, -0.24))
_NEXT = tuple(tuple((x + 0.62, y) for x, y in c) for c in _BOW)
_DOWN = (((0.02, -0.8), (0.2, -1.1), (0.34, -1.0), (0.24, -0.6)), ((0.24, -0.6), (0.1, 0.2), (-0.2, 0.9), (-0.85, 1.45)))
_UP = (((0.75, -2.1), (0.4, -1.7), (0.3, -1.1), (0.25, -0.05)),)
_BAR = (((0.2, 0.03), (0.6, 0.1), (1.0, -0.04), (1.55, 0.0)),)
_ACUTE = (((0.7, -1.4), (0.76, -1.55), (0.84, -1.7), (0.95, -1.85)),)
_DOTS = tuple(((x, y), (x + 0.03, y), (x + 0.06, y), (x + 0.09, y)) for x, y in ((0.4, -1.45), (0.8, -1.45), (0.6, -1.75)))
_CURL = (((0.45, -1.35), (0.4, -1.8), (0.95, -1.85), (0.9, -1.5)), ((0.9, -1.5), (0.85, -1.3), (0.62, -1.4), (0.7, -1.55)))
_OPEN = (((0.95, -0.95), (0.3, -1.2), (0.05, -0.55), (0.25, -0.2)), ((0.25, -0.2), (0.5, 0.15), (1.05, 0.05), (0.95, -0.42)))
SCRIPT = (
    ((1, _DOWN), (2, _BOW), (1, _DOTS)),
    ((1, _UP), (2, _BOW)),
    ((1, _DOWN), (2, _BOW), (2, _NEXT), (1, _ACUTE)),
    ((2, _OPEN), (1, _CURL)),
    ((1, _UP), (2, _BOW), (2, _NEXT), (1, _BAR)),
    ((1, _DOWN), (2, _BOW), (1, _ACUTE)),
)
# How far each takes the line along.
ADVANCES = (1.3, 1.35, 1.9, 1.3, 1.95, 1.3)

KATANA_TIME = 7.0       # seconds for a swordsman to cut up one picture and clear it off the next
# All of these are in seconds from the start. web/katana.js has the same ones.
CUTS, CUT_TIME = (3.05, 3.55), 0.14     # when each cut is made
FALLS = 4.15                            # when all but one of the pieces fall
KICKS = (5.75, 5.9, 6.05, 6.25)         # the leg goes out, hits, goes back, and is down
WAVES = (2.0, 2.6)
SWORDSMAN_UP = ((0, -62), (0.1, -62), (0.45, 25), (1.85, 25), (2.05, 57), (2.6, 57), (2.9, 88), (6.45, 88),
                (6.55, 94), (6.9, -62))     # when, and how far up he is
LOOKS = ((0, 0, 1), (0.6, 0, 1), (0.75, -1, 1), (1.1, -1, 1), (1.3, 1, 1), (1.6, 1, 1), (1.75, 0, 1), (1.85, 0, 1.5),
         (2.6, 0, 1.2), (2.9, 0, 0.6), (4.5, 0, 0.6), (4.65, 1, 1.2), (5.15, 1, 1.2), (5.3, 0, 1.3), (5.6, 0, 0.5),
         (5.7, 1, 0.6), (6.2, 0, 1), (7, 0, 1))      # when, which way, and how wide his eyes are
# When, x, y, which way the sword points, and how much of it is drawn.
LEFT_HAND = ((0, -50, 112, -115, 0), (2.6, -50, 112, -115, 0), (2.75, -40, 4, -115, 0), (2.95, -72, 2, -115, 1),
             (3.5, -72, 2, -115, 1), (3.66, 34, 66, 35, 1), (3.95, -74, 66, 125, 1), (5.15, -74, 66, 125, 1),
             (5.3, -80, 40, 200, 1), (5.6, -80, 40, 200, 1), (5.75, -76, 60, 150, 1), (6.25, -76, 60, 150, 1),
             (6.4, -50, 100, 150, 0), (7, -50, 112, 150, 0))
RIGHT_HAND = ((0, 50, 112, -65, 0), (1.85, 50, 112, -65, 0), (2.05, 62, 2, -65, 0), (2.55, 62, 2, -65, 0),
              (2.75, 40, 4, -65, 0), (2.95, 72, 2, -65, 1), (3.02, 72, 2, -65, 1), (3.18, -34, 66, 145, 1),
              (3.45, 74, 66, 55, 1), (5.15, 74, 66, 55, 1), (5.3, 80, 40, -20, 1), (5.6, 80, 40, -20, 1),
              (5.75, 70, 66, 60, 1), (6.25, 70, 66, 60, 1), (6.38, 36, -12, 60, 0), (6.5, 36, -12, 60, 0),
              (6.65, 60, -30, 60, 0), (7, 50, 60, 60, 0))

TRUNK_TIME = 6.0        # seconds to be shut in the trunk of a car, looked at, and shut in again
# All of these are in seconds from the start. web/trunk.js has the same ones.
SLAMS, SLAM_TIME = (0.0, 5.0), 0.3      # when the lid starts to come down
OPENS = (1.3, 1.5, 1.8, 2.3)            # a crack of light, then it waits, and is open
# When, which way the left one looks (1 is right), the right one, and how far into a shrug they are.
GLANCES = ((0, 0, 0, 0), (2.75, 0, 0, 0), (2.95, 1, 0, 0), (3.15, 1, -1, 0), (3.6, 1, -1, 0), (3.85, 0, 0, 0),
           (4.05, 0, 0, 0), (4.3, 0, 0, 1), (4.6, 0, 0, 1), (4.8, 0, 0, 0), (6, 0, 0, 0))

MONTAGE_TIME = 4.4      # seconds for a trip, in four quick shots
# All of these are in seconds from the start. web/montage.js has the same ones.
SHOTS, SHOT_TIME = (0.0, 0.85, 1.7, 2.55), 0.16     # when each slams in, and how long that takes
SHOT_FROM = ((1, 0), (0, 1), (0, -1), (-1, 0))      # the side each comes from
STAMPS = (3.35, 3.53, 3.85, 4.1)        # the stamp drops, has landed, lifts, and is gone

BREATH_TIME = 6.4       # seconds for a giant lizard to arrive, and breathe out
# All of these are in seconds from the start. web/breath.js has the same ones.
STOMPS, STAMP_TIME = (0.1, 0.8, 1.5), 0.14      # the footsteps, each with a letter
RISEN = (2.0, 2.6)                      # when it comes up
CHARGED, GAPES = (2.7, 3.6), (3.45, 3.75)       # its spines light up from the tail on, and its mouth opens
SWEEPS, BREATHED = (3.95, 5.3), (3.8, 5.45)     # when the beam moves, and when there is one
BURNS, SINKS = (5.3, 5.95), (5.5, 6.1)  # what's left burns, and it goes back down
AIMS = (32, -55)                        # where the beam starts and ends, in degrees below level
# A name in brush strokes: the (x, y, half the thickness) along each, for letters about 90 wide.
BRUSHED = ((((10, 24, 8), (78, 17, 9)), ((78, 17, 9), (70, 80, 6)), ((12, 86, 9), (78, 79, 6)), ((84, -6, 3), (92, 8, 6)), ((98, -11, 3), (106, 2, 6))),
           (((18, 8, 8), (42, 21, 4)), ((9, 37, 8), (33, 50, 4)), ((14, 89, 9), (54, 74, 8), (90, 28, 2)), ((66, 1, 3), (75, 14, 6)), ((81, -5, 3), (90, 8, 6))),
           (((22, 9, 8), (76, 5, 6)), ((8, 38, 8), (86, 33, 9)), ((86, 33, 9), (68, 68, 8), (26, 96, 2))))

GUST_TIME = 5.4         # seconds for the wind to take it
# All of these are in seconds from the start. web/gust.js has the same ones.
GRASS = (0.0, 0.7, 4.6, 5.2)            # it grows, is up, sinks, and is gone
GUST = (3.0, 4.4)                       # when the wind takes old, from left to right
FLIPS = (2.5, 2.7)                      # when the umbrella turns inside out
# When, and where the hand on the umbrella is, as parts of the width and height, and its tilt in degrees.
FLOATS = ((0.3, -0.2, 0.3, 14), (1.4, 0.3, 0.56, -8), (2.4, 0.47, 0.44, 6), (2.5, 0.47, 0.44, 6), (2.75, 0.46, 0.5, -16),
          (3.0, 0.48, 0.48, 10), (3.7, 1.3, 0.0, 60), (5.4, 1.3, 0.0, 60))

OVERWRITE_TIME = 4.2    # seconds for a terminal to write over it all
# Seconds for a block to land, how long it stays, and to crumble. web/overwrite.js has the same ones.
LANDS, STAYS, CRUMBLES = 0.16, 0.16, 0.7

SLIME_TIME = 5.4        # seconds to be slimed, and for it to run off
# All of these are in seconds from the start. web/slime.js has the same ones.
SPLATS, OOZES = (2.56, 2.84), (3.15, 5.2)       # it hits and covers everything; it runs down
# When, where the ghost is, as parts of the width and height, its size, its tilt and how far its mouth is open.
HAUNTS = ((0, 1.2, 0.2, 0.24, -12, 0.1), (0.7, 0.66, 0.3, 0.3, -16, 0.1), (1.2, 0.2, 0.42, 0.44, -6, 0.15), (1.45, 0.17, 0.56, 0.52, 8, 0.15),
          (1.9, 0.5, 0.5, 0.8, 0, 0.2), (2.05, 0.5, 0.5, 0.8, 0, 0.2), (2.3, 0.5, 0.46, 0.72, 0, 0.9), (2.62, 0.5, 0.5, 4.2, 0, 1.2), (5.4, 0.5, 0.5, 4.2, 0, 1.2))

CAR = ((1, ((232, 200), (240, 140), (345, 122), (430, 62), (530, 36), (640, 30), (760, 46), (860, 88), (940, 138),
            (1080, 160), (1160, 194), (1200, 256), (1212, 304), (1250, 364), (1235, 380), (1040, 404), (812, 412),
            (655, 388), (345, 350), (234, 322))),
       (1, ((205, 56), (224, 46), (252, 66), (420, 66), (410, 90), (252, 90), (246, 102), (208, 98))),     # spoiler
       (0, ((372, 124), (440, 82), (500, 66), (552, 64), (582, 96), (604, 142), (430, 130))),       # windows
       (0, ((622, 72), (740, 66), (826, 92), (898, 134), (678, 146), (656, 112))),
       (0, ((250, 186), (520, 200), (640, 262), (500, 240), (250, 218))),                           # stripe
       (0, ((720, 170), (940, 164), (1090, 186), (1070, 214), (900, 212))),                         # hood
       (0, ((850, 250), (1030, 244), (1034, 274), (870, 280))),                                     # lights
       (0, ((1140, 206), (1176, 222), (1188, 250), (1160, 246))),
       (0, ((918, 306), (986, 302), (988, 356), (946, 354))),                                       # grille
       (0, ((1030, 312), (1198, 298), (1160, 360), (1040, 372))))
# Its wheels: (x, y, half the width, half the height).
WHEELS = ((298, 292, 56, 82), (732, 338, 76, 100))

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
    _draw_web(img, new, t)


def web_alone(t):
    """Where web() is when webbing() is at t."""
    return STUCK + (1 - STUCK) * t


def webbing(img, old, new, t):
    """A web spins out over old, then tears open on new."""
    img.paste(old)
    _draw_web(img, new, web_alone(t))


def _draw_web(img, new, t):
    w, h = img.size
    d = ImageDraw.Draw(img)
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


def _part(t, times):
    """How far t is from the first of two times to the second, from 0 to 1."""
    return max(0.0, min(1.0, (t - times[0]) / (times[1] - times[0])))


def car_at(t):
    """Where the car's middle is, from the display's, as a part of its width."""
    if t < COMES[1]:
        return -1.15 * (1 - _part(t, COMES)) ** 2.2
    # It drops back a little before it goes.
    return -0.05 * _smooth(_part(t, (COMES[1], GOES[0]))) + 1.25 * _part(t, GOES) ** 2.2


@functools.lru_cache(maxsize=8)
def _rows_torn(rows, seed):
    """How far behind each row of a torn edge is, from 0 to 1."""
    rng = random.Random(seed)
    return [rng.random() for _ in range(rows)]


def torn_edges(t, rows):
    """How far each row is uncovered, as parts of the width: (by nothing, as
    the car arrives; by the new picture, as it leaves)."""
    cleared, shown = _part(t, (COMES[0], COMES[1] + 0.06)), _part(t, GOES)
    return ([-0.02 + (1.04 + RAGGED) * cleared - RAGGED * r for r in _rows_torn(rows, 68)],
            [-0.02 + (1.06 + RAGGED) * shown ** 1.6 - RAGGED * r for r in _rows_torn(rows, 95)])


def speed_lines(t, count):
    """The air rushing past: (left, right, y, how near), as parts of the display."""
    strength = _smooth(t / 0.2) * (1 - _smooth((t - 0.82) / 0.16))
    rng = random.Random(2001)
    out = []
    for _ in range(count):
        x, y, near, shown = (rng.random() for _ in range(4))
        if shown < strength:
            long = 0.1 + 0.3 * near
            left = (x - t * SPEED_TIME * (1.1 + 1.6 * near)) % (1 + long) - long
            out.append((left, left + long, y, near))
    return out


@functools.lru_cache(maxsize=4)
def _car(height):
    """(shape, outline) of the car, as masks."""
    big, scale = 6, height / CAR_HIGH
    size = round(CAR_WIDE * scale) + 4, height + 4
    img, whole = (Image.new("L", (size[0] * big, size[1] * big)) for _ in range(2))
    d, o = ImageDraw.Draw(img), ImageDraw.Draw(whole)

    def place(x, y):
        return ((x - CAR_LEFT) * scale + 2) * big, ((y - CAR_TOP) * scale + 2) * big
    for lit, corners in CAR:
        points = [place(*p) for p in corners]
        d.polygon(points, fill=255 * lit)
        if lit:
            o.polygon(points, fill=255)
            o.line([*points, points[0]], fill=255, width=2 * big)
    for x, y, rx, ry in WHEELS:
        for part, color, draw in ((1.1, 0, d), (1.1, 255, o), (0.72, 255, d), (0.34, 0, d)):
            draw.ellipse([*place(x - rx * part, y - ry * part), *place(x + rx * part, y + ry * part)], fill=color)
    return tuple(i.resize(size, Image.BOX).point(lambda v: 255 if v > 120 else 0).convert("1") for i in (img, whole))


def speed(img, old, new, t):
    """A car tears old away as it arrives, races along, then leaves new behind it."""
    w, h = img.size
    if t >= 1:
        img.paste(new)
        return
    img.paste(old)
    d = ImageDraw.Draw(img)
    cleared, shown = torn_edges(t, h)
    for y, (gone, there) in enumerate(zip(cleared, shown)):
        if gone > 0:
            d.line([(0, y), (gone * w, y)], fill=0)
            if y % 3 == 0 and gone < 1.2:
                d.line([((gone - 0.12) * w, y), (gone * w, y)], fill=1)
        if there > 0:
            img.paste(new.crop((0, y, min(w, round(there * w)), y + 1)), (0, y))
            if y % 3 == 1 and there < 1.2:
                d.line([(there * w, y), ((there + 0.2) * w, y)], fill=1)
    for left, right, y, near in speed_lines(t, 26):
        y = round(y * h)
        d.rectangle([left * w - 1, y - 1, right * w + 1, y + 1], fill=0)
        d.line([(left * w, y), (right * w, y)], fill=1)
    if t > 0:
        shape, outline = _car(h - 5)
        at = round((0.5 + car_at(t)) * w - shape.width / 2), (h - shape.height) // 2 + int(t * 40) % 2
        img.paste(0, at, outline)
        img.paste(1, at, shape)


def beamed(y, t):
    """How much of each picture is there, y of the way down it: (old, new)."""
    up, down = _part(t, BEAMS_UP), _part(t, BEAMS_DOWN)
    # The first goes from the bottom up, and the second comes from the top down.
    return (max(0.0, min(1.0, 1 - (up * (1 + BEAM_EDGE) - (1 - y)) / BEAM_EDGE)),
            max(0.0, min(1.0, (down * (1 + BEAM_EDGE) - y) / BEAM_EDGE)))


def beam_sparks(t, count, old, new):
    """Sparkles in the beam: (x, y, how bright), as parts of the display. old
    and new are where the pictures are: (left, top, right, bottom)."""
    out, rng = [], random.Random(1966)
    for _ in range(count):
        x, y, speed, phase, twinkle = (rng.random() for _ in range(5))
        for (left, top, right, bottom), times, way in ((old, BEAMS_UP, -1), (new, BEAMS_DOWN, 1)):
            part = _part(t, times)
            if not 0 < part < 1:
                continue
            row = (y + way * part * (0.3 + 0.5 * speed)) % 1
            there = beamed(row, t)[way > 0]
            at = top + (bottom - top) * row - BEAM_RISE * (0.3 + speed) * (1 - there) ** 1.5
            # Brightest where the picture is half there.
            bright = math.sqrt(4 * there * (1 - there)) * abs(math.sin(t * BEAM_TIME * (5 + 7 * twinkle) + phase * 6.3))
            if bright > 0.15:
                out.append((left + (right - left) * x, at, bright))
    return out


def lit_part(img):
    """Where a picture has anything on it, as parts of the display."""
    left, top, right, bottom = img.getbbox() or (0, 0, *img.size)
    return left / img.width, top / img.height, right / img.width, bottom / img.height


def beam_rows(rows, t, old, new):
    """beamed() for each row of the display, with the pictures where they are."""
    def down(row, box):
        return max(0.0, min(1.0, ((row + 0.5) / rows - box[1]) / (box[3] - box[1])))
    return [(beamed(down(y, old), t)[0], beamed(down(y, new), t)[1]) for y in range(rows)]


@functools.lru_cache(maxsize=2)
def _grain(width, height):
    rng = random.Random(1701)
    return [rng.random() for _ in range(width * height)]


def beam(img, old, new, t):
    """old breaks up into rising sparkles, then new forms out of falling ones."""
    w, h = img.size
    if t <= 0 or t >= 1:
        img.paste(new if t else old)
        return
    grain = _grain(w, h)
    places = lit_part(old), lit_part(new)
    rows = beam_rows(h, t, *places)
    for which, picture in enumerate((old, new)):
        mask = Image.new("1", (w, h))
        mask.putdata([255 * (grain[y * w + x] < rows[y][which]) for y in range(h) for x in range(w)])
        img.paste(1, (0, 0), ImageChops.logical_and(mask, picture.convert("1")))
    d = ImageDraw.Draw(img)
    for x, y, bright in beam_sparks(t, 150, *places):
        x, y = round(x * w), round(y * h)
        if bright > 0.8:
            d.line([(x - 1, y), (x + 1, y)], fill=1)
        if bright > 0.55:
            d.line([(x, y - 2), (x, y + 2)], fill=1)
        d.point((x, y), fill=1)


def hall(t):
    """The hall we're drawn down: (how far off the picture is, [(how far off a
    frame is, its number)] with the furthest first). 1 fills the display."""
    q = _part(t, PULLED)
    depth = 1 + (FAR - 1) * q * q * (1.6 - 0.6 * q)
    return depth, [(depth - i * HALL_GAP, i) for i in range(1, int(depth / HALL_GAP) + 1)
                   if depth - i * HALL_GAP > 0.9]


def hall_box(size, far):
    """What's that far off, as a rectangle on the display."""
    (w, h), x, y = size, size[0] / 2 / far, size[1] / 2 / far
    return round(w / 2 - x), round(h / 2 - y), round(w / 2 + x) - 1, round(h / 2 + y) - 1


def hall_light(t):
    """How bright each picture is, from 0 to 1: (old, new)."""
    return 1 - _smooth(_part(t, DIMMED)), _smooth(_part(t, FADED_IN))


def pullback(img, old, new, t):
    """We're drawn back down a hall as old shrinks away, then new fades in."""
    w, h = img.size
    if t <= 0 or t >= 1:
        img.paste(new if t else old)
        return
    (light, shown), (depth, frames), grain = hall_light(t), hall(t), _grain(w, h)
    d = ImageDraw.Draw(img)
    if light:
        left, top, right, bottom = hall_box(img.size, depth)
        size = max(1, right - left + 1), max(1, bottom - top + 1)
        img.paste(old.convert("L").resize(size, Image.BOX).point(lambda v: 255 if v > 100 else 0).convert("1"), (left, top))
        drawn = h
        for far, _ in [*reversed(frames), (depth, 0)] if depth > 1.02 else ():
            box = hall_box(img.size, far)
            if drawn == h or box[1] - drawn >= 3:       # far away, they'd run together
                d.rectangle(box, outline=1)
                drawn = box[1]
        for x, y, u, v in ((0, 0, left, top), (w - 1, 0, right, top), (0, h - 1, left, bottom), (w - 1, h - 1, right, bottom)):
            d.line([(x, y), (u, v)], fill=1)
    for level, picture in ((light, None), (shown, new)):
        mask = Image.new("1", (w, h))
        mask.putdata([255 * (g < level) for g in grain])
        if picture is None:
            if level < 1:
                img.paste(0, (0, 0), ImageChops.invert(mask.convert("L")).convert("1"))
        elif level:
            img.paste(1, (0, 0), ImageChops.logical_and(mask, picture.convert("1")))


@functools.lru_cache(maxsize=8)
def script(width, height):
    """The line of writing, to fit a display: [(when it's begun and done, from
    0 to 1, thick or thin, points)], and the height of a small letter."""
    order = [i % len(SCRIPT) for i in range(LETTERS)]
    length = sum(ADVANCES[i] for i in order)
    unit = min(width * 0.94 / length, height / 3.9)
    left, middle = (width - unit * (length - 0.4)) / 2, height / 2 + unit * 0.3
    strokes, along = [], 0.0
    for i in order:
        begun, taken = (left + along * unit) / width, ADVANCES[i] * unit / width
        for n, (thick, curves) in enumerate(SCRIPT[i]):
            points = []
            for a, b, c, e in curves:
                run = []
                for step in range(9):
                    q = step / 8
                    k = (1 - q) ** 3, 3 * q * (1 - q) ** 2, 3 * q * q * (1 - q), q ** 3
                    x, y = (sum(m * p[j] for m, p in zip(k, (a, b, c, e))) for j in (0, 1))
                    x = left + (along + x) * unit
                    bend = ((x / width - 0.5) * 2) ** 2 * unit * 0.25      # it's a ring, after all
                    run.append((x, middle + y * unit + bend))
                if curves is _DOTS or not points:
                    points.append(run)
                else:
                    points[-1] += run[1:]
            each = taken / len(SCRIPT[i])
            strokes += [(begun + n * each, begun + (n + 1.3) * each, thick, tuple(run)) for run in points]
        along += ADVANCES[i]
    return strokes, unit


def written(t):
    """How far across the pen is, as a part of the width."""
    return -0.04 + 1.12 * _part(t, WRITTEN)


def strokes_at(size, t):
    """What's been written by then: [(how long ago, thick, points)]."""
    pen, out = written(t), []
    for begun, done, thick, points in script(*size)[0]:
        if pen > begun:
            n = max(2, round(len(points) * min(1, (pen - begun) / (done - begun))))
            out.append((pen - begun, thick, points[:n]))
    return out


def inscription(img, old, new, t):
    """Letters of fire are written across old, burning it away, then cool as
    new appears."""
    w, h = img.size
    if t <= 0 or t >= 1:
        img.paste(new if t else old)
        return
    d, grain, shown = ImageDraw.Draw(img), _grain(w, h), _smooth(_part(t, COOLED))
    pen = written(t) * w
    if t < WRITTEN[1]:
        img.paste(old)
        for y, r in enumerate(_rows_torn(h, 33)):
            edge = pen + 7 * r - 2
            if edge > 0:
                d.line([(0, y), (edge, y)], fill=0)
                if (y + int(t * 90)) % 3:
                    d.point((edge + 1, y), fill=1)
    strokes = strokes_at(img.size, t)
    bold = FLARE[0] < t < FLARE[1]
    if t < WRITTEN[1]:
        for _, thick, points in strokes:
            d.line(points, fill=0, width=thick + 2)
    for _, thick, points in strokes:
        d.line(points, fill=1, width=thick + bold)
    if shown:
        px, fresh = img.load(), new.load()
        for i, g in enumerate(grain):
            x, y = i % w, i // w
            if g < shown:
                px[x, y] = fresh[x, y]
            elif g < shown * 2:
                px[x, y] = 0
    elif t < WRITTEN[1]:
        rng = random.Random(int(t * 60))
        for _ in range(7):
            d.point((pen + rng.gauss(0, 5), h / 2 + rng.gauss(0, h / 5)), fill=1)


# ----------------------------------------------------------------- katana

def _between(keys, now):
    """The values at a moment, from [(when, values...)], easing between them."""
    for (a, *before), (b, *after) in zip(keys, keys[1:]):
        if now < b:
            part = _smooth((now - a) / (b - a))
            return [p + (q - p) * part for p, q in zip(before, after)]
    return keys[-1][1:]


def katana_scale(width, height):
    """How large a unit of the swordsman is."""
    return min(height / 150, width / 260)


def swordsman(seconds, reach):
    """(how far the head's middle is above the bottom edge, how far to the
    right, shapes) in the swordsman's own units. reach is how far away the
    piece to kick is. Shapes are from back to front, around the head's middle:
    (color, [(x, y, half the thickness)]) for a limb, or
    (color, (x, y, half the width, half the height)) for an oval."""
    up, = _between(SWORDSMAN_UP, seconds)
    look, wide = _between(LOOKS, seconds)
    hands = [_between(keys, seconds) for keys in (LEFT_HAND, RIGHT_HAND)]
    if WAVES[0] < seconds < WAVES[1]:
        hands[1][0] += 9 * math.sin((seconds - WAVES[0]) * 17)
    kick = _smooth((seconds - KICKS[0]) / (KICKS[1] - KICKS[0])) - _smooth((seconds - KICKS[2]) / (KICKS[3] - KICKS[2]))
    shapes = []
    for side, (_, _, _, drawn) in zip((-1, 1), hands):
        if drawn < 0.5:                 # the swords on his back
            shapes.append(("steel", [(side * 24, 44, 3.5), (side * 47, 2, 3.5)]))
    shapes += [("suit", [(0, 36, 11), (0, 50, 15)]),
               ("suit", [(-24, 62, 15), (24, 62, 15)]),
               ("suit", [(0, 72, 31), (0, 160, 27)]),
               ("dark", [(-26, 54, 3.5), (22, 118, 3.5)]), ("dark", [(26, 54, 3.5), (-22, 118, 3.5)])]
    if kick > 0:
        x, y = 30 + (reach - 30) * kick, 150 - 128 * kick
        shapes += [("suit", [(12, 140, 15), (x * 0.5 + 6, y * 0.55 + 52, 13), (x - 6, y, 9)]),
                   ("dark", [(x - 4, y + 5, 10), (x + 3, y - 17, 7)])]
    shapes += [("suit", (0, 0, 29, 35)),
               *(("dark", (side * 13, -2, 10.5, 16)) for side in (-1, 1)),
               *(("eye", (side * 13 + look * 5, -3, 6, 5.5 * wide)) for side in (-1, 1))]
    for side, (x, y, way, drawn) in zip((-1, 1), hands):
        if drawn > 0:
            dx, dy = math.cos(math.radians(way)), math.sin(math.radians(way))
            shapes += [("steel", [(x, y, 3.2), (x + dx * 92 * drawn, y + dy * 92 * drawn, 1.8)]),
                       ("dark", [(x - dx * 16, y - dy * 16, 3.6), (x + dx * 8, y + dy * 8, 3.6)])]
        shapes += [("suit", [(side * 34, 62, 11), ((side * 34 + x) / 2 + side * 13, (62 + y) / 2 + 12, 9), (x, y, 8)]),
                   ("dark", (x, y, 8.5, 8.5))]
    return up, -16 * kick, shapes


def katana_cuts(seconds, width, height):
    """Each cut so far, as (start, end, seconds since it was made)."""
    lines = (((width, 0), (0, height)), ((0, 0), (width, height)))
    for (start, end), when in zip(lines, CUTS):
        part = min(1, (seconds - when) / CUT_TIME)
        if part > 0:
            yield start, tuple(s + (e - s) * part for s, e in zip(start, end)), seconds - when - CUT_TIME


def katana_pieces(seconds, width, height):
    """What's left of the picture: (corners, turn in degrees, (x, y) to move,
    the point it turns around) for each piece that can be seen."""
    middle, right = (width / 2, height / 2), width
    fell = seconds - FALLS
    for corners, late, turn in ((((0, height), (right, height)), 0, 3), (((0, 0), (0, height)), 0.07, 9),
                                (((0, 0), (right, 0)), 0.16, -5)):
        drop = max(0, fell - late) / 0.5
        if drop < 1:
            yield (middle, *corners), turn * drop, (0, height * 1.15 * drop * drop), middle
    gone = (seconds - KICKS[1]) / 0.45
    if gone < 1:
        swing = 0 if fell < 0 else 5 * (1 - math.exp(-fell * 5) * math.cos(fell * 11))
        gone = max(0, gone)
        yield ((middle, (right, 0), (right, height)), swing - 60 * gone,
               (width * 0.95 * gone, -height * 0.25 * gone), (right, 0))


def turned(point, turn, move, around):
    """Where a point of a piece has got to. Turning is clockwise."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    x, y = point[0] - around[0], point[1] - around[1]
    return around[0] + x * c - y * s + move[0], around[1] + x * s + y * c + move[1]


def paste_piece(img, old, piece):
    """Draw one of katana_pieces() of old. Returns its corners."""
    corners, turn, move, around = piece
    mask = Image.new("1" if img.mode == "1" else "L", old.size)
    ImageDraw.Draw(mask).polygon(corners, fill=255)
    place = [turned(p, turn, move, around) for p in corners]
    at = round(move[0]), round(move[1])
    if turn:
        old, mask = (i.rotate(-turn, Image.NEAREST, center=around) for i in (old, mask))
    img.paste(old, at, mask)
    return place


def katana(img, old, new, t):
    """A masked swordsman looks up over the bottom edge, waves, and cuts old
    into four. Three pieces fall; he has to kick the last one off new."""
    w, h = img.size
    seconds, scale = t * KATANA_TIME, katana_scale(w, h)
    d = ImageDraw.Draw(img)
    if seconds < FALLS:
        img.paste(old)
    else:
        img.paste(new)
        for piece in katana_pieces(seconds, w, h):
            a, b, c = paste_piece(img, old, piece)
            d.line([b, a, c], fill=1)
    for start, end, age in katana_cuts(seconds, w, h):
        if seconds < FALLS:
            d.line([start, end], fill=0, width=3)
            if age < 0.12:
                d.line([start, end], fill=1, width=2 if age < 0 else 1)
    up, across, shapes = swordsman(seconds, max(70, min(150, 0.29 * w / scale)))
    if up <= -60:
        return
    big = 4                             # drawn larger, then made smaller
    lit, whole = (Image.new("L", (w * big, h * big)) for _ in range(2))
    draw, outline = ImageDraw.Draw(lit), ImageDraw.Draw(whole)
    s, x0, y0 = scale * big, (w / 2 + across * scale) * big, (h - up * scale) * big
    for color, shape in shapes:
        fill = 0 if color == "dark" else 255
        for grow, ink, on in ((1.1, 255, outline), (0.7 if fill and color != "eye" else 0, 0, draw), (0, fill, draw)):
            _solid(on, shape, x0, y0, s, grow * big, ink, 0.8 * big)
    lit, whole = (i.resize((w, h), Image.BOX).point(lambda v: 255 if v > 118 else 0).convert("1") for i in (lit, whole))
    img.paste(0, (0, 0), whole)
    img.paste(1, (0, 0), lit)


def _solid(d, shape, x0, y0, scale, grow, color, least=0.0):
    """Draw one of swordsman()'s shapes, grow pixels larger all around. One
    that's made of corners stays as it is."""
    if isinstance(shape, tuple) and isinstance(shape[0], tuple):
        d.polygon([(x0 + x * scale, y0 + y * scale) for x, y in shape], fill=color)
        return
    if isinstance(shape, tuple):
        x, y, rx, ry = shape
        x, y, rx, ry = x0 + x * scale, y0 + y * scale, max(least, rx * scale) + grow, max(least, ry * scale) + grow
        d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=color)
        return
    joints = [(x0 + x * scale, y0 + y * scale, max(least, r * scale) + grow) for x, y, r in shape]
    for x, y, r in joints:
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)
    for (ax, ay, a), (bx, by, b) in zip(joints, joints[1:]):
        far = math.hypot(bx - ax, by - ay) or 1
        nx, ny = (ay - by) / far, (bx - ax) / far
        d.polygon([(ax + nx * a, ay + ny * a), (bx + nx * b, by + ny * b),
                   (bx - nx * b, by - ny * b), (ax - nx * a, ay - ny * a)], fill=color)


# ------------------------------------------------------------------ trunk

def trunk_lid(seconds):
    """How much of the view the lid covers, from the top, from 0 to 1."""
    if seconds < SLAMS[0] + SLAM_TIME:
        return max(0, (seconds - SLAMS[0]) / SLAM_TIME) ** 2
    if seconds < OPENS[2]:
        return 1 - 0.08 * _smooth((seconds - OPENS[0]) / (OPENS[1] - OPENS[0]))
    if seconds < SLAMS[1]:
        return 0.92 * (1 - _smooth((seconds - OPENS[2]) / (OPENS[3] - OPENS[2])))
    if seconds < SLAMS[1] + SLAM_TIME:
        return ((seconds - SLAMS[1]) / SLAM_TIME) ** 2
    after = (seconds - SLAMS[1] - SLAM_TIME) / 0.3      # it bounces once
    return 1 - 0.07 * math.sin(after * math.pi) if after < 1 else 1


def trunk_scale(width, height):
    return min(height / 140, width / 250)


def trunk_people(seconds, apart):
    """The two looking in, as shapes like swordsman()'s, from back to front.
    0, 0 is the middle of the bottom edge; each is apart from that."""
    left, right, shrug = _between(GLANCES, seconds)
    shapes = []
    for side, look, lift in ((-1, left, 0), (1, right, shrug)):
        x, y = side * apart, -98 + 3 * math.sin(seconds * 1.7 + side)
        f = x + look * 7            # the middle of the face
        up = y - 7 * lift
        if side > 0:                # long hair
            shapes.append(("suit", [(x, y - 2, 25), (x, y + 22, 24)]))
        shapes += [("suit", [(x, up + 54, 12), (x - 34, up + 68, 13), (x - 42, y + 150, 20)]),
                   ("suit", [(x, up + 54, 12), (x + 34, up + 68, 13), (x + 42, y + 150, 20)]), ("suit", [(x, up + 84, 30), (x, y + 150, 44)]),
                   ("skin", [(x, y + 24, 9), (x, y + 40, 10)]), ("shirt", [(x, y + 50, 14), (x, y + 104, 2)]),
                   ("suit", [(x, y + 50, 4), (x, y + 96, 5.5)]),
                   ("suit", (x - look * 2, y - 6, 23, 27)), ("skin", (f, y + 3, 18.5, 25)),
                   ("suit", [(x + look * 3 - 11, y - 21, 6), (x + look * 3 + 11, y - 21, 6)])]
        if side < 0:                # dark glasses
            shapes += [("suit", [(f - 15, y - 3, 1.5), (f + 15, y - 3, 1.5)]),
                       *(("suit", (f + s * 8 + look * 2, y - 1, 7, 5.5)) for s in (-1, 1)), ("suit", [(f - 5, y + 16, 1.4), (f + 6, y + 15, 1.4)])]
        else:                       # a moustache
            shapes += [*(("suit", (f + s * 8 + look * 3, y - 2, 3, 3.5)) for s in (-1, 1)),
                       ("suit", [(f - 9, y + 15, 2), (f, y + 11, 3), (f + 9, y + 15, 2)])]
        if lift > 0.05:
            for s in (-1, 1):
                hx, hy = x + s * (40 + 24 * lift), y + 104 - 40 * lift
                shapes += [("suit", [(x + s * 38, up + 70, 13), (x + s * 50, y + 104, 11), (hx, hy, 9)]),
                           ("skin", (hx + s * 6, hy - 9, 8.5, 9))]
    return shapes


def trunk_sides(size, thick, corner):
    """A mask of what the sides of the trunk hide."""
    sides = Image.new("1", size, 1)
    ImageDraw.Draw(sides).rounded_rectangle((thick, -2 * corner, size[0] - 1 - thick, size[1] - 1 - thick), corner, fill=0)
    return sides


def trunk(img, old, new, t):
    """A lid slams on old. It opens, two people in suits look in at us from
    above, and it's slammed again with new on it."""
    w, h = img.size
    seconds, scale = t * TRUNK_TIME, trunk_scale(w, h)
    lid, edge = trunk_lid(seconds), round(h * trunk_lid(seconds))
    if t <= 0 or t >= 1:
        img.paste(new if t else old)
        return
    d = ImageDraw.Draw(img)
    if seconds < OPENS[0]:
        img.paste(old)
    else:
        d.rectangle((0, 0, w, h), fill=1)
        if lid < 0.9:
            big = 4                     # drawn larger, then made smaller
            view = Image.new("L", (w * big, h * big), 255)
            on = ImageDraw.Draw(view)
            for color, shape in trunk_people(seconds, max(46, min(78, 0.17 * w / scale))):
                if color == "suit":     # so that they stay apart
                    _solid(on, shape, w / 2 * big, h * big, scale * big, 0.35 * big, 0, 0.5 * big)
                else:
                    _solid(on, shape, w / 2 * big, h * big, scale * big, 0.6 * big, 0)
                    _solid(on, shape, w / 2 * big, h * big, scale * big, 0, 255)
            img.paste(view.resize((w, h), Image.BOX).point(lambda v: 255 if v > 128 else 0).convert("1"))
            img.paste(0, (0, 0), trunk_sides((w, h), 2, 7))
    if edge > 0:
        d.rectangle((0, 0, w, edge - 1), fill=0)
        if seconds >= SLAMS[1]:
            img.paste(new, (0, edge - h))
        elif seconds < SLAM_TIME and edge < h:
            d.line((0, edge, w, edge), fill=1)
        if 0 < edge < h and seconds >= SLAMS[1]:
            d.line((0, edge, w, edge), fill=0)


# ------------------------------------------------------------------ montage

def montage_scale(width, height):
    return min(height / 100, width / 170)


def montage_shot(shot, age):
    """(background, shapes) of one of the shots, age seconds into it. They're
    like swordsman()'s, or a tuple of corners; 0, 0 is the middle."""
    return (_taxi, _plane, _drink, _passport)[shot](age)


def _taxi(age):
    x, wide = 75 * (1 - _smooth(age / 0.4)), 1000
    y = 2.5 * math.sin(age * 30) * math.exp(-age * 6)

    def at(*corners):
        return tuple((x + a, y + b) for a, b in corners)
    shapes = [("dark", ((-wide, 36), (wide, 36), (wide, wide), (-wide, wide)))]
    if x > 4:
        shapes += [("dark", [(x + 80, b, 1.6), (x + 80 + a * x / 75, b, 0.8)]) for a, b in ((60, -24), (95, -4), (70, 16))]
    shapes += [("dark", at((-11, -34), (-11, -48), (17, -48), (17, -34))), ("lamp", at((-7, -38), (-7, -44), (13, -44), (13, -38))),
               ("dark", at((-72, 24), (-74, 2), (-67, -6), (-40, -10), (-27, -32), (-18, -37), (34, -37), (44, -32), (57, -8), (69, -3), (71, 24))),
               ("glass", at((-32, -10), (-21, -30), (-4, -30), (-4, -10))), ("glass", at((3, -10), (3, -30), (32, -30), (38, -26), (46, -10))),
               ("glass", [(x, y - 4, 1.1), (x, y + 19, 1.1)]), ("glass", [(x + 7, y - 2, 1.3), (x + 14, y - 2, 1.3)]),
               ("lamp", (x - 68, y + 5, 4.5, 5))]
    for wheel in (-44, 44):
        shapes += [("taxi", (x + wheel, 23 + y, 17, 17)), ("dark", (x + wheel, 24, 14, 14)), ("glass", (x + wheel, 24, 5.5, 5.5))]
    return "taxi", shapes


def _plane(age):
    shapes = []
    for a, b, size in ((-60, 30, 1), (75, -26, 0.8), (150, 26, 1.1), (-140, -22, 0.9)):
        puffs = [(a - age * 45 * size + p * size, b - q * size, r * size, r * 0.75 * size) for p, q, r in ((-17, 0, 11), (0, 5, 16), (18, 0, 12))]
        shapes += [("haze", (p, q, r + 2.4, s + 2.4)) for p, q, r, s in puffs] + [("cloud", puff) for puff in puffs]
    x, y, turn = -22 + 46 * age, 12 - 24 * age, math.radians(-17)
    cos, sin = math.cos(turn), math.sin(turn)

    def at(a, b):
        return x + a * cos - b * sin, y + a * sin + b * cos

    def corners(*points):
        return tuple(at(a, b) for a, b in points)
    shapes += [("wing", corners((14, -6), (-16, -32), (-28, -32), (-10, -6))), ("wing", corners((-62, 0), (-78, -33), (-62, -33), (-36, -7))),
               ("plane", [(*at(a, b), r) for a, b, r in ((-66, -2, 4), (-38, 0, 10.5), (42, 0, 10.5), (62, 3, 5.5))]),
               *(("porthole", (*at(a, -3), 2.5, 2.5)) for a in range(-30, 41, 10)), ("porthole", corners((50, -6), (59, -2), (58, 1), (49, -1))),
               ("wing", corners((20, 4), (-28, 40), (-43, 40), (-12, 4)))]
    return "sky", shapes


def _drink(age):
    wide, lands = 1000, 0.3
    y = -110 * (1 - min(1, age / lands) ** 2)
    if age > lands:
        y = -5 * abs(math.sin((age - lands) * 16)) * math.exp(-(age - lands) * 9)
    level = -10 + 36 * _smooth((age - 0.48) / 0.27)     # somebody's thirsty

    def side(b):                # how far in the glass is at a height
        return 23 - (b + 32) * 0.09
    shapes = [("dark", ((-wide, 34), (wide, 34), (wide, wide), (-wide, wide))),
              ("dark", tuple((a, b + y) for a, b in ((-29, -32), (-23, 35), (23, 35), (29, -32)))),
              ("glass", tuple((a, b + y) for a, b in ((-23, -33), (-side(27), 27), (side(27), 27), (23, -33))))]
    if level < 25:
        shapes.append(("whiskey", tuple((a, b + y) for a, b in ((-side(level), level), (-side(27), 27), (side(27), 27), (side(level), level)))))
    ice = min(level, 11) + y if level < 11 else 11 + y
    shapes += [("dark", ((-12, ice - 3), (4, ice - 6), (7, ice + 10), (-9, ice + 13))), ("glass", ((-9.5, ice - 0.5), (2, ice - 3), (4.5, ice + 8), (-7, ice + 10.5)))]
    splash = age - lands
    if 0 < splash < 0.5:
        for a, up, r in ((-115, 150, 4), (-60, 215, 5), (40, 230, 4), (80, 180, 5.5), (140, 120, 3.5)):
            shapes.append(("whiskey", (a * splash + (-9 if a < 0 else 9), -26 - up * splash + 420 * splash * splash, r, r * 1.2)))
    return "bar", shapes


def _passport(age):
    shapes = [("dark", ((-82, -34), (-34, -34), (-34, 32), (-82, 32))), ("photo", ((-78, -30), (-38, -30), (-38, 28), (-78, 28))),
              ("dark", (-58, -8, 11, 14)), ("dark", ((-76, 28), (-71, 13), (-58, 8), (-45, 13), (-40, 28)))]
    shapes += [("line", [(-22, b, 1.7), (a, b, 1.7)]) for a, b in ((34, -30), (70, -15), (52, 0), (76, 15), (40, 30))]
    drops, landed = STAMPS[0] - SHOTS[3], STAMPS[1] - SHOTS[3]
    (x, y), size = (34, -62 + 90 * _smooth((age - 0.1) / 0.3) - 12 * _smooth((age - 0.55) / 0.2)), 0.65
    if age > drops:             # it grows until there's nothing else
        part = min(1, (age - drops) / (landed - drops)) ** 2
        size = 0.65 + 15.35 * part
        x, y = x * (1 - part), y + (16 * 17 - y) * part

    def at(*corners):
        return tuple((x + a * size, y + b * size) for a, b in corners)
    shapes += [("rim", at((-51, -35), (51, -35), (57, 3), (-57, 3))), ("rim", [(x, y - 50 * size, 9 * size), (x, y - 28 * size, 12 * size)]),
               ("rim", (x, y - 62 * size, 19 * size, 16 * size)), ("stamp", (x, y - 62 * size, 16 * size, 13 * size)),
               ("stamp", [(x, y - 52 * size, 6 * size), (x, y - 28 * size, 9 * size)]), ("stamp", at((-45, -32), (45, -32), (51, -6), (-51, -6))),
               ("ink", at((-51, -6), (51, -6), (51, 0), (-51, 0)))]
    return "page", shapes


def montage_stamp(seconds):
    """How much of the view the stamp covers, from the top, once it has landed."""
    return 1 - _smooth((seconds - STAMPS[2]) / (STAMPS[3] - STAMPS[2])) if seconds >= STAMPS[1] else 0


def montage_shots(seconds):
    """[(shot, its age, how far off it still is, from 1 to 0)], the last on top."""
    shots = [(n, seconds - at, max(0, 1 - (seconds - at) / SHOT_TIME) ** 2) for n, at in enumerate(SHOTS) if seconds > at]
    return shots[-2:] if shots and shots[-1][2] else shots[-1:]


# What's dark on a display with two colors.
DARK_PARTS = {"dark", "haze", "wing", "plane", "whiskey", "line", "stamp", "ink"}


def montage(img, old, new, t):
    """A taxi, a plane, a drink and a passport slam in, one after the other.
    The stamp comes down on everything, and leaves new."""
    w, h = img.size
    seconds, scale, big = t * MONTAGE_TIME, montage_scale(w, h), 4
    img.paste(new if seconds >= STAMPS[1] else old)
    if t <= 0 or t >= 1:
        return
    d = ImageDraw.Draw(img)
    if seconds >= STAMPS[1]:
        edge = round(h * montage_stamp(seconds))
        if edge > 0:
            d.rectangle((0, 0, w, edge - 1), fill=0)
            if edge < h:
                d.line((0, edge, w, edge), fill=1)
        return
    for shot, age, off in montage_shots(seconds):
        view = Image.new("L", (w * big, h * big), 255)
        on = ImageDraw.Draw(view)
        for color, shape in montage_shot(shot, age)[1]:
            _solid(on, shape, w / 2 * big, h / 2 * big, scale * big, 0, 0 if color in DARK_PARTS else 255, 0.5 * big)
        x, y = (round(side * off * size) for side, size in zip(SHOT_FROM[shot], (w, h)))
        if off:                 # an edge, to tell it from the one before
            d.rectangle((x - 3, y - 3, x + w + 2, y + h + 2), fill=0)
        img.paste(view.resize((w, h), Image.BOX).point(lambda v: 255 if v > 128 else 0).convert("1"), (x, y))


# ------------------------------------------------------------------ breath

def breath_row(w, h):
    """(size, the middle of each letter), beside or above a picture."""
    if w > h * 2.6:             # in a row on the right
        return h * 0.66, [(w - h * (0.47 + 0.79 * (2 - n)), h / 2) for n in range(3)]
    if w > h:                   # down the right side
        return h * 0.25, [(w / 2 + h * 0.42, h * (0.5 + 0.28 * (n - 1))) for n in range(3)]
    return w * 0.25, [(w * (0.5 + 0.3 * (n - 1)), h * 0.27) for n in range(3)]


def breath_letters(size, seconds):
    """[(strokes, x, y, scale)] of the letters that have landed."""
    large, places = breath_row(*size)
    scale = large / 90
    letters = []
    for strokes, at, (x, y) in zip(BRUSHED, STOMPS, places):
        if seconds >= at:
            now = scale * (1 + 0.8 * (1 - _part(seconds, (at, at + STAMP_TIME))) ** 2)
            letters.append((strokes, x - 52 * now, y - 43 * now, now))
    return letters


def breath_shake(seconds):
    """How far down the view is, as a part of its height."""
    age = min((seconds - at for at in STOMPS if seconds >= at), default=9)
    return 0.07 * math.exp(-age * 8) * math.cos(age * 26) if age < 0.5 else 0


def breath_scale(width, height):
    return min(height / 105, width / 170)


def breath_place(width, height):
    """Where the lizard's 0, 0 is, once it's up."""
    scale = breath_scale(width, height)
    return 36 * scale + 0.06 * width, height - 104 * scale


PIVOT = (50, 43)        # what its head turns around, and where the beam is from


def breath_aim(seconds):
    return AIMS[0] + (AIMS[1] - AIMS[0]) * _smooth(_part(seconds, SWEEPS))


def breath_burnt(seconds):
    """The angles that new is seen between, from the pivot, in degrees."""
    more = _smooth(_part(seconds, BURNS))
    top = breath_aim(seconds)
    return top + (-180 - top) * more, AIMS[0] + (180 - AIMS[0]) * more


def breath_wedge(width, height, low, high):
    """The part of the view between two angles, as corners."""
    scale, (x0, y0) = breath_scale(width, height), breath_place(width, height)
    x, y, far = x0 + PIVOT[0] * scale, y0 + PIVOT[1] * scale, 2 * (width + height)
    steps = max(1, math.ceil((high - low) / 30))
    turns = [math.radians(low + (high - low) * n / steps) for n in range(steps + 1)]
    return [(x, y)] + [(x + far * math.cos(a), y + far * math.sin(a)) for a in turns]


def lizard(seconds):
    """Its shapes, like swordsman()'s or a tuple of corners, from back to front."""
    gape = _smooth(_part(seconds, GAPES)) * (1 - _smooth(_part(seconds, (BREATHED[1], BREATHED[1] + 0.3))))
    turn = math.radians(breath_aim(seconds) * _smooth(_part(seconds, GAPES)) * (1 - _smooth(_part(seconds, BURNS))))
    cos, sin = math.cos(turn), math.sin(turn)

    def at(x, y, *more):
        x, y = x - PIVOT[0], y - PIVOT[1]
        return (PIVOT[0] + x * cos - y * sin, PIVOT[1] + x * sin + y * cos, *more)
    shapes = []
    spines = ((-31, 106, 17, 200), (-23, 88, 22, 204), (-11, 69, 25, 208), (3, 53, 22, 212), (16, 39, 17, 216), (27, 29, 12, 222), (37, 22, 8, 230))
    for n, (x, y, long, way) in enumerate(spines):
        nx, ny = math.cos(math.radians(way)), math.sin(math.radians(way))
        lit = seconds >= CHARGED[0] + (CHARGED[1] - CHARGED[0]) * n / (len(spines) - 1) and seconds < SINKS[0]
        shapes.append(("lit" if lit else "spine", tuple(
            (x + long * (a * nx - b * ny), y + long * (a * ny + b * nx))
            for a, b in ((-0.4, 0.65), (0.35, 0.5), (0.45, 0.28), (1, 0.12), (0.62, -0.1), (0.66, -0.34), (0.2, -0.5), (-0.4, -0.6)))))
    shapes += [("hide", [(8, 132, 46), (18, 88, 35), (34, 56, 23), (48, 38, 15)]),
               ("hide", [at(50, 32, 14), at(66, 32, 9.5), at(79, 35, 5.5)]), ("hide", [at(54, 24, 6), at(65, 25, 4)]),
               ("hide", [at(50, 46, 11), at(64, 49 + 6 * gape, 5), at(75 - 3 * gape, 50 + 10 * gape, 3)]),
               ("hide", [(44, 84, 10), (66, 92, 7), (76, 84, 4.5)]), ("hide", [(76, 84, 3), (84, 80, 1.5)]), ("hide", [(76, 86, 3), (85, 87, 1.5)])]
    if gape > 0.1:
        shapes.append(("lit", (at(58, 42), at(80, 41), at(74 - 3 * gape, 46 + 9 * gape), at(62, 45 + 5 * gape))))
    shapes.append(("lit", (*at(65, 29), 2.4, 2)))
    return shapes


def breath_sunk(seconds):
    """How far below its place it is, in its own units."""
    return 125 * (1 - _smooth(_part(seconds, RISEN)) + _smooth(_part(seconds, SINKS)))


def breath_beam(width, height, seconds):
    """(from, to, half the thickness) of the beam, or None."""
    if not BREATHED[0] <= seconds < BREATHED[1]:
        return None
    scale, (x0, y0) = breath_scale(width, height), breath_place(width, height)
    turn, far = math.radians(breath_aim(seconds)), 2 * (width + height)
    x, y = x0 + PIVOT[0] * scale, y0 + PIVOT[1] * scale
    thick = 7.5 * min(_part(seconds, (BREATHED[0], BREATHED[0] + 0.15)), 1 - _part(seconds, (BREATHED[1] - 0.15, BREATHED[1])))
    return ((x + 29 * scale * math.cos(turn), y + 29 * scale * math.sin(turn)),
            (x + far * math.cos(turn), y + far * math.sin(turn)), (thick + 0.6 * math.sin(seconds * 40)) * scale if thick > 1 else thick * scale)


def breath(img, old, new, t):
    """Footsteps shake old. A giant lizard comes up, its spines light up, and
    its breath burns old away from new."""
    img.paste(new if t >= 1 else old)
    if t <= 0 or t >= 1:
        return
    (w, h), seconds, big = img.size, t * BREATH_TIME, 4
    d = ImageDraw.Draw(img)
    shake = round(h * breath_shake(seconds))
    if shake:
        d.rectangle((0, 0, w, h), fill=0)
        img.paste(old, (0, shake))
    letters = Image.new("L", (w * big, h * big), 128)
    on = ImageDraw.Draw(letters)
    for strokes, x, y, scale in breath_letters((w, h), seconds):
        for grow, color in ((1.3 * big, 0), (0, 255)):
            for stroke in strokes:
                _solid(on, list(stroke), x * big, (y + shake) * big, scale * big, grow, color, 0.5 * big)
    _paste_tones(img, letters)
    if seconds >= SWEEPS[0]:
        low, high = breath_burnt(seconds)
        if high - low >= 359.9:
            img.paste(new)
        else:
            wedge, corners = Image.new("1", (w, h)), breath_wedge(w, h, low, high)
            ImageDraw.Draw(wedge).polygon(corners, fill=1)
            img.paste(new, (0, 0), wedge)
            for corner in (corners[1], corners[-1]):
                d.line((corners[0], corner), fill=0, width=3)
                d.line((corners[0], corner), fill=1)
    beam = breath_beam(w, h, seconds)
    if beam:
        (ax, ay), (bx, by), thick = beam
        for grow, color in ((1.5, 0), (0, 1)):
            _solid(d, [(ax, ay, max(0.5, thick) + grow), (bx, by, max(0.5, thick * 1.5) + grow)], 0, 0, 1, 0, color)
    sunk = breath_sunk(seconds)
    if sunk < 125:
        scale, (x0, y0) = breath_scale(w, h), breath_place(w, h)
        view = Image.new("L", (w * big, h * big), 128)
        on, place = ImageDraw.Draw(view), (x0 * big, (y0 + sunk * scale) * big, scale * big)
        shapes = lizard(seconds)
        for color, shape in shapes:     # an edge around all of it
            if isinstance(shape, tuple) and isinstance(shape[0], tuple):
                line = [(place[0] + x * place[2], place[1] + y * place[2]) for x, y in shape]
                on.line(line + line[:2], fill=255, width=2 * big, joint="curve")
            else:
                _solid(on, shape, *place, big, 255)
        for color, shape in shapes:
            _solid(on, shape, *place, 0, 255 if color == "lit" else 0, 0.4 * big)
        _paste_tones(img, view)


def _paste_tones(img, large):
    """Paste what's dark or light in a larger picture, but not its grey."""
    small = large.resize(img.size, Image.BOX)
    img.paste(1, (0, 0), small.point(lambda v: 255 if v > 185 else 0).convert("1"))
    img.paste(0, (0, 0), small.point(lambda v: 255 if v < 70 else 0).convert("1"))


# ------------------------------------------------------------------ gust

def gust_wind(seconds):
    """How hard it blows, from 0 to 1."""
    return 0.15 + 0.85 * _smooth((seconds - 2.3) / 0.5) * (1 - _smooth((seconds - 4.2) / 0.7))


def gust_scale(width, height):
    """How large a unit of the one with the umbrella is."""
    return min(height * (0.8 if width > 2.6 * height else 0.5), width * 0.5) / 118


def floater(seconds):
    """Someone small with an umbrella, as shapes like lizard()'s. 0, 0 is the hand."""
    flip = _smooth(_part(seconds, FLIPS))
    swing = 5 * math.sin(seconds * 3.1) - 9 * gust_wind(seconds)

    def canopy(x, y):           # inside out, it's upside down
        return x * (1 - 0.15 * flip), -40 + (y + 40) * (1 - 2 * flip)
    dome = [canopy(36 * math.cos(a), -28 - 26 * math.sin(a)) for a in (math.pi * n / 12 for n in range(13))]
    rim = [canopy(-36 + 72 * n / 12, -28 - (4 if n % 3 else 0)) for n in range(1, 12)]
    shapes = [("stick", [(0, -58, 1.3), (0, 5, 1.3)]), ("canopy", tuple(dome + rim))]
    shapes += [("rib", [(*canopy(0, -53), 0.7), (*canopy(x * 0.75, -44), 0.7), (*canopy(x, -29), 0.7)]) for x in (-12, 12)]
    shapes += [("skin", [(-5 + swing * 0.2, 48, 2.8), (-9 + swing, 62, 2.6)]), ("skin", [(2 + swing * 0.2, 48, 2.8), (1 + swing * 1.3, 61, 2.6)]),
               ("boot", [(-9 + swing, 62, 3.2), (-6 + swing, 64, 2.8)]), ("boot", [(1 + swing * 1.3, 61, 3.2), (4 + swing * 1.3, 63, 2.8)]),
               ("dress", ((-7, 24), (2, 24), (12 + swing * 0.5, 50), (-16 + swing * 0.5, 50))),
               ("hair", (-3, 13, 10.5, 10.5)), ("hair", [(-11, 15, 4), (-17 - swing * 0.6, 23, 2)]),
               ("skin", (-0.5, 15, 7.5, 7.5)), ("hair", [(-7, 8, 3.5), (4, 7, 3)]),
               ("hair", (1, 15, 1.2, 1.7)), ("hair", (5, 15, 1.2, 1.7)),
               ("skin", [(4, 28, 2.6), (8, 14, 2.4), (1, 1, 2.8)])]
    return shapes


def turned_shape(shape, degrees):
    """One of those, turned around 0, 0."""
    cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))

    def at(x, y, *more):
        return (x * cos - y * sin, x * sin + y * cos, *more)
    if isinstance(shape, tuple) and not isinstance(shape[0], tuple):
        return at(*shape)       # an oval only moves: they're all nearly round
    return type(shape)(at(*corner) for corner in shape)


def gust_front(width, height, seconds):
    """Where old starts, as (x, y) from top to bottom. New is left of it."""
    part = _part(seconds, GUST)
    return [(width * (-0.15 + 1.3 * part + 0.05 * math.sin(n * 0.8 + seconds * 7)), height * n / 12) for n in range(13)]


def gust_leaves(width, height, seconds):
    """[(corners, which color)] of the leaves in the air."""
    rng, leaves = random.Random(13), []
    small = max(2.2, min(width, height) * 0.026)
    front = _part(seconds, GUST)
    for n in range(44):
        at, high, long, phase, turn = rng.random(), rng.random(), rng.uniform(0.8, 1.5), rng.random() * 6, rng.uniform(3, 7)
        if n < 7:               # on the breeze
            part = (seconds - 0.1 - at * 1.6) / 2.4
            x = width * (-0.1 + 1.2 * part)
        elif n < 25:            # in the gust
            part = (seconds - 2.5 - at * 1.5) / 0.9
            x = width * (-0.1 + 1.2 * part)
        else:                   # along the front
            part = front
            x = width * (-0.15 + 1.3 * part + 0.14 * (at - 0.5))
            high = (n - 25) / 18
        if not 0 < part < 1:
            continue
        y = height * (high + 0.09 * math.sin(phase + part * 7))
        a, flat = phase + seconds * turn, 0.35 + 0.65 * abs(math.cos(phase + seconds * turn * 0.7))
        cos, sin, size = math.cos(a), math.sin(a), small * long
        leaves.append((tuple((x + size * (p * cos - q * flat * sin), y + size * (p * sin + q * flat * cos))
                             for p, q in ((-1, 0), (-0.35, -0.5), (0.4, -0.42), (1, 0), (0.4, 0.42), (-0.35, 0.5))), n % 3))
    return leaves


def gust_lines(width, height, seconds):
    """Lines of wind, each a list of (x, y). Some curl at the end."""
    lines = []
    for n, (at, high, curl) in enumerate(((2.45, 0.2, 1), (2.65, 0.66, 0), (2.85, 0.4, 1), (3.1, 0.8, 1), (3.3, 0.14, 0), (3.5, 0.55, 1))):
        part = (seconds - at) / 0.95
        if not 0 < part < 1:
            continue
        points, size = [], min(width, height) * 0.1
        for k in range(25):
            u = part * 1.45 - 0.45 + 0.45 * k / 24       # how far along the line this is
            if not 0 <= u <= 1:
                continue
            x, y = width * (1.05 * min(u, 0.75) / 0.75 * (0.8 if curl else 1.05)), height * (high + 0.03 * math.sin(u * 9 + n))
            if u > 0.75 and curl:
                a = (u - 0.75) / 0.25 * 5
                r = size * (1 - a / 7)
                x, y = x + r * math.sin(a), y - size + r * math.cos(a) + size * a / 7 * 0.3
            points.append((x, y))
        if len(points) > 1:
            lines.append(points)
    return lines


def gust_grass(width, height, seconds):
    """[((x, y, half the thickness) along a blade, which color)], left to right."""
    up = _smooth(_part(seconds, GRASS[:2])) * (1 - _smooth(_part(seconds, GRASS[2:])))
    if up <= 0:
        return []
    rng, tall, wind = random.Random(4), min(height * (0.13 if width > 2.6 * height else 0.2), width * 0.22), gust_wind(seconds)
    gap = tall * 0.17
    blades = []
    for n in range(int(width / gap) + 3):
        x, high = (n - 1 + rng.uniform(-0.4, 0.4)) * gap, tall * rng.uniform(0.5, 1)
        lean = high * (0.9 * wind + 0.22 * math.sin(seconds * (2 + 6 * wind) - x / width * 7 + rng.random()))
        foot, tip = height + tall * (1 - up) * 1.1, high * (1 - 0.25 * wind)
        blades.append(([(x, foot, gap * 0.5), (x + lean * 0.35, foot - tip * 0.6, gap * 0.34), (x + lean, foot - tip, gap * 0.08)], n % 3))
    return blades


def gust_old(size, seconds):
    """A mask of where old still is, or None if it's everywhere."""
    if seconds < GUST[0]:
        return None
    w, h = size
    mask = Image.new("1", size)
    ImageDraw.Draw(mask).polygon([*gust_front(w, h, seconds), (w * 2, h), (w * 2, 0)], fill=1)
    return mask


def gust(img, old, new, t):
    """Someone floats in under an umbrella. A gust turns it inside out, and
    takes them, a lot of leaves and old away."""
    img.paste(new if t >= 1 else old)
    if t <= 0 or t >= 1:
        return
    (w, h), seconds, big = img.size, t * GUST_TIME, 4
    left = gust_old((w, h), seconds)
    if left:
        img.paste(new)
        moved = Image.new("1", (w, h))
        moved.paste(old, (round(w * 0.2 * _part(seconds, GUST) ** 2), 0))
        img.paste(moved, (0, 0), left)
    view = Image.new("L", (w * big, h * big), 128)
    on = ImageDraw.Draw(view)
    for line in gust_lines(w, h, seconds)[::2]:     # there isn't room for all
        points = [(x * big, y * big) for x, y in line]
        on.line(points, fill=0, width=3 * big, joint="curve")
        on.line(points, fill=255, width=big, joint="curve")
    for blade, _ in gust_grass(w, h, seconds):
        for grow, color in ((0.8 * big, 0), (0, 255)):
            _solid(on, blade, 0, 0, big, grow, color, 0.45 * big if color else 0)
    for leaf, _ in gust_leaves(w, h, seconds)[::2]:
        points = [(x * big, y * big) for x, y in leaf]
        on.line(points + points[:2], fill=0, width=2 * big, joint="curve")
        on.polygon(points, fill=255)
    x, y, tilt = _between(FLOATS, seconds)
    if -0.2 < x < 1.25:
        place = (x * w * big, y * h * big, gust_scale(w, h) * big)
        shapes = [(color, turned_shape(shape, tilt)) for color, shape in floater(seconds)]
        for _, shape in shapes:
            if isinstance(shape, tuple) and isinstance(shape[0], tuple):
                line = [(place[0] + p * place[2], place[1] + q * place[2]) for p, q in shape]
                on.line(line + line[:2], fill=0, width=9 * big, joint="curve")
            else:
                _solid(on, shape, *place, 4.5 * big, 0)
        for color, shape in shapes:
            _solid(on, shape, *place, 0, 0 if color in ("rib", "hair") else 255, 0.4 * big)
    _paste_tones(img, view)


# ------------------------------------------------------------------ overwrite

def overwrite_grid(width, height):
    """(columns, rows) of blocks. They're a little taller than wide, as letters are."""
    high = height / 2 if width > 2.6 * height else min(width, height) / 6
    return max(1, round(width / high / (0.58 if width > 2.6 * height else 0.75))), max(1, round(height / high))


@functools.lru_cache(maxsize=4)
def _overwrite_starts(columns, rows):
    rng, last = random.Random(29), OVERWRITE_TIME - LANDS - STAYS - CRUMBLES - 0.1
    return {(c, r): last * (0.62 * c / max(1, columns - 1) + 0.38 * rng.random()) for r in range(rows) for c in range(columns)}


@functools.lru_cache(maxsize=8)
def _crumbs(across, down, seed):
    """When each small pixel of a block goes, from 0 to 255, mostly from one end."""
    rng, img = random.Random(seed), Image.new("L", (across, down))
    img.putdata([int(255 * (0.62 * rng.random() + 0.38 * (y if seed % 2 else down - 1 - y) / max(1, down - 1)))
                 for y in range(down) for _ in range(across)])
    return img


def _has_content(img, box):
    low, high = img.crop(box).convert("L").getextrema()
    return high > 10


def overwrite_blocks(old, new, t, fine):
    """[(box, whether new is there, mask of what's solid or None)] for the
    blocks that have something to write over, or to write. fine is the size of
    their small pixels."""
    (w, h), seconds = old.size, t * OVERWRITE_TIME
    columns, rows = overwrite_grid(w, h)
    blocks = []
    for (c, r), at in _overwrite_starts(columns, rows).items():
        box = (w * c // columns, h * r // rows, w * (c + 1) // columns, h * (r + 1) // rows)
        age = seconds - at
        if age <= 0 or not (_has_content(old, box) or _has_content(new, box)):
            continue
        size, mask = (box[2] - box[0], box[3] - box[1]), None
        grain = _crumbs(-(-size[0] // fine), -(-size[1] // fine), (c * 7 + r * 3) % 4)
        if age < LANDS:
            level = 256 * age / LANDS
            mask = grain.point(lambda v: 255 if v < level else 0)
        elif age < LANDS + STAYS:
            mask = Image.new("L", grain.size, 255)
        elif age < LANDS + STAYS + CRUMBLES:
            level = 256 * (age - LANDS - STAYS) / CRUMBLES
            mask = grain.point(lambda v: 255 if v >= level else 0)
        if mask and fine > 1:
            mask = mask.resize((grain.width * fine, grain.height * fine), Image.NEAREST)
        blocks.append((box, age >= LANDS, mask and mask.crop((0, 0, *size))))
    return blocks


def overwrite(img, old, new, t):
    """Solid blocks land wherever old or new has something, and crumble away
    in small pixels to leave new, as on an old terminal."""
    img.paste(new if t >= 1 else old)
    if t <= 0 or t >= 1:
        return
    for box, written, mask in overwrite_blocks(old, new, t, 1):
        if written:
            img.paste(new.crop(box), box)
        if mask:
            img.paste(1, box, mask.convert("1", dither=Image.Dither.NONE))


# ------------------------------------------------------------------ slime

def slime_scale(width, height):
    return min(height / 105, width / 130)


def slimy_ghost(seconds, gape):
    """A greedy one, as shapes like lizard()'s. 0, 0 is its middle."""
    wave = math.sin(seconds * 9)
    shapes = [("goo", [(0, 18, 34), (8 + 2 * wave, 42, 20), (20 + 5 * wave, 56, 7)])]
    for side in (-1, 1):
        x, y = side * (62 + 2 * wave), -8 - 5 * wave * side
        shapes += [("goo", [(side * 34, 12, 10), (side * 54, 8, 7.5), (x, y, 7)]),
                   *(("goo", [(x, y, 4), (x + side * a, y - b, 3)]) for a, b in ((-7, 13), (4, 14), (12, 7)))]
    shapes += [("goo", (-24, 10, 24, 22)), ("goo", (24, 10, 24, 22)), ("goo", (0, -14, 35, 33)), ("goo", (0, 14, 36, 26)),
               ("shine", [(-22, -32, 2.4), (-13, -39, 2.8)]), ("dark", (0, 13 + 4 * gape, 23 + 3 * gape, 5 + 17 * gape))]
    if gape > 0.25:
        shapes += [("tongue", (0, 19 + 11 * gape, 13, 7 * gape)),
                   *(("tooth", ((x - 3.4, y), (x + 3.4, y), (x, y + 7 * gape))) for x, y in ((-12, 9 - 11 * gape), (-4, 8.3 - 12.8 * gape), (4, 8.3 - 12.8 * gape), (12, 9 - 11 * gape)))]
    lift = 5 * max(0, gape - 0.3)
    for side in (-1, 1):
        shapes += [("dark", (side * 12, -24 - lift, 10.5, 11.5)), ("tooth", (side * 12, -24 - lift, 8.8, 9.8)), ("dark", (side * 10, -22 - lift, 3.4, 4.2)),
                   ("dark", [(side * 21, -40 - lift, 1.6), (side * 7, -36 - lift, 2.2)])]
    return shapes


def slime_splat(width, height, seconds):
    """Shapes of what has hit, in pixels around the middle."""
    grown = _part(seconds, SPLATS)
    if grown <= 0:
        return []
    rng, far = random.Random(7), math.hypot(width, height) / 2 * 1.25 * grown ** 0.7
    shapes = [(0, 0, far * 0.85, far * 0.85)]
    for n in range(17):
        a, long, thick = math.tau * (n + rng.uniform(-0.3, 0.3)) / 17, far * rng.uniform(0.95, 1.35), far * rng.uniform(0.07, 0.13)
        cos, sin = math.cos(a), math.sin(a)
        shapes += [[(cos * far * 0.7, sin * far * 0.7, thick * 1.5), (cos * long, sin * long, thick)],
                   (cos * long * 1.2, sin * long * 1.2, thick * 0.6, thick * 0.6)]
    return shapes


def slime_ooze(width, height, seconds):
    """(what's still covered: shapes in pixels, how far down it has run)."""
    part = _part(seconds, OOZES)
    run, rng = part ** 1.5, random.Random(21)
    top = height * (-0.16 + 1.36 * run)
    edge = [(width * n / 24, top + height * 0.035 * math.sin(n * 1.1 + 1) + height * 0.025 * math.sin(n * 2.7)) for n in range(25)]
    shapes = [(*edge, (width, height * 1.3 + top), (0, height * 1.3 + top))]
    gap = min(width, height * 1.6) * 0.085
    for n in range(int(width / gap) + 1):       # what's slower runs in streaks above it
        x, lag, thick = (n + rng.uniform(0.2, 0.8)) * gap, rng.random(), gap * rng.uniform(0.14, 0.34)
        long = height * (0.08 + 0.62 * lag ** 1.5) * math.sin(math.pi * min(1, run * 1.02) ** 0.8)
        if long > 1:
            shapes.append([(x, top + height * 0.08, thick * 1.5), (x, top - long * 0.5, thick * 0.7), (x, top - long, thick)])
    return shapes, top + height * 0.16


def slime_spots(width, height):
    """Ovals of light on it, for when it covers everything."""
    rng, size = random.Random(5), min(width, height)
    return [(width * rng.random(), height * rng.random(), size * r, size * r * 0.55) for r in [rng.uniform(0.02, 0.07) for _ in range(round(12 * max(width, height) / size))]]


def slime(img, old, new, t):
    """A greedy ghost flies around, sees us and comes right at us. Its slime
    covers everything, then runs off new."""
    seconds = t * SLIME_TIME
    covered = seconds >= SPLATS[1]
    img.paste(new if covered or t >= 1 else old)
    if t <= 0 or t >= 1:
        return
    (w, h), big = img.size, 4
    view = Image.new("L", (w * big, h * big), 128)
    on = ImageDraw.Draw(view)

    def blob(shapes, x, y, grow, color):
        for shape in shapes:
            _solid(on, shape, x * big, y * big, big, grow * big, color)
    x, y, size, tilt, gape = _between(HAUNTS, seconds)
    if seconds < SPLATS[1]:
        place = (x * w * big, y * h * big, size * slime_scale(w, h) * big)
        shapes = [(color, turned_shape(shape, tilt)) for color, shape in slimy_ghost(seconds, gape)]
        for color, shape in shapes:
            if color == "goo":
                _solid(on, shape, *place, 1.5 * big, 0)
        for color, shape in shapes:
            _solid(on, shape, *place, 0, 0 if color in ("dark", "shine") else 255, 0.35 * big)
        splat = slime_splat(w, h, seconds)
        blob(splat, w / 2, h / 2, 1.2, 0)
        blob(splat, w / 2, h / 2, 0, 255)
    else:
        ooze, run = slime_ooze(w, h, seconds)
        for shape in ooze[1:]:
            _solid(on, shape, 0, 0, big, 1.3 * big, 0)
        on.line([(a * big, b * big) for a, b in ooze[0][:-2]], fill=0, width=3 * big)
        blob(ooze, 0, 0, 0, 255)
        for a, b, r, q in slime_spots(w, h):
            _solid(on, (a, b + run, r, q), 0, 0, big, 0, 0)
            _solid(on, (a + 1.2, b + run + 1.2, r, q), 0, 0, big, 0, 255)
    _paste_tones(img, view)


# name: (function, seconds)
TRANSITIONS = {
    "scroll": (scroll, 2.0),
    "rain": (rain, RAIN_TIME + WIPE_TIME),
    "lightning": (lightning, STORM_TIME),
    "blossoms": (blossoms, BLOSSOM_TIME),
    "kunai": (kunai, KUNAI_TIME),
    "web": (web, WEB_TIME),
    "webbing": (webbing, WEBBING_TIME),
    "sand": (sand, SAND_TIME),
    "speed": (speed, SPEED_TIME),
    "beam": (beam, BEAM_TIME),
    "pullback": (pullback, PULLBACK_TIME),
    "inscription": (inscription, INSCRIPTION_TIME),
    "katana": (katana, KATANA_TIME),
    "trunk": (trunk, TRUNK_TIME),
    "montage": (montage, MONTAGE_TIME),
    "breath": (breath, BREATH_TIME),
    "gust": (gust, GUST_TIME),
    "overwrite": (overwrite, OVERWRITE_TIME),
    "slime": (slime, SLIME_TIME),
}

# When a module's `shout` appears, as a part of the transition. For any other,
# it's there with the first picture, before that.
SHOUT_AT = {"kunai": THROW[1]}
