# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The service: one worker thread per display, plus config and control.

A worker owns its display and its own screen objects, so a slow, broken or
unplugged display never holds up the others.
"""
import os
import selectors
import sys
import threading
import time

from . import __version__, config, control, modules
from .displays import DISPLAYS
from .screens import AUTO_ORDER, SCREENS
from .sources import Sources

MIN_FRAME = 0.04        # never redraw faster than this (25 fps)
CONFIG_CHECK = 1.0      # seconds between config file checks
DEVICE_RETRY = 2.0      # seconds between attempts to open a display
STOP_TIMEOUT = 3.0      # seconds to let the displays finish when stopping


def log(msg):
    print(f"super13: {msg}", file=sys.stderr, flush=True)


class Worker(threading.Thread):
    """Draws on one display until stopped."""

    def __init__(self, name, settings, sources):
        super().__init__(name=f"display-{name}", daemon=True)
        self.label = name
        self.options = settings["displays"][name]
        self.display = DISPLAYS[self.options["type"]](self.options)
        self.override = None        # a screen chosen over the control socket
        self.shown = None
        self.is_open = False
        self._lock = threading.Lock()   # guards the pending settings
        self._pending = (settings, sources)
        self._wake = threading.Event()
        self._stopping = False
        self._screens = {}
        self._last = None           # the picture now on the display
        self._last_error = None

    # ---------------------------------------------- called by the service

    def apply(self, settings, sources):
        """Use new settings. They replace any screen chosen over the socket."""
        with self._lock:
            self.options = settings["displays"][self.label]
            self.override = None
            self._pending = (settings, sources)
        self._wake.set()

    def choose(self, screen):
        self.override = None if screen == self.options["screen"] else screen
        self._wake.set()

    def stop(self):
        self._stopping = True
        self._wake.set()

    @property
    def mode(self):
        return self.override or self.options["screen"]

    def status(self):
        where = self.display.where() if self.is_open else "none"
        return (f"{self.label}: screen={self.shown or 'none'} mode={self.mode} "
                f"type={self.display.type} device={where}")

    # ---------------------------------------------- the worker thread

    def run(self):
        while True:
            # Clear before checking, so a stop() just after isn't missed.
            self._wake.clear()
            if self._stopping:
                break
            start = time.monotonic()
            try:
                delay = self._step(start)
            # SystemExit too: some third-party drivers exit when a device is
            # missing, which must not end this thread.
            except (Exception, SystemExit) as e:
                self._drop(e)
                delay = DEVICE_RETRY
            self._wake.wait(max(0.0, delay - (time.monotonic() - start)))
        if self.is_open:
            try:
                if self._clear_on_exit:
                    self.display.clear()
            except Exception as e:
                log(f"{self.label}: couldn't clear: {e}")
        self._close()

    def _step(self, now):
        """Draw if needed. Returns seconds until the next draw is due."""
        with self._lock:
            pending, self._pending = self._pending, None
        if pending:
            try:
                self._load(*pending)
            except BaseException:
                with self._lock:    # retry, unless newer settings arrived
                    self._pending = self._pending or pending
                raise
        if not self.is_open:
            self.display.open()
            self.is_open = True
            self._last = self._last_error = None
            log(f"{self.label}: writing to {self.display.where()}")
        screen = self._pick(now)
        if screen.name != self.shown:
            log(f"{self.label}: showing {screen.name}")
            self.shown = screen.name
        img = screen.render(now)
        raw = (img.mode, img.tobytes())
        if raw != self._last:
            self.display.show(img)
            self._last = raw
        return max(screen.next_update(now), MIN_FRAME)

    def _load(self, settings, sources):
        self._clear_on_exit = settings["clear_on_exit"]
        old, self._screens = self._screens, {
            name: cls(settings, self.display.size, sources) for name, cls in SCREENS.items()}
        for s in old.values():
            s.close()

    def _pick(self, now):
        mode = self.mode
        if mode != "auto":
            return self._screens[mode]
        for name in AUTO_ORDER[:-1]:
            if self._screens[name].wants_focus(now):
                return self._screens[name]
        return self._screens[AUTO_ORDER[-1]]

    def _drop(self, error):
        # Say why once, not on every retry.
        text = f"{type(error).__name__}: {error}"
        if self.is_open:
            log(f"{self.label}: lost the display ({text}); will keep trying")
        elif text != self._last_error:
            log(f"{self.label}: waiting for the display ({text})")
        self._last_error = text
        self._close()

    def _close(self):
        self.is_open = False
        self.shown = None
        try:
            self.display.close()
        except Exception as e:
            log(f"{self.label}: error while closing: {e}")


class Service:
    def __init__(self, config_path=config.CONFIG_PATH, screen=None):
        self.config_path = config_path
        self.workers = {}
        self.retired = []           # workers told to stop by a config change
        self._stamp = None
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
        if self._read_stamp() != self._stamp:
            self.load()

    def load(self):
        self._stamp = self._read_stamp()
        settings, problems = config.load(self.config_path)
        wanted = {}
        for name, d in settings["displays"].items():
            if d["type"] not in DISPLAYS:
                problems.append(f"displays.{name}: unknown type {d['type']!r}; ignored "
                                f"(choose from: {', '.join(DISPLAYS)})")
                continue
            if d["screen"] != "auto" and d["screen"] not in SCREENS:
                problems.append(f"displays.{name}: unknown screen {d['screen']!r}; using auto "
                                f"(choose from: auto, {', '.join(SCREENS)})")
                d["screen"] = "auto"
            if d["enabled"]:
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
                self.workers[name] = Worker(name, settings, sources)
                self.workers[name].start()
        log(f"config loaded from {self.config_path} "
            f"(displays: {', '.join(self.workers) or 'none'}; easter eggs from modules: {len(entries)})")

    def command(self, line):
        parts = line.split()
        if not parts:
            return "error empty command"
        cmd, rest = parts[0], parts[1:]
        if cmd == "status" and not rest:
            return "\n".join(["ok", f"super13 {__version__}", *(w.status() for w in self.workers.values())])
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
        if cmd == "reload" and not rest:
            self.load()
            return "ok"
        return f"error unknown command {line!r}"

    def stop(self):
        workers = [*self.workers.values(), *self.retired]
        for w in workers:
            w.stop()
        deadline = time.monotonic() + STOP_TIMEOUT
        for w in workers:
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
