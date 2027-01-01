# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""`super13 module check` and `super13 module preview`, for making modules."""
import os
import sys
import time
from types import SimpleNamespace

from PIL import Image, ImageDraw

from . import config, modules, pictures
from .displays import g13hid
from .openings import normalize
from .screens.base import SANS_BOLD, font_path, load_font
from .screens.nowplaying import NowPlayingScreen

G13 = (g13hid.WIDTH, g13hid.HEIGHT)
PHONE = (800, 360)          # a phone on its side, at a typical browser size
FPS = 25
AFTER = 2.0                 # seconds of the normal layout to include
GREY, WHITE = (70, 70, 70), (255, 255, 255)


def _scan(folder):
    if folder:
        if not os.path.isdir(folder):
            sys.exit(f"super13: no folder {folder}")
        return modules.scan_one(folder)
    settings, _ = config.load()
    return modules.scan(choices=settings["modules"])


# ---------------------------------------------------------------- check

def check(folder=None):
    """Print what was found. Returns 1 if anything is wrong."""
    found, problems = _scan(folder)
    notes, matches = [], {}
    for f in sorted(found, key=lambda f: f.label.lower()):
        e = f.entry
        print(f"{f.label}: matches {', '.join(repr(m) for m in _matches(e))}")
        for what, path in _pictures(e):
            if what == "panel" and e["series_card"] and f.depth > 1:
                continue    # always the lettered name
            print(f"    {what:10} {os.path.relpath(path, f.path) if path else '-'}")
        if e["series_card"]:
            print(f"    {'name':10} lettered after the first picture")
        print(f"    {'timing':10} {e['splash_seconds']:g} seconds each, "
              f"{e['transition'] or 'straight cut'}")
        if e["shout"]:
            print(f"    {'shout':10} {e['shout']}")
        if not e["splash"]:
            notes.append(f"{f.label}: has no pictures, so only the name is shown")
        for name in modules.PICTURES:
            files = [os.path.basename(p) for p in pictures.find(f.path, name)]
            made = f"{name}.{G13[0]}x{G13[1]}.png"
            if f"{name}.svg" in files and made not in files:
                notes.append(f"{f.label}: {name}.svg has no {made}; preview it to see if "
                             "the G13 needs one")
        for m in _matches(e):
            other = matches.setdefault(normalize(m), f.label)
            if other != f.label:
                notes.append(f"{f.label}: {m!r} is also in {other}; only one of them is used")
    for title, lines in (("Notes", notes), ("Problems", problems)):
        if lines:
            print(f"\n{title}:", *(f"  {line}" for line in lines), sep="\n")
    if not found and not problems:
        print("no modules found in:", *(f"  {r}" for r in modules.folders()), sep="\n")
    elif not problems:
        print(f"\n{len(found)} found, no problems")
    return 1 if problems else 0


def _matches(entry):
    return list(dict.fromkeys(
        m.strip() for m in (entry["match"], *entry["titles"].split(",")) if m.strip()))


def _pictures(entry):
    """(description, path) for each picture in the order it's shown."""
    if entry["intro"]:
        return [("first", entry["intro"]), ("then", entry["splash"]), ("panel", entry["logo"])]
    return [("first", entry["splash"]), ("panel", entry["logo"])]


# ---------------------------------------------------------------- preview

def preview(title, output, folder=None):
    ext = os.path.splitext(output)[1].lower()
    if ext not in (".png", ".gif"):
        sys.exit("super13: the output should end in .png or .gif")
    settings, _ = config.load()
    found, problems = _scan(folder)
    for p in problems:
        print(f"warning: {p}", file=sys.stderr)
    own = [] if folder else settings["nowplaying"]["eggs"]
    settings["nowplaying"]["eggs"] = own + [f.entry for f in found]

    frames, paused, egg = _play(settings, title)
    if egg is None:
        sys.exit(f"super13: no module matches {title!r}")
    match = egg["match"].strip()
    label = next((f.label for f in found if normalize(f.entry["match"]).strip() == match),
                 "the config")
    print(f"{title!r} uses {label}")
    if ext == ".gif":
        _save_gif(frames, output)
    else:
        entry = next(e for e in settings["nowplaying"]["eggs"]
                     if normalize(e["match"]).strip() == match)
        _sheet(frames, paused, entry).save(output)
    print(f"wrote {output}")
    return 0


def preview_pick():
    """Which decoy to preview. It's the same on every display, but a minute
    later there's another."""
    return int(time.time() // 60)


def _play(settings, title):
    """([(seconds, phase, image)], the paused image, the matching egg or None),
    as the G13 would show it."""
    state = {"player": "preview", "status": "Playing", "title": title, "file": "",
             "position": 0.0, "length": 3000.0, "pick": preview_pick()}
    media = SimpleNamespace(error=None, get=lambda now: ({**state, "position": now}, now))
    screen = NowPlayingScreen(settings, G13, SimpleNamespace(media=media))
    frames, end = [], None
    while end is None or len(frames) < end:
        now = len(frames) / FPS
        img = screen.render(now)
        frames.append((now, screen.phase, img))
        if end is None and screen.phase == "normal":
            end = len(frames) + AFTER * FPS
    state["status"] = "Paused"
    return frames, screen.render(len(frames) / FPS), screen._egg


def _moments(frames):
    """(caption, image) for each still, and three from each movement."""
    runs = []
    for frame in frames:
        if not runs or runs[-1][-1][1] != frame[1]:
            runs.append([])
        runs[-1].append(frame)
    for run in runs:
        start, phase, _ = run[0]
        if phase == "moving":
            for part in (0.25, 0.5, 0.75):
                now, _, img = run[int(part * len(run))]
                yield f"{now:.1f}s  moving", img
        elif phase == "still":
            yield f"{start:.1f}s  for {len(run) / FPS:.1f}s", run[0][2]
        else:
            yield f"{start:.1f}s  playing", run[0][2]


def _sheet(frames, paused, entry):
    font = load_font(font_path(SANS_BOLD, "*Sans*Bold.ttf"), 16)
    cells = [*_moments(frames), ("paused", paused)]
    w, h, gap, line = G13[0] * 3, G13[1] * 3, 12, 24
    art = [(what, path) for what, path in _pictures(entry)
           if path and not (what == "panel" and entry["series_card"])]  # that's lettered
    aw = (2 * w + gap - gap * (len(art) - 1)) // max(1, len(art))
    ah = aw * PHONE[1] // PHONE[0]
    rows = (len(cells) + 1) // 2
    top = line + gap
    middle = top + rows * (h + line + gap)
    sheet = Image.new("RGB", (2 * w + 3 * gap, middle + (2 * line + ah + 2 * gap if art else 0)),
                      GREY)
    d = ImageDraw.Draw(sheet)
    d.text((gap, gap), f"G13 ({G13[0]}x{G13[1]})", font=font, fill=WHITE)
    for i, (caption, img) in enumerate(cells):
        x, y = gap + i % 2 * (w + gap), top + i // 2 * (h + line + gap)
        d.text((x, y), caption, font=font, fill=WHITE)
        sheet.paste(img.convert("RGB").resize((w, h), Image.NEAREST), (x, y + line))
    if art:
        d.text((gap, middle), f"Artwork on a phone ({PHONE[0]}x{PHONE[1]}, shown smaller)",
               font=font, fill=WHITE)
    for i, (what, path) in enumerate(art):
        x, y = gap + i * (aw + gap), middle + line
        d.text((x, y), f"{what}: {os.path.basename(path)}", font=font, fill=WHITE)
        sheet.paste(_on_phone(path).resize((aw, ah), Image.LANCZOS), (x, y + line))
    return sheet


def _on_phone(path):
    phone = Image.new("RGB", PHONE)
    path = os.path.expanduser(path)
    try:
        img = pictures.read(pictures.for_display(path, PHONE) or path, PHONE).convert("RGBA")
    except pictures.PictureError as e:
        print(f"warning: {path} {e}", file=sys.stderr)
        return phone
    scale = min(PHONE[0] / img.width, PHONE[1] / img.height)
    img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                     Image.LANCZOS)
    phone.paste(img, ((PHONE[0] - img.width) // 2, (PHONE[1] - img.height) // 2), img)
    return phone


def _save_gif(frames, output, once=False):
    # Join repeats into one longer frame, which keeps the file small.
    images, durations = [], []
    for _, _, img in frames:
        if images and images[-1].tobytes() == img.tobytes():
            durations[-1] += 1000 // FPS
        else:
            images.append(img)
            durations.append(1000 // FPS)
    big = [i.convert("L").resize((G13[0] * 4, G13[1] * 4), Image.NEAREST) for i in images]
    big[0].save(output, "GIF", save_all=True, append_images=big[1:], duration=durations,
                **({} if once else {"loop": 0}))
