# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The screens for a small color display, laid out for 480x320. They're quick
to redraw where little changes, as sending a whole picture can take a second."""
import os
import sys
from datetime import datetime

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .. import openings, pictures
from ..sources.media import POLL_TIME
from ..sources.stats import degrees
from .base import SANS_BOLD, Screen, clock_text, fit_font, font_path, lettering, load_font
from .coloreffects import EFFECTS, plain
from .nowplaying import fmt_time
from .stats import GB, rate
from .transitions import SHOUT_AT, TRANSITIONS

INK, DIM, ACCENT, LINE = "#f2f5f7", "#8b97a3", "#ffb454", "#262d35"
SHOUT = "#ffd21e"
MARGIN = 16
PANEL = (190, 250)      # room for the logo beside what's playing


class ColorScreen(Screen):
    def __init__(self, settings, size, sources):
        super().__init__(settings, size, sources)
        self.twelve = settings["clock"]["twelve_hour"]
        self._path = font_path(SANS_BOLD, "*Sans*Bold.ttf")
        self._fonts = {}

    def new_image(self):
        return Image.new("RGB", (self.width, self.height))

    def font(self, size):
        if size not in self._fonts:
            self._fonts[size] = load_font(self._path, size)
        return self._fonts[size]


class ColorClock(ColorScreen):
    name = "clock"

    def __init__(self, settings, size, sources):
        super().__init__(settings, size, sources)
        self.options = settings["clock"]
        widest = "00:00:00" if self.options["seconds"] else "00:00"
        self.big = fit_font(self._path, widest, self.width - 2 * MARGIN, self.height * 0.5, start=200)

    def render(self, now):
        img = self.new_image()
        d = ImageDraw.Draw(img)
        lines = [datetime.now().strftime(self.options["date_format"])] if self.options["date"] else []
        if self.twelve:
            lines.insert(0, datetime.now().strftime("%p"))
        middle = self.height * (0.42 if lines else 0.5)
        text = clock_text(self.twelve, self.options["seconds"])
        d.text((self.width / 2, middle), text, font=self.big, fill=INK, anchor="mm")
        if lines:
            d.text((self.width / 2, self.height * 0.8), "  ".join(lines), font=self.font(34),
                   fill=ACCENT, anchor="mm")
        return img


class ColorStats(ColorScreen):
    name = "stats"

    def _tiles(self, stats):
        """(name, figure, details, percent or None) for each."""
        fahrenheit = self.settings["stats"]["fahrenheit"]

        def warmth(part):
            temp = degrees(part["temp"], fahrenheit)
            return "" if temp is None else f"{temp}\N{DEGREE SIGN}{'F' if fahrenheit else 'C'}"

        def share(part):
            return f"{part['used'] / GB:.0f} / {part['total'] / GB:.0f} GB" if part["total"] else ""

        def percent(n):
            return "--" if n is None else f"{n}%"
        cpu, gpu, mem, net = (stats[k] for k in ("cpu", "gpu", "memory", "network"))
        yield "Processor", percent(cpu["percent"]), warmth(cpu), cpu["percent"] or 0
        if gpu:
            yield "Graphics", percent(gpu["percent"]), warmth(gpu), gpu["percent"] or 0
        if mem:
            full = round(100 * mem["used"] / mem["total"])
            yield "Memory", f"{full}%", share(mem), full
        yield ("Network", f"{rate(net['down'])}B" if net else "--",
               f"up {rate(net['up'])}B" if net else "", None)

    def render(self, now):
        img = self.new_image()
        d = ImageDraw.Draw(img)
        gap, wide, high = 28, (self.width - 2 * MARGIN - 28) // 2, 142
        for i, (name, figure, detail, full) in enumerate(self._tiles(self.sources.stats.get(now))):
            x, y = MARGIN + i % 2 * (wide + gap), 14 + i // 2 * (high + 10)
            d.text((x, y + 14), name, font=self.font(21), fill=DIM, anchor="lm")
            d.text((x + wide, y + 14), detail, font=self.font(21), fill=DIM, anchor="rm")
            d.text((x, y + 65), figure, font=self.font(56), fill=INK, anchor="lm")
            if full is not None:
                d.rounded_rectangle((x, y + 110, x + wide, y + 121), 5, fill=LINE)
                end = x + round(wide * min(100, full) / 100)
                if end - x >= 11:
                    d.rounded_rectangle((x, y + 110, end, y + 121), 5, fill=ACCENT)
        return img


class ColorNowPlaying(ColorScreen):
    name = "nowplaying"

    def __init__(self, settings, size, sources):
        super().__init__(settings, size, sources)
        c = settings["nowplaying"]
        self.show_clock, self.show_paused = c["show_clock"], c["show_paused"]
        self.eggs = [{**e, **openings.prepare(e)} for e in c["eggs"]]
        self.state, self._polled_at = None, 0.0
        self._track = self._egg = self._playing_id = None
        self._waiting = False       # for the track to start playing, to show its cards
        self._art = {}              # (path, box): picture, for the egg in use
        self._cards = []            # (until, picture)
        self._shouting = None       # (from, picture): the first card with words on it
        self._event = None          # when a card or the words next change
        self._moving = False
        self._change = None         # (effect, seconds) between cards
        self._title = None          # (what for, picture)
        self._logo_at = None

    def _poll(self, now):
        self.state, self._polled_at = self.sources.media.get(now)

    def wants_focus(self, now):
        self._poll(now)
        st = self.state
        return bool(st) and (st["status"] == "Playing"
                             or (self.show_paused and st["status"] == "Paused"))

    def next_update(self, now):
        if self._moving:
            return 0.0      # as fast as the display allows
        wait = min(POLL_TIME, super().next_update(now))
        return wait if self._event is None else min(wait, max(0.0, self._event - now))

    def opening(self, now):
        return bool(self.state and self._cards) and now < self._cards[-1][0] + openings.SLIDE_TIME

    # ------------------------------------------------------------ pictures

    def _picture(self, path, box):
        """An easter egg's picture, to fit box, or None."""
        if not path:
            return None
        if (path, box) not in self._art:
            self._art[path, box] = self._read(os.path.expanduser(path), box)
        return self._art[path, box]

    def _read(self, path, box):
        for p in dict.fromkeys((pictures.for_display(path, (self.width, self.height)), path)):
            if not p:
                continue
            try:
                img = pictures.read(p, box)
            except pictures.PictureError as e:
                print(f"nowplaying: {p} {e}", file=sys.stderr, flush=True)
                continue
            dark, small = pictures.is_dark(img), img.width <= 320 and not p.lower().endswith(".svg")
            img = img.convert("RGBA")
            # Pictures made for a small LCD look best with square pixels.
            img = ImageOps.contain(img, box, Image.NEAREST if small else Image.LANCZOS)
            if dark:
                img = Image.merge("RGBA", (*ImageOps.invert(img.convert("RGB")).split(),
                                           img.getchannel("A")))
            out = Image.new("RGB", img.size)
            out.paste(img, (0, 0), img)
            return out
        return None

    def _name(self, egg, box):
        """The name to letter, in the module's colors."""
        edge = openings.name_edge(egg)
        off = max(2, box[1] // 60) if edge else 0
        shape = lettering(egg["name"], (box[0] - off, box[1] - off), 4, mode="L", largest=160)
        img = Image.new("RGB", (shape.width + off, shape.height + off))
        for i in range(off, 0, -1):
            img.paste(edge, (i, i), shape)
        img.paste(openings.name_color(egg) or INK, (0, 0), shape)
        return img

    def _full(self, picture, middle=0.5):
        img = self.new_image()
        img.paste(picture, ((self.width - picture.width) // 2,
                            round(self.height * middle - picture.height / 2)))
        return img

    def _shout(self, picture, words, below):
        """A full-screen picture with words over it, or below it."""
        img = self._full(picture, 0.4 if below else 0.5)
        shape = lettering(words, (self.width - 60, 54), 1, mode="L", largest=160)
        shape = ImageOps.expand(shape, 14).rotate(3, Image.BICUBIC, expand=True)
        at = (self.width - shape.width) // 2, round(self.height * 0.82) - shape.height // 2
        edge = shape.filter(ImageFilter.MaxFilter(9))
        img.paste("black", at, edge)
        img.paste(SHOUT, at, shape)
        return img

    def _start(self, now):
        """Get the opening ready, and forget the last one."""
        egg, name = openings.find(self.eggs, self.state)
        self._egg = egg and {**egg, "name": name}
        self._art = {}
        playing = openings.playing_id(self.state, egg)
        if playing == self._playing_id and not self._waiting:
            return
        self._playing_id = playing
        self._cards, self._shouting = [], None
        quiet = self.state.get("quiet")
        self._waiting = self.state["status"] != "Playing" and not quiet     # it may still be loading
        if not egg or self._waiting or quiet:
            return
        words, at = egg["shout"], SHOUT_AT.get(egg["transition"])
        room = self.width - 24, self.height - 24
        paths = [p for p in (egg["intro"], egg["splash"]) if p]
        words = words if len(paths) + bool(name) > 1 else ""
        first = (room[0], round(self.height * 0.62)) if words and at is None else room
        shown = [self._picture(p, room if i else first) for i, p in enumerate(paths)]
        shown = [p for p in shown if p]
        if name:
            shown.append(self._name(self._egg, (self.width - 40, self.height - 60)))
        length = TRANSITIONS.get(egg["transition"], (None, 0.0))[1]
        self._change = EFFECTS.get(egg["transition"]), length
        ends = openings.timeline(len(shown), max(0.0, egg["splash_seconds"]), length)
        self._cards = [(now + end, self._full(p)) for end, p in zip(ends, shown)]
        if words and len(shown) > 1:
            until, loud = self._cards[0][0], self._shout(shown[0], words, at is None)
            if at is None:
                self._cards[0] = until, loud
            else:
                self._shouting = until - length * (1 - at), loud

    # ------------------------------------------------------------- drawing

    def render(self, now):
        self._poll(now)
        self._event, self._moving = None, False
        st = self.state
        if st is None:
            self._track = self._playing_id = self._egg = None
            self._cards = []
            return self._idle()
        if (st["title"], st["file"]) != self._track or (self._waiting and st["status"] == "Playing"):
            self._track = st["title"], st["file"]
            self._start(now)
        egg = self._egg
        # The cards carry on through a pause, as the player may only be loading.
        showing = any(now < until for until, _ in self._cards)
        if st["status"] == "Paused" and egg and egg["splash"] and not showing:
            picture = self._picture(egg["splash"], (self.width - 24, self.height - 24))
            if picture:
                img = self._full(picture)
                d = ImageDraw.Draw(img)
                d.rounded_rectangle((8, 8, 48, 48), 8, fill="black")
                self._pause_sign(d, 18, 17, 22)
                return img
        for i, (until, card) in enumerate(self._cards):
            if now < until:
                self._event = until
                if i == 0 and self._shouting:
                    if now >= self._shouting[0]:
                        card = self._shouting[1]
                    else:
                        self._event = self._shouting[0]
                effect, length = self._change
                if effect and length and i + 1 < len(self._cards):
                    t = 1 - (until - now) / length
                    if t >= 0:
                        self._moving = True
                        return effect(card, self._cards[i + 1][1], t)
                    self._event = min(self._event, until - length)
                return card
        img = self._playing(now)
        if self._cards and st["status"] == "Playing" and self._logo_at:
            t = (now - self._cards[-1][0]) / openings.SLIDE_TIME
            if t < 1:
                self._moving = True
                return self._slide(img, self._cards[-1][1], t)
        return img

    def _slide(self, img, card, t):
        """card on its way to the logo's place, t from 0 to 1, over img."""
        start, end = card.getbbox(), self._logo_at
        if not start:
            return img
        t = t * t * (3 - 2 * t)     # ease in and out
        l, tp, r, b = (round(s + (e - s) * t) for s, e in zip(start, end))
        edge = round(self.width + (PANEL[0] + 20 - self.width) * t)     # what's uncovered so far
        img.paste("black", (0, 0, max(edge, r), self.height))
        img.paste(plain(card.crop(start).resize((max(1, r - l), max(1, b - tp)), Image.NEAREST)), (l, tp))
        return img

    def _pause_sign(self, d, x, y, high, color=INK):
        bar = high * 0.3
        d.rectangle((x, y, x + bar, y + high), fill=color)
        d.rectangle((x + high * 0.55, y, x + high * 0.55 + bar, y + high), fill=color)

    def _idle(self):
        img = self.new_image()
        d = ImageDraw.Draw(img)
        d.text((self.width / 2, self.height * 0.42), clock_text(self.twelve), font=self.font(110),
               fill=INK, anchor="mm")
        d.text((self.width / 2, self.height * 0.8), self.sources.media.error or "No media player",
               font=self.font(26), fill=DIM, anchor="mm")
        return img

    def _playing(self, now):
        st, egg, img = self.state, self._egg, self.new_image()
        pattern, left, logo = None, MARGIN + 6, None
        if egg:
            logo = self._name(egg, PANEL) if egg["name"] else \
                self._picture(egg["logo"], PANEL)
        self._logo_at = None
        if logo:
            x, y = 10 + (PANEL[0] - logo.width) // 2, (self.height - logo.height) // 2
            img.paste(logo, (x, y))
            self._logo_at = x, y, x + logo.width, y + logo.height
            left = PANEL[0] + 34
            pattern = openings.match_pattern(egg["name"]) if egg["name"] else egg["pattern"]
        title = openings.shown_title(st, pattern)
        d, wide = ImageDraw.Draw(img), self.width - MARGIN - left
        if self.show_clock:
            d.text((self.width - MARGIN, 26), clock_text(self.twelve), font=self.font(28), fill=DIM,
                   anchor="rm")
        if self._title is None or self._title[0] != (title, wide):
            self._title = (title, wide), self._draw_title(title, wide)
        img.paste(self._title[1], (left, 190 - self._title[1].height))

        pos, length = st["position"], st["length"]
        if pos is not None and st["status"] == "Playing":
            pos += now - self._polled_at
        game, download = st.get("game"), st.get("download")
        if length or download:
            pos = None if pos is None or not length else min(pos, length)
            d.rounded_rectangle((left, 210, left + wide, 219), 4, fill=LINE)
            end = left + round(wide * (download[0] or 0.0 if download else max(0.0, pos or 0.0) / length))
            if end - left >= 9:
                d.rounded_rectangle((left, 210, end, 219), 4, fill=ACCENT)
        times = f"Downloading {download[1]}" if download else \
            fmt_time(pos) + (" played" if game else f" / {fmt_time(length)}" if length else "")
        d.text((left, 245), times, font=self.font(24), fill=INK, anchor="lm")
        if st["status"] == "Playing":
            facts = [st["hours"] and f"{st['hours']} in all",
                     st["progress"] and "%d of %d achievements" % st["progress"]] if game else []
            for i, fact in enumerate(f for f in facts if f):
                d.text((left, 278 + 26 * i), fact, font=self.font(20), fill=DIM, anchor="lm")
            if length and pos is not None:
                d.text((left, 278), f"-{fmt_time(length - pos)}", font=self.font(24), fill=DIM,
                       anchor="lm")
        else:
            self._pause_sign(d, left + 2, 268, 20, ACCENT)
            d.text((left + 32, 278), st["status"], font=self.font(24), fill=ACCENT, anchor="lm")
        return img

    def _draw_title(self, title, wide):
        """The title on up to three lines, as large as fits."""
        for size in range(46, 23, -2):
            font, lines = self.font(size), []
            for word in title.split():
                longer = f"{lines[-1]} {word}" if lines else word
                if lines and font.getlength(longer) <= wide:
                    lines[-1] = longer
                else:
                    lines.append(word)
            if len(lines) <= 3 and all(font.getlength(line) <= wide for line in lines) \
                    and len(lines) * size * 1.2 <= 135:
                break
        else:       # too long at any size
            lines = lines[:3]
            for i, line in enumerate(lines):
                cut = line
                while cut and font.getlength(cut + "\N{HORIZONTAL ELLIPSIS}") > wide:
                    cut = cut[:-1]
                if cut != line or (i == 2 and " ".join(lines) != " ".join(title.split())):
                    lines[i] = cut + "\N{HORIZONTAL ELLIPSIS}"
        step = round(size * 1.2)
        img = Image.new("RGB", (wide, max(1, step * len(lines))))
        for i, line in enumerate(lines):
            ImageDraw.Draw(img).text((0, step * i + step / 2), line, font=font, fill=INK, anchor="lm")
        return img


COLOR_SCREENS = {cls.name: cls for cls in (ColorClock, ColorNowPlaying, ColorStats)}
