# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A display that is a web page, for phones and tablets.

The page gets live data and draws itself, so it can use the whole screen and
colour, and has controls. With the `eight_bit` setting it gets finished
pictures instead, the same as the G13's. server.py passes the data on; setup.py is the
settings page.
"""
import base64
import hashlib
import io
import os
import secrets
import threading
import time
from datetime import datetime

from .. import __version__, openings, pictures, qr
from ..screens import LOW_RES, SCREENS, idle_screen, notice as notices, pick
from ..screens.transitions import SHOUT_AT, TRANSITIONS
from ..sources.media import POLL_TIME
from ..sources.notices import SECONDS, current
from ..sources.stats import degrees
from ..workers import MIN_FRAME, WORKERS, Worker, log

GONE = 25.0             # a page that hasn't checked in for this long isn't open
MAX_PAGES = 40
SEEK = 1.5              # a position this many seconds off means someone skipped
ART_SIZE = (1600, 1600)


def page_version(folder=os.path.dirname(os.path.abspath(__file__))):
    """Changes with the page's files as well as with super13's version, so that
    a page left open on a phone reloads after any update."""
    digest = hashlib.sha256()
    for name in sorted(os.listdir(folder)):
        if name.endswith((".html", ".css", ".js", ".svg")):
            with open(os.path.join(folder, name), "rb") as f:
                digest.update(name.encode() + b"\0" + f.read())
    return f"{__version__}-{digest.hexdigest()[:12]}"


PAGE_VERSION = page_version()


class WebWorker(Worker):
    type = "web"

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self.changed = threading.Condition()    # notified after each new state
        self.revision = 0
        self._phone_code = None     # (what the page needs, a function that says when it's done)
        self.opened = 0             # how many times a page has been opened
        self._pages = {}            # id: (when it last checked in, description)
        self.art = {}               # id: (content type, bytes)
        self.preview_art = {}       # the same, for the last preview
        self._state = None          # what message() is made from
        self._art_for = {}          # path: description for the page, or None
        self._entries = []
        self._playing_id = None
        self._opening = None        # (id, when it started)
        self._waiting = False       # for the track to start playing, to start its opening
        self._screens = {}          # used only for eight_bit

    # ---------------------------------------------- the worker thread

    def _load(self, settings, sources):
        self._settings = settings
        self._sources = sources
        self._entries = [{**e, **openings.prepare(e)} for e in settings["nowplaying"]["eggs"]]
        self._art_for = {}
        self.art = {}
        self._playing_id = None     # show the opening again, as other displays do
        old, self._screens = self._screens, {
            name: cls(settings, LOW_RES, sources) for name, cls in SCREENS.items()
        } if settings["eight_bit"] else {}
        for s in old.values():
            s.close()

    def _step(self, now):
        if not self.is_open:
            self.is_open = True
            self._last_error = None
        if self._screens:
            state, delay = self._draw(now)
        else:
            preview = self._previewing(now, self._preview_worker)
            state, delay = (preview or self)._look(now), POLL_TIME
        self._showing(state["screen"])
        if self._differs(state):
            with self.changed:
                self._state = state
                self.revision += 1
                self.changed.notify_all()
        return delay

    def _preview_worker(self, preview):
        """Another of these, never started, that works out a preview's state."""
        worker = WebWorker("preview", preview.settings, None)
        worker._load(preview.settings, preview.sources)
        self.preview_art = worker.art       # it's filled in as the pictures are needed
        return worker

    def _draw(self, now):
        """(what the page needs to know, seconds until it may change) when it
        shows a picture drawn here."""
        preview = self._previewing(
            now, lambda p: SCREENS["nowplaying"](p.settings, LOW_RES, p.sources))
        screen = preview or pick(self._screens, self.mode, self.options, now)
        img = screen.render(now)
        playing = screen.state if screen.name == "nowplaying" else None
        opening, delay = screen.opening(now), screen.next_update(now)
        notice = None if opening or preview else current(self._sources, now)
        if notice:
            age = now - notice.started
            img = notices.draw(notice, age, img.size)
            delay = notices.next_change(age, SECONDS)
        return {
            "version": PAGE_VERSION, "screen": screen.name, "code": self._code(),
            "lcd": {"width": img.width, "height": img.height,     # a bit for each pixel; rows start on a new byte
                    "bits": base64.b64encode(img.tobytes()).decode()},
            "media": {"status": playing["status"]} if playing and playing["player"] != "steam" else None,
            "opening": None, "notice": None, "busy": opening, "_position": None,
        }, max(delay, MIN_FRAME)

    def _look(self, now):
        """Everything the page needs to know. Keys starting with _ are for
        message()."""
        c, n = self._settings["clock"], self._settings["nowplaying"]
        media, polled_at = self._sources.media.get(now)
        active = media and (media["status"] == "Playing"
                            or (n["show_paused"] and media["status"] == "Paused"))
        screen = self.mode if self.mode != "auto" else "nowplaying" if active \
            else idle_screen(self.options, now)
        state = {
            "version": PAGE_VERSION,
            "screen": screen,
            "clock": {"twelve_hour": c["twelve_hour"], "seconds": c["seconds"],
                      "date": datetime.now().strftime(c["date_format"]) if c["date"] else ""},
            "note": self._sources.media.error or "",
            "media": None, "opening": None, "notice": None, "code": self._code(),
            "stats": self._stats(now) if screen == "stats" else None,
        }
        notice = current(self._sources, now)
        if notice:
            state["notice"] = {"id": notice.id, "kind": notice.kind, "head": notice.head, "text": notice.text,
                               "note": " · ".join(notice.notes), "length": SECONDS}
            state["_noticed"] = notice.started
        if not media:
            self._playing_id = self._opening = None
            return state
        entry, name = openings.find(self._entries, media)
        playing = openings.playing_id(media, entry)
        if playing != self._playing_id:
            self._playing_id, self._waiting = playing, not media.get("quiet")
            self._opening = None
        if self._waiting:
            # A player can say "Paused" while it's still loading. Once started,
            # an opening carries on through any pause, for the same reason.
            self._opening = secrets.token_hex(4), now
            self._waiting = media["status"] != "Playing"
        panel = pattern = None
        if entry:
            letters = {"text": name} if name else None
            if name and openings.name_color(entry):
                letters["color"] = openings.name_color(entry)
            if name and openings.name_edge(entry):
                letters["edge"] = openings.name_edge(entry)
            panel = letters or self._picture(entry["logo"])
            shown = [self._picture(entry[k]) for k in ("intro", "splash")]
            shown = [p for p in shown if p] + ([letters] if name else [])
            if shown and self._opening and not self._waiting:
                seconds = max(0.0, entry["splash_seconds"])
                _, length = TRANSITIONS.get(entry["transition"], (None, 0.0))
                state["opening"] = {
                    "id": self._opening[0], "cards": shown,
                    "ends": openings.timeline(len(shown), seconds, length),
                    "transition": entry["transition"] if length else "",
                    "shout": entry["shout"] if len(shown) > 1 else "",
                    "shout_at": SHOUT_AT.get(entry["transition"], -1),
                    "length": length, "slide": openings.SLIDE_TIME if panel else 0,
                }
                state["_started"] = self._opening[1]
        if panel:
            pattern = openings.match_pattern(name) if name else entry["pattern"]
        state["media"] = {"title": openings.shown_title(media, pattern), "status": media["status"], "length": media["length"],
                          "panel": panel, "game": bool(media.get("game"))}
        if media.get("game"):
            progress = media["progress"]
            state["media"]["facts"] = " · ".join(f for f in (
                media["hours"] and f"{media['hours']} in all",
                progress and "%d of %d achievements" % progress) if f)
        if media.get("download"):
            state["media"]["share"], words = media["download"]
            state["media"]["download"] = f"Downloading {words}"
        state["_position"], state["_at"] = media["position"], polled_at
        return state

    def show_phone_code(self, host, port, done):
        """Show the page's QR code on devices that have it open, until done()."""
        address = f"http://{host}:{port}/"
        self._preview = None
        self._phone_code = {"svg": qr.svg(address).encode(), "address": address}, done
        self._wake.set()

    def choose(self, screen):
        self._phone_code = None
        super().choose(screen)

    def _code(self):
        code = self._phone_code
        if not code:
            return None
        if code[1]():
            self._phone_code = None
            return None
        ident = hashlib.sha256(code[0]["svg"]).hexdigest()[:24]
        self.art[ident] = "image/svg+xml", code[0]["svg"]
        return {"src": f"/art/{ident}", "address": code[0]["address"]}

    def _stats(self, now):
        stats, fahrenheit = self._sources.stats.get(now), self._settings["stats"]["fahrenheit"]
        out = {"unit": "F" if fahrenheit else "C", **stats}
        for part in ("cpu", "gpu"):
            if stats[part]:
                out[part] = {**stats[part], "temp": degrees(stats[part]["temp"], fahrenheit)}
        return out

    def _differs(self, new):
        old = self._state
        if old is None:
            return True

        def public(state):
            return {k: v for k, v in state.items() if not k.startswith("_")}
        if public(old) != public(new):
            return True
        a, b = old.get("_position"), new.get("_position")
        if a is None or b is None:
            return a != b
        if new["media"]["status"] == "Playing":
            a += new["_at"] - old["_at"]
        return abs(a - b) > SEEK

    def message(self):
        """What the page should show now. Times are given as they are at this
        moment, in seconds, so the clocks of the two devices don't matter."""
        state, now = self._state, time.monotonic()
        if state is None:
            return None
        out = {k: v for k, v in state.items() if not k.startswith("_")}
        if out["media"]:
            position = state["_position"]
            if position is not None and out["media"]["status"] == "Playing":
                position += now - state["_at"]
            out["media"] = {**out["media"], "position": position}
        if out["opening"]:
            out["opening"] = {**out["opening"], "age": now - state["_started"]}
        if out["notice"]:
            out["notice"] = {**out["notice"], "age": now - state["_noticed"]}
        return out

    def _picture(self, path):
        """How the page gets a picture, or None if there isn't a usable one."""
        if not path:
            return None
        if path not in self._art_for:
            self._art_for[path] = self._prepare_picture(os.path.expanduser(path))
        return self._art_for[path]

    def _prepare_picture(self, path):
        try:
            img = pictures.read(path, (400, 400))   # also checks it
            if path.lower().endswith(".svg"):
                with open(path, "rb") as f:
                    kind, data = "image/svg+xml", f.read()
                pictures.svg.check(data)    # the file might have just changed
            else:
                # Written out again, so only the picture itself is passed on.
                small = img.convert("RGBA")
                small.thumbnail(ART_SIZE)
                out = io.BytesIO()
                small.save(out, "PNG")
                kind, data = "image/png", out.getvalue()
        except (OSError, pictures.PictureError, pictures.svg.SvgError) as e:
            log(f"{self.label}: {path} {e}")
            return None
        ident = hashlib.sha256(data).hexdigest()[:24]
        self.art[ident] = kind, data
        return {"src": f"/art/{ident}", "ratio": round(img.width / img.height, 4),
                # Small pictures made for an LCD look best with square pixels.
                "pixels": kind == "image/png" and img.width <= 320,
                "dark": pictures.is_dark(img)}

    def control(self, action):
        done = self._sources.media.control(action)
        self._wake.set()
        return done

    def status(self):
        return super().status() + f" open on={', '.join(self.open_on()) or 'nothing'}"

    def check_in(self, page, who, leaving=False):
        """A page saying it's open, or that it's closing. A connection alone
        can look fine long after a phone has gone."""
        now = time.monotonic()
        with self.changed:
            self.opened += not leaving and page not in self._pages
            self._pages = {k: v for k, v in self._pages.items()
                           if now - v[0] < GONE and k != page}
            if not leaving and len(self._pages) < MAX_PAGES:
                self._pages[page] = now, who

    def open_on(self, since=0.0):
        """A description of each open page's device. Leaves out pages that
        haven't checked in after since, a time.monotonic() value."""
        since = max(since, time.monotonic() - GONE)
        return sorted(who for at, who in list(self._pages.values()) if at > since)

    def _close(self):
        self.is_open = False
        self.shown = None
        with self.changed:
            self.changed.notify_all()   # let the open pages' threads end


WORKERS["web"] = WebWorker
