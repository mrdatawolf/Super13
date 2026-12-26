# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Command-line interface to the Logitech G13 LCD, with test patterns for
tracking down display problems.

Examples:
  super13 g13 info                       device, driver and backlight details
  super13 g13 pattern --list             list test patterns
  super13 g13 pattern checker            draw once and leave it (no rewrites)
  super13 g13 pattern hlines --rate 10   rewrite the same frame 10x/second
  super13 g13 scan                       move a single line down the screen
  super13 g13 stress --rate 30           alternate two frames as fast as asked
  super13 g13 text "Hello\\nworld"
  super13 g13 image picture.png
  super13 g13 clear
  super13 g13 convert logo.jpg ~/.config/super13/eggs/x-logo.png --size logo --preview
  sudo super13 g13 backlight 255 0 0     backlight red
  sudo super13 g13 backlight --brightness 60
  sudo super13 g13 backlight --cycle     red, green, blue, white, off, then restore
"""
import argparse
import glob
import os
import platform
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .control import request
from .displays import g13hid as g13lcd
from .displays.g13hid import HEIGHT, WIDTH
from .screens.base import CONDENSED_BLACK

FONT_CANDIDATES = [
    "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/google-noto/NotoSansMono-Bold.ttf",
    "/usr/share/fonts/liberation-mono/LiberationMono-Bold.ttf",
]


# ---------------------------------------------------------------- patterns

def _from_func(f):
    img = g13lcd.new_image()
    px = img.load()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if f(x, y):
                px[x, y] = 1
    return img


PATTERNS = {
    "blank":    ("all pixels off", lambda x, y: False),
    "fill":     ("all pixels on", lambda x, y: True),
    "border":   ("1-pixel frame around the edge",
                 lambda x, y: x in (0, WIDTH - 1) or y in (0, HEIGHT - 1)),
    "checker":  ("1-pixel checkerboard", lambda x, y: (x + y) % 2 == 0),
    "checker4": ("4-pixel checkerboard", lambda x, y: (x // 4 + y // 4) % 2 == 0),
    "hlines":   ("every other row on", lambda x, y: y % 2 == 0),
    "vlines":   ("every other column on", lambda x, y: x % 2 == 0),
    "pages":    ("alternate 8-row bands (tests the byte packing)",
                 lambda x, y: (y // 8) % 2 == 0),
    "grid8":    ("lines every 8 pixels", lambda x, y: x % 8 == 0 or y % 8 == 0),
    "diagonal": ("diagonal stripes", lambda x, y: (x + y) % 6 < 2),
    "halves":   ("left half on, right half off", lambda x, y: x < WIDTH // 2),
}


def pattern_image(name, invert=False):
    img = _from_func(PATTERNS[name][1])
    return ImageOps.invert(img.convert("L")).convert("1") if invert else img


# ---------------------------------------------------------------- helpers

def warn_if_lcd_in_use():
    """Warn when a service is drawing on the LCD."""
    services = []
    if request("status"):
        services.append("super13")
    for unit in ("g13-display", "g13-clock"):  # the programs super13 replaces
        try:
            r = subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit],
                               stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            break
        if r.returncode == 0:
            services.append(unit)
    for name in services:
        print(f"warning: {name} is running and may overwrite the LCD.\n"
              f"         Stop it with: systemctl --user stop {name}", file=sys.stderr)


def open_lcd(args):
    warn_if_lcd_in_use()
    try:
        lcd = g13lcd.LCD(args.device)
    except (FileNotFoundError, PermissionError) as e:
        sys.exit(f"super13 g13: {e}")
    print(f"using {lcd.path}", file=sys.stderr)
    return lcd


def find_font(path=None):
    if path:
        return path
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    hits = glob.glob("/usr/share/fonts/**/*Mono*Bold*.ttf", recursive=True)
    return hits[0] if hits else None


def load_font(path, size):
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)


def hold(lcd, img, rate, duration):
    """Show img once (rate 0) or rewrite it rate times a second.

    With no duration, waits for Ctrl-C. Prints write timing on exit.
    """
    frame = g13lcd.pack(img)
    times = [lcd.write_frame(frame)]
    if rate <= 0 and duration is None:
        print("frame written; Ctrl-C to exit (image stays on the LCD)", file=sys.stderr)
    end = None if duration is None else time.monotonic() + duration
    period = 1.0 / rate if rate > 0 else None
    errors = 0
    try:
        next_t = time.monotonic()
        while end is None or time.monotonic() < end:
            if period is None:
                time.sleep(0.2)
                continue
            next_t += period
            delay = next_t - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            try:
                times.append(lcd.write_frame(frame))
            except OSError as e:
                errors += 1
                print(f"write failed: {e}", file=sys.stderr)
    except KeyboardInterrupt:
        pass
    report_times(times, errors)


def report_times(times, errors=0):
    if len(times) < 2 and not errors:
        return
    ms = sorted(t * 1000 for t in times)
    print(f"frames: {len(ms)}  errors: {errors}  write ms: "
          f"min {ms[0]:.2f}  median {ms[len(ms) // 2]:.2f}  max {ms[-1]:.2f}", file=sys.stderr)


# ---------------------------------------------------------------- commands

def cmd_info(args):
    print(f"kernel:  {platform.release()}")
    path = args.device or g13lcd.find_device()
    if not path:
        print("device:  no G13 found")
        return 1
    node = f"/sys/class/hidraw/{os.path.basename(path)}/device"
    try:
        with open(f"{node}/uevent") as f:
            ue = dict(line.strip().split("=", 1) for line in f if "=" in line)
    except OSError:
        ue = {}
    print(f"device:  {path}  ({ue.get('HID_NAME', '?')}, driver {ue.get('DRIVER', '?')})")
    print(f"access:  write {'ok' if os.access(path, os.W_OK) else 'DENIED'}")
    for led in sorted(glob.glob("/sys/class/leds/g13:*")):
        def rd(n):
            try:
                with open(f"{led}/{n}") as f:
                    return f.read().strip()
            except OSError:
                return None
        extra = ""
        if rd("multi_intensity"):
            extra = f"  rgb {rd('multi_intensity')}"
        rw = "rw" if os.access(f"{led}/brightness", os.W_OK) else "ro"
        print(f"led:     {os.path.basename(led):28} {rd('brightness')}/{rd('max_brightness')}{extra}  [{rw}]")
    warn_if_lcd_in_use()
    return 0


def cmd_pattern(args):
    if args.list or not args.name:
        for name, (desc, _) in PATTERNS.items():
            print(f"  {name:9} {desc}")
        return 0
    if args.name not in PATTERNS:
        sys.exit(f"super13 g13: unknown pattern {args.name!r} (see: super13 g13 pattern --list)")
    with open_lcd(args) as lcd:
        hold(lcd, pattern_image(args.name, args.invert), args.rate, args.duration)
    return 0


def cmd_clear(args):
    with open_lcd(args) as lcd:
        lcd.show(g13lcd.new_image(1 if args.fill else 0))
    return 0


def cmd_scan(args):
    """Move a single row (or column) across the screen."""
    n = HEIGHT if args.axis == "row" else WIDTH
    times = []
    with open_lcd(args) as lcd:
        try:
            for _ in range(args.loops):
                for i in range(n):
                    img = g13lcd.new_image()
                    d = ImageDraw.Draw(img)
                    if args.axis == "row":
                        d.line([(0, i), (WIDTH - 1, i)], fill=1)
                    else:
                        d.line([(i, 0), (i, HEIGHT - 1)], fill=1)
                    print(f"\r{args.axis} {i:3}", end="", file=sys.stderr, flush=True)
                    times.append(lcd.show(img))
                    time.sleep(args.delay)
        except KeyboardInterrupt:
            pass
        print(file=sys.stderr)
    report_times(times)
    return 0


def cmd_stress(args):
    """Alternate a pattern and its inverse to test sustained write speed."""
    a = g13lcd.pack(pattern_image(args.pattern))
    b = g13lcd.pack(pattern_image(args.pattern, invert=True))
    period = 1.0 / args.rate if args.rate > 0 else 0
    times, errors = [], 0
    with open_lcd(args) as lcd:
        end = time.monotonic() + args.duration
        next_t = time.monotonic()
        i = 0
        try:
            while time.monotonic() < end:
                try:
                    times.append(lcd.write_frame(a if i % 2 == 0 else b))
                except OSError as e:
                    errors += 1
                    print(f"write failed: {e}", file=sys.stderr)
                i += 1
                if period:
                    next_t += period
                    delay = next_t - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
        except KeyboardInterrupt:
            pass
        elapsed = args.duration - max(0.0, end - time.monotonic())
        lcd.show(g13lcd.new_image())
    print(f"achieved {len(times) / elapsed:.1f} frames/s (asked {args.rate or 'max'})", file=sys.stderr)
    report_times(times, errors)
    return 0


def cmd_text(args):
    text = args.text.replace("\\n", "\n")
    font_path = find_font(args.font)
    img = g13lcd.new_image()
    d = ImageDraw.Draw(img)
    if args.size:
        font = load_font(font_path, args.size)
    else:  # largest size that fits
        for size in range(40, 5, -1):
            font = load_font(font_path, size)
            l, t, r, b = d.multiline_textbbox((0, 0), text, font=font, spacing=1)
            if r - l <= WIDTH - 2 and b - t <= HEIGHT - 2:
                break
    l, t, r, b = d.multiline_textbbox((0, 0), text, font=font, spacing=1)
    x = (WIDTH - (r - l)) // 2 - l
    y = (HEIGHT - (b - t)) // 2 - t
    d.multiline_text((x, y), text, font=font, fill=1, spacing=1, align="center")
    if args.invert:
        img = ImageOps.invert(img.convert("L")).convert("1")
    with open_lcd(args) as lcd:
        hold(lcd, img, args.rate, args.duration)
    return 0


def cmd_image(args):
    src = Image.open(args.file).convert("L")
    src = ImageOps.contain(src, (WIDTH, HEIGHT))
    canvas = Image.new("L", (WIDTH, HEIGHT), 0)
    canvas.paste(src, ((WIDTH - src.width) // 2, (HEIGHT - src.height) // 2))
    if args.invert:
        canvas = ImageOps.invert(canvas)
    if args.threshold is not None:
        img = canvas.point(lambda v: 255 if v >= args.threshold else 0).convert("1", dither=Image.Dither.NONE)
    else:
        img = canvas.convert("1")  # Floyd-Steinberg dithering
    with open_lcd(args) as lcd:
        hold(lcd, img, args.rate, args.duration)
    return 0


BACKLIGHT = "/sys/class/leds/g13:rgb:kbd_backlight"
CYCLE = [("red", (255, 0, 0)), ("green", (0, 255, 0)), ("blue", (0, 0, 255)),
         ("white", (255, 255, 255)), ("off", (0, 0, 0))]


def _bl_read(name):
    with open(f"{BACKLIGHT}/{name}") as f:
        return f.read().strip()


def _bl_set(rgb=None, brightness=None):
    try:
        if rgb is not None:
            with open(f"{BACKLIGHT}/multi_intensity", "w") as f:
                f.write(" ".join(str(int(c)) for c in rgb))
        if brightness is not None:
            with open(f"{BACKLIGHT}/brightness", "w") as f:
                f.write(str(int(brightness)))
    except PermissionError:
        sys.exit("super13 g13: no permission to change the backlight; run with sudo:\n"
                 f"  sudo {os.path.realpath(sys.argv[0])} {' '.join(sys.argv[1:])}")


def cmd_backlight(args):
    if not os.path.isdir(BACKLIGHT):
        sys.exit(f"super13 g13: {BACKLIGHT} not found (is hid_lg_g15 loaded?)")
    if args.cycle:
        saved = (_bl_read("multi_intensity").split(), _bl_read("brightness"))
        try:
            for name, rgb in CYCLE:
                print(f"{name:6} rgb {rgb[0]:3} {rgb[1]:3} {rgb[2]:3} for {args.hold:g}s", file=sys.stderr)
                _bl_set(rgb, args.brightness if args.brightness is not None else 255)
                time.sleep(args.hold)
        except KeyboardInterrupt:
            pass
        finally:
            _bl_set(saved[0], saved[1])
            print(f"restored rgb {' '.join(saved[0])}, brightness {saved[1]}", file=sys.stderr)
        return 0
    if args.off:
        _bl_set(brightness=0)
    elif args.rgb or args.brightness is not None:
        _bl_set(args.rgb, args.brightness)
    print(f"rgb {_bl_read('multi_intensity')}  brightness "
          f"{_bl_read('brightness')}/{_bl_read('max_brightness')}")
    return 0


SIZES = {"splash": (WIDTH, HEIGHT), "logo": (53, HEIGHT)}


def cmd_convert(args):
    """Turn any image into a 1-bit PNG sized for the LCD (logo or splash)."""
    src = Image.open(args.input).convert("L")
    if args.invert:
        src = ImageOps.invert(src)
    if args.crop:
        pieces = []
        for spec in args.crop:
            try:
                x, y, w, h = (int(v) for v in spec.split(","))
            except ValueError:
                sys.exit("super13 g13: --crop wants X,Y,W,H, e.g. 170,263,343,99")
            pieces.append(src.crop((x, y, x + w, y + h)))
        if len(pieces) == 1:
            src = pieces[0]
        else:  # several crops: stack them top to bottom, centred
            gap = args.gap
            sw = max(p.width for p in pieces)
            sh = sum(p.height for p in pieces) + gap * (len(pieces) - 1)
            src = Image.new("L", (sw, sh), 0)
            y = 0
            for piece in pieces:
                src.paste(piece, ((sw - piece.width) // 2, y))
                y += piece.height + gap
    elif not args.no_trim:
        # Trim dark margins: keep the box around pixels at least trim-level bright.
        box = src.point(lambda v: 255 if v >= args.trim_level else 0).getbbox()
        if box:
            src = src.crop(box)
    if args.size in SIZES:
        size = SIZES[args.size]
    else:
        try:
            size = tuple(int(v) for v in args.size.lower().split("x"))
            assert len(size) == 2
        except (ValueError, AssertionError):
            sys.exit("super13 g13: --size wants logo, splash or WIDTHxHEIGHT")
    img = ImageOps.contain(src, size, Image.LANCZOS)
    if args.dither:
        img = img.convert("1")
    else:
        img = img.point(lambda v: 255 if v >= args.threshold else 0).convert("1", dither=Image.Dither.NONE)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    img.save(args.output)
    print(f"wrote {args.output} ({img.width}x{img.height})")
    if args.preview:
        px = img.load()
        for y in range(img.height):
            print("".join("#" if px[x, y] else "." for x in range(img.width)))
    return 0


def cmd_lettering(args):
    """Make a logo or splash image from text, as large as fits."""
    text = args.text.replace("\\n", "\n")
    path = args.font or next((p for p in CONDENSED_BLACK if os.path.exists(p)), None) \
        or find_font()
    if args.size in SIZES:
        box = SIZES[args.size]
    else:
        try:
            box = tuple(int(v) for v in args.size.lower().split("x"))
            assert len(box) == 2
        except (ValueError, AssertionError):
            sys.exit("super13 g13: --size wants logo, splash or WIDTHxHEIGHT")
    box = (box[0] - 2 * args.margin, box[1] - 2 * args.margin)
    probe = ImageDraw.Draw(Image.new("1", (1, 1)))
    for size in range(80, 5, -1):
        font = load_font(path, size)
        l, t, r, b = (round(v) for v in probe.multiline_textbbox(
            (0, 0), text, font=font, spacing=args.spacing, align="center"))
        if r - l <= box[0] and b - t <= box[1]:
            break
    img = Image.new("1", (r - l, b - t), 0)
    ImageDraw.Draw(img).multiline_text((-l, -t), text, font=font, fill=1,
                                       spacing=args.spacing, align="center")
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    img.save(args.output)
    print(f"wrote {args.output} ({img.width}x{img.height}, {os.path.basename(path or 'default')} {size}px)")
    if args.preview:
        px = img.load()
        for y in range(img.height):
            print("".join("#" if px[x, y] else "." for x in range(img.width)))
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(prog="super13 g13", description="Logitech G13 LCD tool",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("--device", help="hidraw path (default: auto-detect)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_hold_opts(p):
        p.add_argument("--rate", type=float, default=0,
                       help="rewrite the frame this many times a second (default 0: write once)")
        p.add_argument("--duration", type=float, help="seconds to run (default: until Ctrl-C)")
        p.add_argument("--invert", action="store_true", help="swap on and off pixels")

    p = sub.add_parser("info", help="show device, driver and backlight details")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("pattern", help="draw a test pattern")
    p.add_argument("name", nargs="?", help="pattern name")
    p.add_argument("--list", action="store_true", help="list patterns")
    add_hold_opts(p)
    p.set_defaults(func=cmd_pattern)

    p = sub.add_parser("clear", help="turn all pixels off")
    p.add_argument("--fill", action="store_true", help="turn all pixels on instead")
    p.set_defaults(func=cmd_clear)

    p = sub.add_parser("scan", help="move a single line across the screen")
    p.add_argument("--axis", choices=["row", "col"], default="row")
    p.add_argument("--delay", type=float, default=0.3, help="seconds per step (default 0.3)")
    p.add_argument("--loops", type=int, default=1)
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("stress", help="alternate a pattern and its inverse quickly")
    p.add_argument("--pattern", default="checker", choices=PATTERNS)
    p.add_argument("--rate", type=float, default=30, help="frames per second, 0 = as fast as possible")
    p.add_argument("--duration", type=float, default=5)
    p.set_defaults(func=cmd_stress)

    p = sub.add_parser("text", help="show text (use \\n for a new line)")
    p.add_argument("text")
    p.add_argument("--size", type=int, help="font size (default: largest that fits)")
    p.add_argument("--font", help="path to a .ttf font")
    add_hold_opts(p)
    p.set_defaults(func=cmd_text)

    p = sub.add_parser("image", help="show an image file, scaled to fit")
    p.add_argument("file")
    p.add_argument("--threshold", type=int, metavar="0-255",
                   help="hard black/white cut-off instead of dithering")
    add_hold_opts(p)
    p.set_defaults(func=cmd_image)

    p = sub.add_parser("convert", help="make a 1-bit logo or splash image from any picture")
    p.add_argument("input")
    p.add_argument("output", help="PNG to write, e.g. ~/.config/super13/eggs/name-logo.png")
    p.add_argument("--size", default="logo",
                   help="logo (53x43), splash (160x43) or WIDTHxHEIGHT (default logo); "
                        "the picture is scaled to fit, keeping its shape")
    p.add_argument("--crop", metavar="X,Y,W,H", action="append",
                   help="use only this part of the picture; give it more than once "
                        "to stack the parts top to bottom (e.g. two words of a logo)")
    p.add_argument("--gap", type=int, default=2,
                   help="pixels between stacked crops, before scaling (default 2)")
    p.add_argument("--trim-level", type=int, default=200, metavar="0-255",
                   help="without --crop, trim margins darker than this (default 200)")
    p.add_argument("--no-trim", action="store_true", help="keep the whole picture")
    p.add_argument("--threshold", type=int, default=90, metavar="0-255",
                   help="pixels at least this bright are lit (default 90)")
    p.add_argument("--dither", action="store_true", help="dither instead of a hard threshold")
    p.add_argument("--invert", action="store_true", help="for dark artwork on a light background")
    p.add_argument("--preview", action="store_true", help="print the result in the terminal")
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("lettering", help="make a logo or splash image from text")
    p.add_argument("text", help="the text; use \\n for a new line")
    p.add_argument("output", help="PNG to write")
    p.add_argument("--size", default="logo", help="logo (53x43), splash (160x43) or WIDTHxHEIGHT")
    p.add_argument("--font", help="path to a .ttf font (default: a condensed black sans)")
    p.add_argument("--margin", type=int, default=1, help="pixels of space around the text")
    p.add_argument("--spacing", type=int, default=0, help="extra pixels between lines")
    p.add_argument("--preview", action="store_true", help="print the result in the terminal")
    p.set_defaults(func=cmd_lettering)

    p = sub.add_parser("backlight", help="show or set the RGB backlight (needs sudo for now)")
    p.add_argument("rgb", nargs="*", type=int, metavar="R G B",
                   help="colour, each 0-255 (e.g. 255 0 0 for red)")
    p.add_argument("--brightness", type=int, metavar="0-255", help="overall brightness")
    p.add_argument("--off", action="store_true", help="brightness 0")
    p.add_argument("--cycle", action="store_true",
                   help="step through red, green, blue, white, off, then restore")
    p.add_argument("--hold", type=float, default=5, help="seconds per --cycle step (default 5)")
    p.set_defaults(func=cmd_backlight)

    args = ap.parse_args(argv)
    if args.cmd == "backlight" and args.rgb and len(args.rgb) != 3:
        ap.error("backlight colour needs exactly three numbers: R G B")
    return args.func(args) or 0

