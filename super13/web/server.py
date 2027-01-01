# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The web server, for the phone display and the settings page.

    /, /app.js, /style.css, ...    the display
    /events         what to show, as server-sent events of JSON
    /art/ID         a picture from an easter egg
    /control        POST {"action": "playpause" | "previous" | "next"}
    /open           POST {"page": ID} every 10 seconds while the display is open

    /setup, /setup.js, /setup.css   the settings page
    /settings       GET the settings, or POST changes (see setup.py)
    /qr.svg         a QR code of the display's address
    /modules        the easter-egg modules (see eggs.py)
    /preview        the display, playing one opening: ?module=NAME or ?title=TEXT
                    POST {"module": NAME} or {"title": TEXT} to play it on the
                    connected displays, or {"stop": true}
    /preview.json, /preview.gif     what it shows, and the same on the G13

It only listens while the display or the settings page is turned on. Anyone on
the local network can use what's on; other websites open in the same browser
can't (see _from_here).
"""
import errno
import ipaddress
import json
import os
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from .. import config, moduleshare, qr
from ..sources.media import ACTIONS
from ..workers import log
from . import eggs, setup

LISTEN = "0.0.0.0"
FOLDER = os.path.dirname(os.path.abspath(__file__))
HTML, JS, CSS = (f"text/{kind}; charset=utf-8" for kind in ("html", "javascript", "css"))
DISPLAY_PAGES = {"/": ("index.html", HTML), "/app.js": ("app.js", JS), "/effects.js": ("effects.js", JS),
                 "/rain.js": ("rain.js", JS), "/lightning.js": ("lightning.js", JS),
                 "/blossoms.js": ("blossoms.js", JS),
                 "/kunai.js": ("kunai.js", JS), "/webbing.js": ("webbing.js", JS),
                 "/sand.js": ("sand.js", JS), "/speed.js": ("speed.js", JS),
                 "/beam.js": ("beam.js", JS), "/pullback.js": ("pullback.js", JS),
                 "/inscription.js": ("inscription.js", JS), "/katana.js": ("katana.js", JS), "/trunk.js": ("trunk.js", JS),
                 "/montage.js": ("montage.js", JS), "/breath.js": ("breath.js", JS),
                 "/gust.js": ("gust.js", JS), "/overwrite.js": ("overwrite.js", JS),
                 "/slime.js": ("slime.js", JS), "/car.svg": ("car.svg", "image/svg+xml"),
                 "/hero-leap.svg": ("hero-leap.svg", "image/svg+xml"),
                 "/hero-shoot.svg": ("hero-shoot.svg", "image/svg+xml"),
                 "/style.css": ("style.css", CSS)}
SETUP_PAGES = {"/setup": ("setup.html", HTML), "/setup.js": ("setup.js", JS),
               "/setup.css": ("setup.css", CSS)}
SETUP_DATA = ("/settings", "/qr.svg", "/modules", "/modules.zip", "/preview", "/preview.json", "/preview.gif")
MAX_CONNECTIONS = 40
MAX_BODY = 4000
KEEP_ALIVE = 10.0       # seconds between messages when nothing changes
LOCAL_NAMES = (".local", ".lan", ".home", ".internal", ".localdomain", ".home.arpa")

PAGE_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# The settings page shows previews in a frame, and the G13's as a blob.
SETUP_POLICY = PAGE_POLICY.replace("data:;", "data: blob:; frame-src 'self';")
PREVIEW_POLICY = PAGE_POLICY.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
# SVGs have been checked, but if one is opened on its own it still can't do anything.
ART_POLICY = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def own_address():
    """This computer's address on the local network, or None."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))     # picks a route; nothing is sent
            return s.getsockname()[0]
        except OSError:
            return None


def port_problem(port, error):
    if error.errno == errno.EADDRINUSE:
        return f"port {port} is being used by another program"
    if error.errno == errno.EACCES:
        return f"port {port} isn't allowed; use 1024 or higher"
    return f"can't use port {port}: {error.strerror or error}"


def try_port(port):
    """Why the port can't be used, or None."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((LISTEN, port))
            s.listen(1)
        except OSError as e:
            return port_problem(port, e)
    return None


class Site:
    """Runs the server when there's something to serve. Its methods are called
    from the service's thread, apart from display()."""

    def __init__(self, service):
        self.service = service
        self.port = 0
        self.first_run = False
        self.settings_on = False
        self.problem = None
        self._server = None
        self._art = {}              # for previews
        self._art_lock = threading.Lock()

    def keep_art(self, art, most):
        with self._art_lock:
            kept = {**{k: v for k, v in self._art.items() if k not in art}, **art}
            self._art = dict(list(kept.items())[-most:])

    def art(self, ident):
        worker = self.display()
        return (worker and (worker.art.get(ident) or worker.preview_art.get(ident))) or self._art.get(ident)

    def display(self):
        """The web display's worker, or None."""
        return next((w for w in list(self.service.workers.values()) if w.type == "web"), None)

    def apply(self, settings):
        self.port = settings["web"]["port"]
        self.first_run = settings["first_run"]
        self.settings_on = settings["web"]["settings"] or self.first_run
        self.check()

    def check(self):
        """Start, stop or move the server as needed."""
        wanted = self.settings_on or self.display() is not None
        if self._server and (not wanted or self._server.wanted_port != self.port):
            self.close()
        if not wanted:
            self.problem = None
        elif not self._server:
            try:
                self._server = Server(self.port, self)
            except OSError as e:
                problem = port_problem(self.port, e)
                if problem != self.problem:
                    log(f"web: {problem}; will keep trying. "
                        "To change it: super13 settings --port NUMBER")
                self.problem = problem
                return
            self.problem = None
            threading.Thread(target=self._server.serve_forever, name="web",
                             kwargs={"poll_interval": 0.2}, daemon=True).start()
            log(f"web: serving {self.address()}")
            if self.first_run:
                log(f"web: first run: set up super13 at {self.address()}setup")

    def address(self):
        return f"http://{own_address() or 'localhost'}:{self.port}/"

    def status(self):
        if self._server:
            return f"web: {self.address()} settings page={'on' if self.settings_on else 'off'}"
        if self.problem:
            return f"web: {self.problem}"
        return "web: off"

    def close(self):
        if self._server:
            server, self._server = self._server, None
            server.running = False
            server.shutdown()
            server.server_close()
            worker = self.display()
            if worker:
                with worker.changed:
                    worker.changed.notify_all()     # let the open pages' threads end


class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_port = False    # sharing the port with another program would hide the problem

    def __init__(self, port, site):
        self.site = site
        self.wanted_port = port
        self.running = True
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__((LISTEN, port), Handler)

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
        pass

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

    def _json(self, code, data):
        self._send(code, "application/json", json.dumps(data).encode())

    def _file(self, name, kind, policy=PAGE_POLICY):
        with open(os.path.join(FOLDER, name), "rb") as f:
            self._send(200, kind, f.read(), policy)

    def _settings_page(self, path):
        site = self.server.site
        if not site.settings_on:
            return self._send(403, body=b"The settings page is off. To turn it on, run this "
                                        b"on the computer:\n\n    super13 settings on\n")
        if path == "/settings":
            return self._json(200, setup.view(site))
        if path == "/qr.svg":
            site.service.show_phone_code()      # on the G13 too
            return self._send(200, "image/svg+xml", qr.svg(site.address()).encode(), ART_POLICY)
        if path == "/modules":
            return self._json(200, eggs.view(site.service.config_path))
        if path == "/modules.zip":
            try:
                data, _, _ = moduleshare.pack(choices=config.load(site.service.config_path)[0]["modules"])
            except (moduleshare.ShareError, OSError) as e:
                return self._send(404, body=f"{e}\n".encode())
            return self._send(200, "application/zip", data,
                              Content_Disposition=f'attachment; filename="{moduleshare.file_name()}"')
        if path == "/preview":
            return self._file(*DISPLAY_PAGES["/"], PREVIEW_POLICY)
        if path in SETUP_PAGES:
            return self._file(*SETUP_PAGES[path], SETUP_POLICY)
        query = parse_qs(self.path.partition("?")[2])
        wanted = [query.get(k, [""])[0] for k in ("module", "title")]
        try:
            if path == "/preview.json":
                return self._json(200, eggs.phone(site, *wanted))
            return self._send(200, "image/gif", eggs.g13(site, *wanted))
        except eggs.NoPreview as e:
            return self._json(404, {"error": str(e)})

    def _from_here(self):
        """Whether the address used is a local one. A website could point its
        own name at this computer to get around the browser's rules, but then
        the name it uses gives it away."""
        host = self.headers.get("Host", "")
        name = host[1:].partition("]")[0] if host.startswith("[") else host.partition(":")[0]
        name = name.lower().rstrip(".")
        try:
            ipaddress.ip_address(name)
            return True
        except ValueError:
            return bool(name) and ("." not in name or name.endswith(LOCAL_NAMES))

    def _who(self):
        """The kind of device asking, and its address."""
        agent, address = self.headers.get("User-Agent", ""), self.client_address[0]
        kind = next((name for word, name in (("iPhone", "iPhone"), ("iPad", "iPad"),
                                             ("Android", "Android")) if word in agent), "browser")
        if address == "127.0.0.1" and kind == "Android":
            return "Android over USB"       # see usb.py
        return f"{kind} on this computer" if address in ("127.0.0.1", own_address()) \
            else f"{kind} at {address}"

    def _refused(self):
        if self._from_here():
            return False
        self.close_connection = True
        self._send(403, body=b"Use this computer's own name or IP address.\n")
        return True

    def do_GET(self):
        if self._refused():
            return None
        site, path = self.server.site, self.path.partition("?")[0]
        worker = site.display()
        if path in SETUP_PAGES or path in SETUP_DATA:
            return self._settings_page(path)
        if path == "/" and not worker:
            if site.settings_on:
                return self._send(303, Location="/setup")
            return self._send(404, body=b"The phone page is off.\n")
        if path in DISPLAY_PAGES:
            return self._file(*DISPLAY_PAGES[path])
        if path == "/events" and worker:
            return self._events(worker)
        art = site.art(path.removeprefix("/art/"))
        if art:
            return self._send(200, *art, policy=ART_POLICY, cache="private, max-age=86400")
        return self._send(404, body=b"Not found\n")

    def do_POST(self):
        self.close_connection = True
        if self._refused():
            return None
        site, worker = self.server.site, self.server.site.display()
        # The header can't be sent by another website's page without asking.
        if self.path in ("/modules.zip", "/modules.zip?replace=1") and self.headers.get("X-Super13") == "1":
            return self._import(site)
        if self.path not in ("/control", "/open", "/settings", "/preview") or self.headers.get("X-Super13") != "1":
            return self._send(404, body=b"Not found\n")
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= MAX_BODY:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self._send(400, body=b"Bad request\n")
        if self.path == "/settings":
            if not site.settings_on:
                return self._json(403, {"error": "The settings page is off."})
            try:
                setup.change(site, data)
            except (setup.Refused, config.ConfigError) as e:
                return self._json(400, {"error": str(e)})
            return self._json(200, setup.view(site))
        if self.path == "/preview":
            return self._preview(site, data)
        if self.path == "/open":
            page = data.get("page")
            if not isinstance(page, str) or not re.fullmatch(r"[a-z0-9]{6,32}", page):
                return self._send(400, body=b"Bad request\n")
            if worker:
                worker.check_in(page, self._who(), data.get("leaving") is True)
            return self._send(204 if worker else 409)
        if data.get("action") not in ACTIONS:
            return self._send(400, body=b"Bad request\n")
        return self._send(204 if worker and worker.control(data["action"]) else 409)

    def _preview(self, site, data):
        if not site.settings_on:
            return self._json(403, {"error": "The settings page is off."})
        if data.get("stop") is True:
            site.service.show_preview(None)
            return self._json(200, {"displays": []})
        wanted = [data.get(k, "") for k in ("module", "title")]
        if not all(isinstance(w, str) for w in wanted):
            return self._send(400, body=b"Bad request\n")
        try:
            return self._json(200, {"displays": eggs.on_displays(site, *wanted)})
        except eggs.NoPreview as e:
            return self._json(404, {"error": str(e)})

    def _import(self, site):
        if not site.settings_on:
            return self._json(403, {"error": "The settings page is off."})
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or not 0 < int(length[:12]) <= moduleshare.MAX_ZIP:
            return self._json(413, {"error": f"The file should be under {moduleshare.MAX_ZIP >> 20} MB."})
        data = self.rfile.read(int(length))
        try:
            return self._json(200, moduleshare.unpack(data, self.path.endswith("?replace=1"),
                                                      site.service.config_path))
        except (moduleshare.ShareError, OSError) as e:
            return self._json(400, {"error": f"Nothing was added: {e}"})

    def _events(self, worker):
        server = self.server

        def ended():
            return not (server.running and worker.is_open)
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        seen = -1
        while not ended():
            with worker.changed:
                worker.changed.wait_for(lambda: worker.revision != seen or ended(), KEEP_ALIVE)
                seen, message = worker.revision, worker.message()
            if message and not ended():
                self.wfile.write(b"data: " + json.dumps(message).encode() + b"\n\n")
                self.wfile.flush()
