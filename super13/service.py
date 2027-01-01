# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The service: runs a worker for each display, and handles config and control."""
import os
import selectors
import time

from . import __version__, config, control, keyboard, modules, mouse, web  # noqa: F401 (some add workers)
from .screens import IDLE, SCREENS
from .sources import Sources
from .usb import Usb
from .web.server import Site, own_address
from .workers import WORKERS, log

CONFIG_CHECK = 1.0      # seconds between config file checks
PHONE_CODE_TIME = 60.0  # seconds to show the phone page's QR code
RELEASE_TIME = 90.0     # seconds to leave a device alone when asked to
STOP_TIMEOUT = 3.0      # seconds to let the displays finish when stopping


class Service:
    def __init__(self, config_path=config.CONFIG_PATH, screen=None):
        self.config_path = config_path
        self.workers = {}
        self.retired = []           # workers told to stop by a config change
        self._stamp = None
        self._released = None       # (display type, until when): see release()
        self.site = Site(self)
        self.usb = Usb(self.site)
        self.load()
        if screen:
            for w in self.workers.values():
                w.choose(screen)

    def _read_stamp(self):
        """Changes whenever the config or a module does."""
        try:
            mtime = os.stat(self.config_path).st_mtime_ns
        except OSError:
            mtime = None
        return mtime, modules.stamp()

    def check_config(self):
        done = self._released and time.monotonic() > self._released[1]
        if done:
            self._released = None
        if done or self._read_stamp() != self._stamp:
            self.load()
        self.site.check()       # tries again if the port was taken

    def load(self):
        self._stamp = self._read_stamp()
        released = self._released and time.monotonic() < self._released[1] and self._released[0]
        settings, problems = config.load(self.config_path)
        wanted = {}
        for name, d in settings["displays"].items():
            if d["type"] not in WORKERS:
                problems.append(f"displays.{name}: unknown type {d['type']!r}; ignored "
                                f"(choose from: {', '.join(WORKERS)})")
                continue
            if d["screen"] != "auto" and d["screen"] not in SCREENS:
                problems.append(f"displays.{name}: unknown screen {d['screen']!r}; using auto "
                                f"(choose from: auto, {', '.join(SCREENS)})")
                d["screen"] = "auto"
            if d["idle"] not in IDLE:
                problems.append(f"displays.{name}: unknown idle {d['idle']!r}; using clock "
                                f"(choose from: {', '.join(IDLE)})")
                d["idle"] = "clock"
            if d["type"] == "web":
                if d["device"]:
                    problems.append(f"displays.{name}: `device` isn't used; the port is now "
                                    "`port` under [web]")
                    d["device"] = ""
                if d["enabled"] and any(w["type"] == "web" for w in wanted.values()):
                    problems.append(f"displays.{name}: there can only be one web display; ignored")
                    continue
            if d["enabled"] and d["type"] != released:
                wanted[name] = d
        for p in problems:
            log(f"config: {p}")
        entries, problems = modules.load(choices=settings["modules"])
        for p in problems:
            log(f"modules: {p}")
        # The config's own entries are tried first.
        settings["nowplaying"]["eggs"] += entries

        sources = Sources(settings)
        for name, w in list(self.workers.items()):
            d = wanted.get(name)
            if d is None or (d["type"], d["device"]) != (w.options["type"], w.options["device"]):
                w.stop()
                w.join(STOP_TIMEOUT)    # so a replacement can open the device
                if w.is_alive():
                    self.retired.append(w)
                del self.workers[name]
            else:
                w.apply(settings, sources)
        for name in wanted:
            if name not in self.workers:
                self.workers[name] = WORKERS[wanted[name]["type"]](name, settings, sources)
                self.workers[name].start()
        self.site.apply(settings)
        self.usb.apply(settings)
        log(f"config loaded from {self.config_path} "
            f"(displays: {', '.join(self.workers) or 'none'}; easter eggs from modules: {len(entries)})")

    def release(self, kind):
        """Let go of displays of this type for a while, so that something else
        can use the device. A reload ends it."""
        self._released = kind, time.monotonic() + RELEASE_TIME
        self.load()

    def show_phone_code(self):
        """Put the phone page's QR code on every display, and on devices that
        already have the page open, until another one opens it or the time is
        up. Returns whether there was anywhere to put it."""
        page, host = self.site.display(), own_address()
        if not (page and host):
            return False
        workers = [w for w in self.workers.values() if w.shows_pictures]
        until, before = time.monotonic() + PHONE_CODE_TIME, page.opened

        def done():
            return (time.monotonic() > until or page.opened != before
                    or self.site.display() is not page)
        for w in workers:
            w.show_phone_code(host, self.site.port, done)
        return any(w is not page or page.open_on() for w in workers)

    def show_preview(self, preview):
        """Play a Preview on every display that shows pictures; None ends it.
        Returns the types of those that are connected, or open on a device."""
        workers = [w for w in list(self.workers.values()) if w.shows_pictures]
        for w in workers:
            w.show_preview(preview)
        return [w.type for w in workers if w.is_open and (w.type != "web" or w.open_on())]

    def command(self, line):
        parts = line.split()
        if not parts:
            return "error empty command"
        cmd, rest = parts[0], parts[1:]
        if cmd == "status" and not rest:
            return "\n".join(["ok", f"super13 {__version__}", self.site.status(),
                              *([f"usb: {self.usb.message}"] if self.usb.enabled else []),
                              *(w.status() for w in self.workers.values())])
        if cmd == "screen" and len(rest) in (1, 2):
            name = rest[0]
            if name != "auto" and name not in SCREENS:
                return f"error unknown screen {name!r} (choose from: auto, {', '.join(SCREENS)})"
            if len(rest) == 2 and rest[1] not in self.workers:
                return f"error no display {rest[1]!r} (running: {', '.join(self.workers) or 'none'})"
            chosen = [self.workers[rest[1]]] if len(rest) == 2 else list(self.workers.values())
            for w in chosen:
                w.choose(name)
            return "\n".join(["ok", *(f"{w.label}: mode={w.mode}" for w in chosen)])
        if cmd == "phonecode" and not rest:
            return "ok" if self.show_phone_code() else "error nowhere to show it"
        if cmd == "release" and len(rest) == 1 and rest[0] in WORKERS:
            self.release(rest[0])
            return "ok"
        if cmd == "reload" and not rest:
            self._released = None
            self.load()
            return "ok"
        return f"error unknown command {line!r}"

    def stop(self):
        self.usb.stop()
        self.site.close()
        workers = [*self.workers.values(), *self.retired]
        for w in workers:
            w.stop()
        deadline = time.monotonic() + STOP_TIMEOUT
        for w in [*workers, *([self.usb] if self.usb.is_alive() else [])]:
            w.join(max(0.0, deadline - time.monotonic()))


def run(config_path=config.CONFIG_PATH, screen=None, sock_path=None):
    """Run until interrupted. sock_path None means no control socket."""
    sock = control.open_socket(sock_path) if sock_path else None
    sel = selectors.DefaultSelector()
    if sock:
        sel.register(sock, selectors.EVENT_READ)
    service = None
    log(f"version {__version__}")
    try:
        service = Service(config_path, screen)
        while True:
            if sel.select(timeout=CONFIG_CHECK):
                control.serve(sock, service.command)
            service.check_config()
    except KeyboardInterrupt:
        pass
    finally:
        if service:
            service.stop()
        if sock:
            sock.close()
            try:
                os.unlink(sock_path)
            except OSError:
                pass
        log("stopped")
