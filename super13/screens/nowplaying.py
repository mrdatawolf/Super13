# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Now-playing screen: the media player's current track.

Layout: title (scrolls when too long) with a small clock in
the corner, play/pause icon with elapsed / total and remaining time, and a
progress bar.
"""
import math
import os
import sys

from PIL import Image, ImageDraw

from .. import openings, pictures
from ..openings import SLIDE_TIME
from ..sources.media import POLL_TIME
from .base import MONO_BOLD, SANS_BOLD, Screen, clock_text, font_path, lettering, load_font
from .transitions import SHOUT_AT, TRANSITIONS

SCROLL_GAP = 30       # pixels between the end of the title and its repeat
SCROLL_SPEED = 16     # pixels per second
SCROLL_PAUSE = 2.0    # seconds to hold the start of the title before scrolling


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
            self.eggs.append(self._ready(e))
        self.state = None
        self._polled_at = 0.0
        self._track = None          # (title, file) of the track last drawn
        self._egg = None            # easter egg matching that track
        self._title_start = 0.0
        self._playing_id = None     # what the cards were last shown for
        self._waiting = False       # for the track to start playing, to show them
        self._cards = []            # (until, image): full-screen pictures to show
        self._shouting = None       # (from, image): the module's words, on the first card
        self._next_card = None      # when the current card ends
        self._animating = False
        self._scrolling = False
        # Drawing text is slow, so what was drawn last is kept while it's right.
        self._title = None          # (text, image)
        self._details = None        # (what it shows, image, width left for the title)

    def _ready(self, e):
        """An entry with its pictures loaded."""
        size, pw = (self.width, self.height), max(8, min(self.width - 60, e["panel_width"]))
        return {
            **openings.prepare(e),
            "transition": TRANSITIONS.get(e["transition"]),
            "shout": e["shout"], "shout_at": SHOUT_AT.get(e["transition"]),
            "intro": load_egg_image(e["intro"], size, "intro", size),
            "logo": load_egg_image(e["logo"], (pw, self.height), "logo", size),
            "splash": load_egg_image(e["splash"], size, "splash", size),
            "splash_seconds": max(0.0, e["splash_seconds"]),
            "panel_width": pw,
        }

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

    def opening(self, now):
        return bool(self.state and self._cards) and now < self._cards[-1][0] + SLIDE_TIME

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
        egg, name = openings.find(self.eggs, st)
        if egg and egg is st.get("egg"):
            egg = self._ready(egg)      # a game's, so it wasn't known in advance
        elif egg and egg["decoys"]:
            size = self.width, self.height
            egg = {**egg, "intro": load_egg_image(egg["intro"], size, "intro", size)}
        if not name:
            return egg
        return {**egg,
                "card": lettering(name, (self.width - 4, self.height - 4)),
                "logo": lettering(name, (egg["panel_width"] - 2, self.height - 4)),
                "pattern": openings.match_pattern(name)}

    def _start_cards(self, egg, now):
        self._cards, self._shouting = [], None
        shown = [egg[k] for k in ("intro", "splash", "card") if egg and egg.get(k)]
        if not shown:
            return
        ends = openings.timeline(len(shown), egg["splash_seconds"],
                                 egg["transition"][1] if egg["transition"] else 0.0)
        for end, picture in zip(ends, shown):
            full = self.new_image()
            full.paste(picture, ((self.width - picture.width) // 2,
                                 (self.height - picture.height) // 2))
            self._cards.append((now + end, full))
        if egg["shout"] and len(shown) > 1:
            until, picture = self._cards[0]
            length = egg["transition"][1] if egg["transition"] else 0.0
            if egg["shout_at"] is None:     # no room for both: the words take over halfway
                self._shouting = (until - length + now) / 2, self._shout(None, egg["shout"])
            else:
                self._shouting = (until - length * (1 - egg["shout_at"]),
                                  self._shout(picture, egg["shout"]))

    def _shout(self, picture, words):
        """picture with words over the bottom of it, or words alone."""
        if picture is None:
            out, words = self.new_image(), lettering(words, (self.width - 8, self.height - 6))
            out.paste(words, ((self.width - words.width) // 2, (self.height - words.height) // 2))
            return out
        words = lettering(words, (self.width - 8, round(self.height * 0.35)), max_lines=1)
        out = picture.copy()
        x, y = (self.width - words.width) // 2, self.height - words.height - 1
        out.paste(0, (0, y - 4, self.width, self.height))
        out.paste(words, (x, y))
        return out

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
            playing_id = openings.playing_id(st, self._egg)
            if playing_id != self._playing_id:
                self._playing_id, self._waiting = playing_id, not st.get("quiet")
                self._cards, self._shouting = [], None
        if self._waiting and st["status"] == "Playing":     # it may have been loading
            self._waiting = False
            self._start_cards(self._egg, now)
        egg = self._egg

        card = next((i for i, c in enumerate(self._cards) if now < c[0]), None)
        # The cards carry on through a pause, as the player may only be loading.
        if card is None and st["status"] == "Paused" and egg and egg["splash"]:
            splash = egg["splash"]
        else:
            splash = None if card is None else self._cards[card][1]
        if card is not None:
            self._next_card = self._cards[card][0]
            shout_from, shouting = self._shouting if card == 0 and self._shouting else (None, None)
            if shouting and now >= shout_from:
                splash, shout_from = shouting, None
            if egg["transition"] and card + 1 < len(self._cards):
                draw, length = egg["transition"]
                t = 1 - (self._next_card - now) / length
                if t >= 0:
                    self._animating = True
                    draw(img, splash, self._cards[card + 1][1], t)
                    self._title_start = max(self._title_start, now)
                    return img
                self._next_card -= length
            if shout_from is not None:
                self._next_card = min(self._next_card, shout_from)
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

        x0, pattern = 0, None
        if egg and egg["logo"]:
            logo, pw = egg["logo"], egg["panel_width"]
            img.paste(logo, ((pw - logo.width) // 2, (self.height - logo.height) // 2))
            x0 = pw + 2
            pattern = egg["pattern"]
        self._playing(img, st, openings.shown_title(st, pattern), pos, now, x0)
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

    def _playing(self, img, st, title, pos, now, x0=0):
        """The normal layout, drawn from column x0 to the right edge."""
        length = st["length"]
        timed = pos is not None and length
        game, download = st.get("game"), st.get("download")
        extra = None
        if game:
            extra = st.get("hours"), st.get("progress") and "%d of %d" % st["progress"]
        elif download:
            extra = download
        # Everything but the title. It changes about once a second, while a
        # scrolling title moves many times.
        shows = (x0, clock_text(self.twelve) if self.show_clock else None, st["status"],
                 fmt_time(pos), None if game or download else fmt_time(length),
                 f"-{fmt_time(length - pos)}" if timed else None,
                 int((self.width - x0 - 4) * min(1.0, max(0.0, pos / length))) if timed else 0, game and "game" or download and "download", extra)
        if self._details is None or self._details[0] != shows:
            self._details = shows, *self._draw_details(*shows)
        _, details, title_w = self._details
        img.paste(details.crop((x0, 0, self.width, self.height)), (x0, 0))

        # Title in the space left of the clock, scrolling when it doesn't fit.
        if self._title is None or self._title[0] != title:
            self._title = title, self._draw_title(title)
        text = self._title[1]
        strip = Image.new("1", (title_w, 16))
        if text.width <= title_w:
            strip.paste(text, ((title_w - text.width) // 2, 0))
        else:
            self._scrolling = True
            elapsed = max(0.0, now - self._title_start - SCROLL_PAUSE)
            span = text.width + SCROLL_GAP
            off = int(elapsed * SCROLL_SPEED)
            if off >= span:  # completed a loop: pause again at the start
                self._title_start, off = now, 0
            strip.paste(text, (-off, 0))
            strip.paste(text, (span - off, 0))
        img.paste(strip, (x0, 0))

    def _draw_title(self, title):
        """The whole title as an image, however wide."""
        l, tp, r, b = ImageDraw.Draw(Image.new("1", (1, 1))).textbbox(
            (0, 0), title, font=self.title_font)
        text = Image.new("1", (math.ceil(r - l), 16))
        ImageDraw.Draw(text).text((-l, -tp), title, font=self.title_font, fill=1)
        return text

    def _bar(self, d, x0, fill_w):
        by0, by1 = self.height - 8, self.height - 2
        d.rectangle([x0, by0, self.width - 1, by1], outline=1)
        if fill_w > 0:
            d.rectangle([x0 + 2, by0 + 2, x0 + 1 + fill_w, by1 - 2], fill=1)

    def _draw_details(self, x0, clock, status, elapsed, total, remaining, fill_w, kind=None, extra=None):
        """The clock, status, times and progress bar. Returns the image and the
        width left for the title. kind is "game" or "download" if it's not a
        track, and extra what there is to say about it."""
        img = self.new_image()
        d = ImageDraw.Draw(img)
        # Clock badge (light background, dark digits) in the top-right corner.
        title_w = self.width - x0
        if clock:
            l, tp, r, b = d.textbbox((0, 0), clock, font=self.time_font)
            bx = self.width - (r - l) - 4
            d.rectangle([bx, 0, self.width - 1, 14], fill=1)
            d.text((bx + 2 - l, 7 - (b + tp) // 2), clock, font=self.time_font, fill=0)
            title_w = bx - 3 - x0

        if kind == "download":
            share, words = extra
            # An arrow coming down onto a line.
            d.rectangle((x0 + 4, 18, x0 + 5, 22), fill=1)
            d.polygon((x0 + 1, 22, x0 + 8, 22, x0 + 5, 26, x0 + 4, 26), fill=1)
            d.line((x0 + 1, 28, x0 + 8, 28), fill=1)
            for text, font in (f"Downloading {words}", self.time_font), (words, self.time_font), (words, self.small_font):
                if x0 + 12 + d.textlength(text, font=font) <= self.width:
                    break
            d.text((x0 + 12, 18), text, font=font, fill=1)
            self._bar(d, x0, int((self.width - x0 - 4) * (share or 0)))
            return img, title_w

        # Status icon, elapsed / total, and remaining time when it fits.
        # A game has no progress bar to leave room for.
        ty = 18 if total or any(extra or ()) else 24
        draw_icon(d, x0 + 1, ty + 1, status)
        tx = x0 + 12
        # Narrow layouts: drop the spaces, then use a smaller font.
        for left, font in ((f"{elapsed} / {total}", self.time_font),
                           (f"{elapsed}/{total}", self.time_font),
                           (f"{elapsed}/{total}", self.small_font)) if total else (
                               (f"{elapsed} played", self.time_font),
                               (f"{elapsed} played", self.small_font)):
            if tx + d.textlength(left, font=font) <= self.width - 1:
                break
        d.text((tx, ty + (2 if font is self.small_font else 0)), left, font=font, fill=1)
        if remaining:
            left_end = tx + d.textlength(left, font=font)
            l, tp, r, b = d.textbbox((0, 0), remaining, font=self.time_font)
            x = self.width - (r - l) - 1 - l
            if x - left_end >= 6:
                d.text((x, ty), remaining, font=self.time_font, fill=1)

        if total:
            self._bar(d, x0, fill_w)
        elif extra:
            # The time in all on the left and the achievements on the right.
            room, (spent, done) = self.width - x0 - 1, extra
            if spent and done and d.textlength(f"{spent}  {done}", font=self.small_font) > room:
                done = done.replace(" of ", "/")
            if spent and done and d.textlength(f"{spent}  {done}", font=self.small_font) > room:
                spent = None
            if spent:
                d.text((x0 + 1, self.height - 11), spent, font=self.small_font, fill=1)
            if done:
                d.text((self.width - 1, self.height - 11), done, font=self.small_font, fill=1, anchor="ra")
        return img, title_w


def describe(st):
    if st is None:
        return "no media player"
    return (f"[{st['player']}] {st['status']}: {st['title']}  "
            f"{fmt_time(st['position'])} / {fmt_time(st['length'])}")

