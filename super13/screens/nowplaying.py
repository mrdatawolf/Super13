# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Now-playing screen: the media player's current track.

Layout: title (scrolls when too long) with a small clock in
the corner, play/pause icon with elapsed / total and remaining time, and a
progress bar.
"""
import os
import re
import sys
from datetime import datetime

from PIL import Image, ImageDraw

from .. import pictures
from ..sources.media import POLL_TIME
from .base import MONO_BOLD, SANS_BOLD, Screen, clock_text, font_path, lettering, load_font
from .transitions import TRANSITIONS

SCROLL_GAP = 30       # pixels between the end of the title and its repeat
SCROLL_SPEED = 16     # pixels per second
SCROLL_PAUSE = 2.0    # seconds to hold the start of the title before scrolling
TRANSITION_LEAD = 2.0 # a transition starts this long before splash_seconds is up
SLIDE_TIME = 1.6      # seconds for the last card to shrink into the left panel


def fmt_time(sec):
    if sec is None:
        return "--:--"
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def load_egg_image(path, box, what, display):
    """Load an easter-egg image, scaled to fit box, as 1-bit. None on failure.
    A file made for this display's size is used if there is one."""
    if not path:
        return None
    path = os.path.expanduser(path)
    made_for_this = pictures.for_display(path, display)
    for p in dict.fromkeys((made_for_this, path)):
        if p:
            try:
                return pictures.read_1bit(p, box)
            except pictures.PictureError as e:
                print(f"nowplaying: {what} {p} {e}", file=sys.stderr, flush=True)
    return None


def normalize(text):
    """Lower case, with every run of punctuation or spaces as one space, padded
    so whole-word tests are a simple substring check:
    "Star.Wars_Episode-IV" -> " star wars episode iv "."""
    return " " + " ".join(re.split(r"[\W_]+", text.lower())).strip() + " "


def match_pattern(match):
    """Regex for match as whole words, allowing any punctuation between them."""
    words = normalize(match).split()
    return re.compile(r"(?<![^\W_])" + r"[\W_]+".join(map(re.escape, words)) + r"(?![^\W_])",
                      re.IGNORECASE)


def strip_word(title, pattern):
    """Remove the matched words from title and tidy what's left: the logo
    already says it. Returns the original title if nothing useful remains."""
    rest = pattern.sub(" ", title)
    rest = re.sub(r"\s+", " ", rest).strip(" -_.:|")
    return rest or title


# Where the name ends and episode numbers or file details begin.
DETAILS = re.compile(r"\b(s\d{1,2}[ ._-]*e\d{1,3}|season[ ._]\d+|\d{3,4}p|4k|uhd|blu-?ray|web-?dl"
                     r"|webrip|dvdrip|remux)\b.*", re.IGNORECASE)
EPISODE = re.compile(r"^episode[ ._]+([ivx]+|\d+)\b[\W_]*(?=\w)", re.IGNORECASE)
MAX_NAME = 40


def series_name(title, pattern):
    """What's left of title without the franchise, for lettering:
    "Star Wars: Andor S01E02" -> "Andor". None if there's no usable name."""
    def tidy(text):
        return re.sub(r"[\s_]+", " ", text).strip(" -_.:|,")

    name = DETAILS.sub("", pattern.sub(" ", title))
    name = tidy(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name))
    # A release year isn't part of the name, but the 2049 in Blade Runner is.
    name = re.sub(r"(?<!\d)(19|20)\d\d$",
                  lambda m: "" if int(m[0]) <= datetime.now().year + 1 else m[0], name)
    name = EPISODE.sub("", tidy(name))
    return name if name and len(name) <= MAX_NAME else None


def draw_icon(d, x, y, status):
    """8x8 play / pause / stop icon with its top-left at (x, y)."""
    if status == "Playing":
        d.polygon([(x, y), (x, y + 8), (x + 6, y + 4)], fill=1)
    elif status == "Paused":
        d.rectangle([x, y, x + 2, y + 8], fill=1)
        d.rectangle([x + 5, y, x + 7, y + 8], fill=1)
    else:
        d.rectangle([x, y, x + 7, y + 7], fill=1)


class NowPlayingScreen(Screen):
    name = "nowplaying"

    def __init__(self, settings, size, sources):
        super().__init__(settings, size, sources)
        c = settings["nowplaying"]
        self.show_clock = c["show_clock"]
        self.show_paused = c["show_paused"]
        self.twelve = settings["clock"]["twelve_hour"]
        self.title_font = load_font(font_path(SANS_BOLD, "*Sans*Bold.ttf"), 13)
        mono = font_path(MONO_BOLD, "*Mono*Bold*.ttf")
        self.time_font = load_font(mono, 11)
        self.big_font = load_font(mono, 22)
        self.small_font = load_font(mono, 9)
        self.eggs = []
        for e in c["eggs"]:
            if e["transition"] and e["transition"] not in TRANSITIONS:
                print(f"nowplaying: {e['match']}: unknown transition {e['transition']!r} "
                      f"(choose from: {', '.join(TRANSITIONS)})", file=sys.stderr, flush=True)
            pw = max(8, min(self.width - 60, e["panel_width"]))
            self.eggs.append({
                "match": normalize(e["match"]),
                "pattern": match_pattern(e["match"]),
                "titles": sorted(((normalize(t), t.strip()) for t in e["titles"].split(",")
                                  if normalize(t).strip()), key=lambda t: -len(t[0])),
                "series_card": e["series_card"],
                "transition": TRANSITIONS.get(e["transition"]),
                "intro": load_egg_image(e["intro"], (self.width, self.height), "intro", size),
                "logo": load_egg_image(e["logo"], (pw, self.height), "logo", size),
                "splash": load_egg_image(e["splash"], (self.width, self.height), "splash", size),
                "splash_seconds": max(0.0, e["splash_seconds"]),
                "panel_width": pw,
            })
        self.state = None
        self._polled_at = 0.0
        self._track = None          # (title, file) of the track last drawn
        self._egg = None            # easter egg matching that track
        self._title_start = 0.0
        self._playing_id = None     # what the cards were last shown for
        self._cards = []            # (until, image): full-screen pictures to show
        self._next_card = None      # when the current card ends
        self._animating = False
        self._scrolling = False

    def _poll(self, now):
        self.state, self._polled_at = self.sources.media.get(now)

    def wants_focus(self, now):
        self._poll(now)
        st = self.state
        return bool(st) and (st["status"] == "Playing"
                             or (self.show_paused and st["status"] == "Paused"))

    def next_update(self, now):
        if self._animating:
            return 0.0  # as fast as the display allows
        if self._scrolling:
            return 1.0 / SCROLL_SPEED  # one pixel step
        if self._next_card is not None:
            return min(POLL_TIME, max(0.0, self._next_card - now))
        return min(POLL_TIME, super().next_update(now))

    @property
    def phase(self):
        """What the last render showed: "moving" (between pictures), "still"
        (a full-screen picture with more to come) or "normal"."""
        return "moving" if self._animating else "normal" if self._next_card is None else "still"

    def _icon_spot(self, img):
        """Leftmost x where a 10x11 icon fits in the top rows without covering
        anything (x = 0 if there's no free spot)."""
        px = img.load()
        lit = [any(px[x, y] for y in range(11)) for x in range(self.width)]
        run = 0
        for x, on in enumerate(lit):
            run = 0 if on else run + 1
            if run == 12:  # 10 for the icon plus a pixel of space each side
                return x - 10
        return 0

    def _find_egg(self, st):
        # First match in config order wins, so list specific shows (Ahsoka)
        # before the franchise they belong to (Star Wars).
        text = normalize(f"{st['title']} {st['file']}")
        for e in self.eggs:
            listed = next((name for key, name in e["titles"] if key in text), None)
            if listed or e["match"] in text:
                return self._with_series(e, st, listed)
        return None

    def _with_series(self, egg, st, listed):
        """egg, with the show's name lettered for this track if it asks for it."""
        if not egg["series_card"]:
            return egg
        name = listed or series_name(st["title"], egg["pattern"])
        if not name:
            return egg
        name = name.upper()
        return {**egg,
                "card": lettering(name, (self.width - 4, self.height - 4)),
                "logo": lettering(name, (egg["panel_width"] - 2, self.height - 4)),
                "pattern": match_pattern(name)}

    def _start_cards(self, egg, now):
        self._cards = []
        pictures = [egg[k] for k in ("intro", "splash", "card") if egg and egg.get(k)]
        for i, picture in enumerate(pictures):
            now += egg["splash_seconds"]
            if egg["transition"] and i + 1 < len(pictures):
                # The change is on this card's time, so the next one still
                # gets all of its own.
                now += egg["transition"][1] - min(TRANSITION_LEAD, egg["splash_seconds"])
            full = self.new_image()
            full.paste(picture, ((self.width - picture.width) // 2,
                                 (self.height - picture.height) // 2))
            self._cards.append((now, full))

    def render(self, now):
        self._poll(now)
        self._scrolling = self._animating = False
        self._next_card = None
        img = self.new_image()
        d = ImageDraw.Draw(img)
        st = self.state
        if st is None:
            self._track = self._playing_id = None
            self._idle(d)
            return img

        # A new track: restart the title scroll, look for an easter egg, and
        # start its splash.
        track = (st["title"], st["file"])
        if track != self._track:
            self._track, self._title_start = track, now
            self._egg = self._find_egg(st)
            # Players may correct the title just after opening a file: don't
            # start the cards again for that.
            playing_id = (st["file"] or st["title"], self._egg and self._egg["match"])
            if playing_id != self._playing_id:
                self._playing_id = playing_id
                self._start_cards(self._egg, now)
        egg = self._egg

        card = next((i for i, c in enumerate(self._cards) if now < c[0]), None)
        if st["status"] == "Paused" and egg and egg["splash"]:
            card, splash = None, egg["splash"]
        else:
            splash = None if card is None else self._cards[card][1]
        if card is not None:
            self._next_card = self._cards[card][0]
            if egg["transition"] and card + 1 < len(self._cards):
                draw, length = egg["transition"]
                t = 1 - (self._next_card - now) / length
                if t >= 0:
                    self._animating = True
                    draw(img, splash, self._cards[card + 1][1], t)
                    self._title_start = max(self._title_start, now)
                    return img
                self._next_card -= length
        if splash:
            img.paste(splash, ((self.width - splash.width) // 2, (self.height - splash.height) // 2))
            if st["status"] == "Paused":
                x = self._icon_spot(img)
                d.rectangle([x, 0, x + 9, 10], fill=0)
                draw_icon(d, x + 1, 1, "Paused")
            # Restart the title scroll when the splash ends.
            self._title_start = max(self._title_start, now)
            return img

        # Advance the position smoothly between polls while playing.
        pos = st["position"]
        if pos is not None and st["status"] == "Playing":
            pos += now - self._polled_at

        x0, title = 0, st["title"]
        if egg and egg["logo"]:
            logo, pw = egg["logo"], egg["panel_width"]
            img.paste(logo, ((pw - logo.width) // 2, (self.height - logo.height) // 2))
            x0 = pw + 2
            title = strip_word(title, egg["pattern"])
        self._playing(img, d, st, title, pos, now, x0)
        if x0 and self._cards and st["status"] == "Playing":
            until, card = self._cards[-1]
            if now < until + SLIDE_TIME:
                self._animating = True
                self._slide(img, card, logo, pw, (now - until) / SLIDE_TIME)
        return img

    def _slide(self, img, card, logo, panel_width, t):
        """Draw card over the normal layout, t (0 to 1) of the way from full
        screen to the logo's place in the left panel."""
        start, end = card.getbbox(), logo.getbbox()
        if not start or not end:
            return
        dx, dy = (panel_width - logo.width) // 2, (self.height - logo.height) // 2
        end = (end[0] + dx, end[1] + dy, end[2] + dx, end[3] + dy)
        offset = ((self.width - card.width) // 2, (self.height - card.height) // 2) * 2
        t = t * t * (3 - 2 * t)     # ease in and out
        l, tp, r, b = (round(s + o + (e - s - o) * t) for s, o, e in zip(start, offset, end))
        small = card.crop(start).convert("L").resize((max(1, r - l), max(1, b - tp)),
                                                     Image.BILINEAR)
        small = small.point(lambda v: 255 if v >= 90 else 0).convert(
            "1", dither=Image.Dither.NONE)
        # Uncover the layout as the card's right edge moves out of the way.
        edge = round(self.width + (panel_width + 2 - self.width) * t)
        img.paste(0, (0, 0, max(edge, r), self.height))
        img.paste(small, (l, tp))

    def _idle(self, d):
        t = clock_text(self.twelve)
        l, tp, r, b = d.textbbox((0, 0), t, font=self.big_font)
        d.text(((self.width - (r - l)) // 2 - l, 3 - tp), t, font=self.big_font, fill=1)
        msg = self.sources.media.error or "no media player"
        l, tp, r, b = d.textbbox((0, 0), msg, font=self.time_font)
        d.text(((self.width - (r - l)) // 2 - l, self.height - (b - tp) - 2 - tp), msg,
               font=self.time_font, fill=1)

    def _playing(self, img, d, st, title, pos, now, x0=0):
        """The normal layout, drawn from column x0 to the right edge."""
        # Clock badge (light background, dark digits) in the top-right corner.
        title_w = self.width - x0
        if self.show_clock:
            t = clock_text(self.twelve)
            l, tp, r, b = d.textbbox((0, 0), t, font=self.time_font)
            bx = self.width - (r - l) - 4
            d.rectangle([bx, 0, self.width - 1, 14], fill=1)
            d.text((bx + 2 - l, 7 - (b + tp) // 2), t, font=self.time_font, fill=0)
            title_w = bx - 3 - x0

        # Title in the space left of the clock, scrolling when it doesn't fit.
        strip = Image.new("1", (title_w, 16))
        sd = ImageDraw.Draw(strip)
        l, tp, r, b = sd.textbbox((0, 0), title, font=self.title_font)
        tw = r - l
        y = 0 - tp
        if tw <= title_w:
            sd.text(((title_w - tw) // 2 - l, y), title, font=self.title_font, fill=1)
        else:
            self._scrolling = True
            elapsed = max(0.0, now - self._title_start - SCROLL_PAUSE)
            span = tw + SCROLL_GAP
            off = int(elapsed * SCROLL_SPEED)
            if off >= span:  # completed a loop: pause again at the start
                self._title_start, off = now, 0
            sd.text((-off - l, y), title, font=self.title_font, fill=1)
            sd.text((-off - l + span, y), title, font=self.title_font, fill=1)
        img.paste(strip, (x0, 0))

        # Status icon, elapsed / total, and remaining time when it fits.
        ty = 18
        draw_icon(d, x0 + 1, ty + 1, st["status"])
        length = st["length"]
        tx = x0 + 12
        # Narrow layouts: drop the spaces, then use a smaller font.
        for left, font in ((f"{fmt_time(pos)} / {fmt_time(length)}", self.time_font),
                           (f"{fmt_time(pos)}/{fmt_time(length)}", self.time_font),
                           (f"{fmt_time(pos)}/{fmt_time(length)}", self.small_font)):
            if tx + d.textlength(left, font=font) <= self.width - 1:
                break
        d.text((tx, ty + (2 if font is self.small_font else 0)), left, font=font, fill=1)
        if pos is not None and length:
            right = f"-{fmt_time(length - pos)}"
            left_end = tx + d.textlength(left, font=font)
            l, tp, r, b = d.textbbox((0, 0), right, font=self.time_font)
            x = self.width - (r - l) - 1 - l
            if x - left_end >= 6:
                d.text((x, ty), right, font=self.time_font, fill=1)

        # Progress bar.
        by0, by1 = self.height - 8, self.height - 2
        d.rectangle([x0, by0, self.width - 1, by1], outline=1)
        if pos is not None and length:
            frac = min(1.0, max(0.0, pos / length))
            fill_w = int((self.width - x0 - 4) * frac)
            if fill_w > 0:
                d.rectangle([x0 + 2, by0 + 2, x0 + 1 + fill_w, by1 - 2], fill=1)


def describe(st):
    if st is None:
        return "no media player"
    return (f"[{st['player']}] {st['status']}: {st['title']}  "
            f"{fmt_time(st['position'])} / {fmt_time(st['length'])}")

