# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A display that is a web page, for phones and tablets.

The page gets live data and draws itself, so it can use the whole screen and
colour, and has controls. Everything on it is behind a random key, which is
part of the address to open the first time and then kept in a cookie.

    /KEY            remember the key and go to /
    /, /app.js, /style.css
    /events         what to show, as server-sent events of JSON (see message())
    /art/ID         a picture from an easter egg
    /control        POST {"action": "playpause" | "previous" | "next"}
"""
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import socket
import threading
import time
from datetime import datetime
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import __version__, config, openings, pictures
from ..screens.transitions import TRANSITIONS
from ..sources.media import ACTIONS, POLL_TIME
from ..workers import WORKERS, Worker, log

DEFAULT_ADDRESS = ("0.0.0.0", 8013)
PAGES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8")}
FOLDER = os.path.dirname(os.path.abspath(__file__))
COOKIE = "super13"
KEY_LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"     # none that look alike
KEY_LENGTH = 8
MAX_CONNECTIONS = 40
KEEP_ALIVE = 10.0       # seconds between messages when nothing changes
SEEK = 1.5              # a position this many seconds off means someone skipped
ART_SIZE = (1600, 1600)

PAGE_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# SVGs have been checked, but if one is opened on its own it still can't do anything.
ART_POLICY = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def key():
    """The key that opens the page, made the first time it's needed."""
    path = os.path.join(config.CONFIG_DIR, "web-key")
    try:
        with open(path) as f:
            found = f.read().strip()
        if len(found) >= KEY_LENGTH and set(found) <= set(KEY_LETTERS):
            return found
    except FileNotFoundError:
        pass
    new = "".join(secrets.choice(KEY_LETTERS) for _ in range(KEY_LENGTH))
    os.makedirs(config.CONFIG_DIR, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(new + "\n")
    os.replace(tmp, path)
    return new


def address(device):
    """(host, port) from a display's `device`: "", "PORT" or "HOST:PORT"."""
    host, _, port = device.strip().rpartition(":")
    if not device.strip():
        return DEFAULT_ADDRESS
    if not port.isdigit() or not 0 <= int(port) <= 65535:
        raise OSError(f"`device` should be empty, a port or HOST:PORT, not {device!r}")
    return host or DEFAULT_ADDRESS[0], int(port)


def own_address():
    """This computer's address on the local network, or None."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))     # picks a route; nothing is sent
            return s.getsockname()[0]
        except OSError:
            return None


class WebWorker(Worker):
    type = "web"

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self.changed = threading.Condition()    # notified after each new state
        self.revision = 0
        self.clients = 0
        self.key = ""
        self.art = {}               # id: (content type, bytes)
        self._state = None          # what message() is made from
        self._art_for = {}          # path: description for the page, or None
        self._server = None
        self._entries = []
        self._playing_id = None
        self._opening = None        # (id, when it started)

    # ---------------------------------------------- the worker thread

    def _load(self, settings, sources):
        self._settings = settings
        self._sources = sources
        self._entries = [{**e, **openings.prepare(e)} for e in settings["nowplaying"]["eggs"]]
        self._art_for = {}
        self.art = {}

    def _step(self, now):
        if not self.is_open:
            self.key = key()
            self._server = Server(address(self.options["device"]), self)
            threading.Thread(target=self._server.serve_forever, name=f"web-{self.label}",
                             kwargs={"poll_interval": 0.2}, daemon=True).start()
            self.is_open = True
            self._last_error = None
            log(f"{self.label}: serving {self._where()} (run `super13 phone` for the address)")
        state = self._look(now)
        if state["screen"] != self.shown:
            log(f"{self.label}: showing {state['screen']}")
            self.shown = state["screen"]
        if self._differs(state):
            with self.changed:
                self._state = state
                self.revision += 1
                self.changed.notify_all()
        return POLL_TIME

    def _look(self, now):
        """Everything the page needs to know. Keys starting with _ are for
        message()."""
        c, n = self._settings["clock"], self._settings["nowplaying"]
        media, polled_at = self._sources.media.get(now)
        active = media and (media["status"] == "Playing"
                            or (n["show_paused"] and media["status"] == "Paused"))
        screen = self.mode if self.mode != "auto" else "nowplaying" if active else "clock"
        state = {
            "version": __version__,
            "screen": screen,
            "clock": {"twelve_hour": c["twelve_hour"], "seconds": c["seconds"],
                      "date": datetime.now().strftime(c["date_format"]) if c["date"] else ""},
            "note": self._sources.media.error or "",
            "media": None, "opening": None,
        }
        if not media:
            self._playing_id = self._opening = None
            return state
        entry, name = openings.find(self._entries, media)
        playing = openings.playing_id(media, entry)
        if playing != self._playing_id:
            self._playing_id = playing
            self._opening = (secrets.token_hex(4), now)
        title, panel = media["title"], None
        if entry:
            panel = {"text": name} if name else self._picture(entry["logo"])
            shown = [self._picture(entry[k]) for k in ("intro", "splash")]
            shown = [p for p in shown if p] + ([{"text": name}] if name else [])
            if shown:
                seconds = max(0.0, entry["splash_seconds"])
                _, length = TRANSITIONS.get(entry["transition"], (None, 0.0))
                state["opening"] = {
                    "id": self._opening[0], "cards": shown,
                    "ends": openings.timeline(len(shown), seconds, length),
                    "transition": entry["transition"] if length else "",
                    "length": length, "slide": openings.SLIDE_TIME if panel else 0,
                }
                state["_started"] = self._opening[1]
        if panel:
            title = openings.strip_word(
                title, openings.match_pattern(name) if name else entry["pattern"])
        state["media"] = {"title": title, "status": media["status"], "length": media["length"],
                          "panel": panel}
        state["_position"], state["_at"] = media["position"], polled_at
        return state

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

    def _where(self):
        host, port = self._server.server_address if self._server else ("", 0)
        return f"http://{host}:{port}"

    def status(self):
        return super().status() + f" open pages={self.clients}"

    def _close(self):
        self.is_open = False
        self.shown = None
        if self._server:
            server, self._server = self._server, None
            server.shutdown()
            server.server_close()
        with self.changed:
            self.changed.notify_all()   # let the open pages' threads end


class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, where, worker):
        self.worker = worker
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(where, Handler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        pass    # a phone going away mid-message is ordinary


class Handler(BaseHTTPRequestHandler):
    server_version = "super13"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 20

    def log_message(self, *args):
        pass    # requests contain the key

    def _send(self, code, kind="text/plain; charset=utf-8", body=b"", policy=PAGE_POLICY,
              cache="no-store", **headers):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", policy)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", cache)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def _is_key(self, text):
        return hmac.compare_digest(text.encode(), self.server.worker.key.encode())

    def _allowed(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            cookie = None
        if cookie and self._is_key(cookie.value):
            return True
        time.sleep(0.3)     # guessing should be slow
        self.close_connection = True
        self._send(403, body=b"To open this page, run `super13 phone` on the computer and use "
                             b"the address it shows.\n")
        return False

    def do_GET(self):
        path = self.path.partition("?")[0]
        if re.fullmatch(r"/[a-z0-9]+", path) and self._is_key(path[1:]):
            return self._send(303, Location="/", Set_Cookie=(
                f"{COOKIE}={path[1:]}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"))
        if not self._allowed():
            return None
        if path in PAGES:
            name, kind = PAGES[path]
            with open(os.path.join(FOLDER, name), "rb") as f:
                return self._send(200, kind, f.read())
        if path == "/events":
            return self._events()
        art = self.server.worker.art.get(path.removeprefix("/art/"))
        if art:
            return self._send(200, *art, policy=ART_POLICY, cache="private, max-age=86400")
        return self._send(404, body=b"Not found\n")

    def do_POST(self):
        # The header can't be sent by another website's page without asking.
        self.close_connection = True
        if not self._allowed():
            return None
        if self.path != "/control" or self.headers.get("X-Super13") != "1":
            return self._send(404, body=b"Not found\n")
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= 1000:
                raise ValueError
            action = json.loads(self.rfile.read(length))["action"]
            if action not in ACTIONS:
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            return self._send(400, body=b"Bad request\n")
        return self._send(204 if self.server.worker.control(action) else 409)

    def _events(self):
        worker = self.server.worker
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        with worker.changed:
            worker.clients += 1
        seen = -1
        try:
            while worker.is_open:
                with worker.changed:
                    worker.changed.wait_for(
                        lambda: worker.revision != seen or not worker.is_open, KEEP_ALIVE)
                    seen, message = worker.revision, worker.message()
                if message and worker.is_open:
                    self.wfile.write(b"data: " + json.dumps(message).encode() + b"\n\n")
                    self.wfile.flush()
        finally:
            with worker.changed:
                worker.clients -= 1


WORKERS["web"] = WebWorker
