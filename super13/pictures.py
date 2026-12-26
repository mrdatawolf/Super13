# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Artwork for screens, from SVG, PNG or JPEG files.

A picture called splash can have several files. For a 160x43 display, the
first of these that works is used:

    splash.160x43.png       made by hand for displays of exactly that size
    splash.svg              drawn at whatever size is needed
    splash.png, .jpg        scaled to fit
"""
import os
import re

from PIL import Image, ImageChops, ImageOps

from . import svg

EXTENSIONS = (".svg", ".png", ".jpg", ".jpeg")
SIZED = re.compile(r"\.(\d{1,5})x(\d{1,5})\.png$")
MAX_PIXELS = 4096 * 4096
THRESHOLD = 128         # at least this bright is lit
SVG_THRESHOLD = 96      # lower, as thin lines come out grey when drawn small


class PictureError(Exception):
    """What's wrong with a picture, worded to follow its file name."""


def find(folder, name):
    """The files for a picture, those for any size first."""
    paths = [os.path.join(folder, name + ext) for ext in EXTENSIONS]
    try:
        sized = sorted(f for f in os.listdir(folder)
                       if f.startswith(name + ".") and SIZED.fullmatch(f[len(name):]))
    except OSError:
        sized = []
    return [p for p in paths if os.path.exists(p)] + [os.path.join(folder, f) for f in sized]


def for_display(path, display):
    """The file made for this display size in place of path, or None."""
    stem = os.path.splitext(SIZED.sub(".png", path))[0]
    sized = f"{stem}.{display[0]}x{display[1]}.png"
    return sized if os.path.exists(sized) else None


def read(path, box):
    """The picture as a PIL image. SVGs are drawn to fit box; others come at
    their own size. Raises PictureError."""
    try:
        if path.lower().endswith(".svg"):
            with open(path, "rb") as f:
                return svg.render(f.read(svg.MAX_BYTES + 1), box)
        with Image.open(path, formats=("PNG", "JPEG")) as img:
            sized = SIZED.search(path)
            if sized and (img.width > int(sized[1]) or img.height > int(sized[2])):
                raise PictureError(f"is {img.width}x{img.height}, larger than its name says")
            if img.width * img.height > MAX_PIXELS:
                raise PictureError(f"is too large ({img.width}x{img.height})")
            img.load()
            return img.copy()
    except PictureError:
        raise
    except svg.SvgError as e:
        raise PictureError(str(e)) from None
    except Exception as e:  # Pillow raises many kinds for damaged files
        raise PictureError(f"can't be read: {e}") from None


def read_1bit(path, box):
    """The picture in black and white, no larger than box."""
    img = read(path, box)
    if img.mode == "1" and img.width <= box[0] and img.height <= box[1]:
        return img      # already prepared (super13 g13 convert): use it pixel for pixel
    level = SVG_THRESHOLD if path.lower().endswith(".svg") else THRESHOLD
    img = ImageOps.contain(_brightness(img), box, Image.LANCZOS)
    return img.point(lambda v: 255 if v >= level else 0).convert("1", dither=Image.Dither.NONE)


def _brightness(img):
    """How brightly to light each pixel. Strong colours count as bright: the
    usual grey of a pure red or blue is nearly black."""
    if img.mode in ("1", "L"):
        return img.convert("L")
    img = img.convert("RGBA")
    alpha = img.getchannel("A")
    r, g, b, _ = Image.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, 255)), img).split()
    bright = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return alpha if _is_dark(alpha, bright) else bright     # light up its shape


def _is_dark(alpha, bright):
    return alpha.getextrema()[0] == 0 and bright.getextrema()[1] < 64


def is_dark(img):
    """Whether img is all dark ink on a clear background, so it can't be seen
    on a black display as it is."""
    if img.mode in ("1", "L"):
        return False
    img = img.convert("RGBA")
    r, g, b, alpha = Image.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, 255)),
                                           img).split()[:3] + (img.getchannel("A"),)
    return _is_dark(alpha, ImageChops.lighter(ImageChops.lighter(r, g), b))
