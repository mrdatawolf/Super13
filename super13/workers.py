# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Workers: one thread for each display."""
import sys
import threading
import time

from PIL import Image

from .displays import DISPLAYS
from .screens import COLOR_SCREENS, IDLE, LOW_RES, SCREENS, notice as notices, pick
from .screens.phonecode import PhoneCodeScreen
from .sources.notices import SECONDS, current

MIN_FRAME = 0.04        # never redraw faster than this (25 fps)
DEVICE_RETRY = 2.0      # seconds between attempts to open a display


def log(msg):
    print(f"super13: {msg}", file=sys.stderr, flush=True)


def enlarge(img, size):
    """A black and white picture in the middle of a color one of this size, as
    large as it goes with every pixel a square of the same size."""
    scale = max(1, min(size[0] // img.width, size[1] // img.height))
    big = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    out = Image.new("RGB", size)
    out.paste(big.convert("RGB"), ((size[0] - big.width) // 2, (size[1] - big.height) // 2))
    return out


class Preview:
    """An opening to play on a display, asked for on the settings page."""

    def __init__(self, settings, sources, until):
        self.settings, self.sources = settings, sources     # with only what it needs
        self.until = until          # a time.monotonic() value


class Worker(threading.Thread):
    """Runs one display until stopped. It has its own thread, so a slow, broken
    or unplugged display never holds up the others."""

    type = ""
    shows_pictures = True

    def __init__(self, name, settings, sources):
        super().__init__(name=f"display-{name}", daemon=True)
        self.label = name
        self.options = settings["displays"][name]
        self.override = None        # a screen chosen over the control socket
        self.shown = None
        self.is_open = False
        self._lock = threading.Lock()   # guards the pending settings
        self._pending = (settings, sources)
        self._wake = threading.Event()
        self._stopping = False
        self._last_error = None
        self._preview = None
        self._preview_view = None, None     # (the Preview, what this display shows it with)

    # ---------------------------------------------- called by the service

    def apply(self, settings, sources):
        """Use new settings. They replace any screen chosen over the socket."""
        with self._lock:
            self.options = settings["displays"][self.label]
            self.override = None
            self._pending = (settings, sources)
        self._wake.set()

    def show_preview(self, preview):
        """Play a Preview over the usual screen until it's over. None ends it."""
        self._preview = preview
        self._wake.set()

    def choose(self, screen):
        self._preview = None
        self.override = None if screen == self.options["screen"] else screen
        self._wake.set()

    def stop(self):
        self._stopping = True
        self._wake.set()

    @property
    def mode(self):
        return self.override or self.options["screen"]

    def status(self):
        where = self._where() if self.is_open else "none"
        return (f"{self.label}: screen={self.shown or 'none'} mode={self.mode} "
                f"type={self.type} device={where}")

    # ---------------------------------------------- the worker thread

    def _showing(self, screen):
        if screen != self.shown:
            # Taking turns isn't news.
            if not {screen, self.shown} <= set(IDLE["both"]) or self.options["idle"] != "both":
                log(f"{self.label}: showing {screen}")
            self.shown = screen

    def run(self):
        while True:
            # Clear before checking, so a stop() just after isn't missed.
            self._wake.clear()
            if self._stopping:
                break
            start = time.monotonic()
            try:
                self._take_settings()
                delay = self._step(start)
            # SystemExit too: some third-party drivers exit when a device is
            # missing, which must not end this thread.
            except (Exception, SystemExit) as e:
                self._drop(e)
                delay = DEVICE_RETRY
            self._wake.wait(max(0.0, delay - (time.monotonic() - start)))
        self._finish()
        self._close()

    def _previewing(self, now, make):
        """What make(preview) returned for the one to show now, or None. The
        usual screens are kept, so a track's own opening isn't played again."""
        preview = self._preview
        if not preview or now >= preview.until:
            self._preview_view = None, None
            return None
        if self._preview_view[0] is not preview:
            self._preview_view = preview, make(preview)
        return self._preview_view[1]

    def _take_settings(self):
        with self._lock:
            pending, self._pending = self._pending, None
        if pending:
            try:
                self._load(*pending)
            except BaseException:
                with self._lock:    # retry, unless newer settings arrived
                    self._pending = self._pending or pending
                raise

    def _drop(self, error):
        # Say why once, not on every retry.
        text = f"{type(error).__name__}: {error}"
        if self.is_open:
            log(f"{self.label}: lost the display ({text}); will keep trying")
        elif text != self._last_error:
            log(f"{self.label}: waiting for the display ({text})")
        self._last_error = text
        self._close()

    # ---------------------------------------------- for each kind of display

    def _load(self, settings, sources):
        """Start using new settings."""
        raise NotImplementedError

    def _step(self, now):
        """Do what's due. Returns seconds until the next time."""
        raise NotImplementedError

    def _finish(self):
        """Called once before the last _close()."""

    def _close(self):
        """Let go of the device. May be called when it isn't open."""

    def _where(self):
        """Where the open device is, for logs and status."""
        return self.type


class PictureWorker(Worker):
    """Draws a screen as an image and sends it to a display."""

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self.type = self.options["type"]
        self.display = DISPLAYS[self.type](self.options)
        self._screens = {}
        self._last = None           # the picture now on the display
        self._phone_code = None     # (screen, a function that says when it's done)
        self._tend_error = None

    def _where(self):
        return self.display.where()

    def show_phone_code(self, host, port, done):
        """Show the phone page's QR code until done() is true."""
        self._preview = None
        self._phone_code = PhoneCodeScreen(host, port, self.display.size, self.display.color), done
        self._wake.set()

    def choose(self, screen):
        self._phone_code = None
        super().choose(screen)

    def _step(self, now):
        """Draw if needed. Returns seconds until the next draw is due."""
        if not self.is_open:
            self.display.open()
            self.is_open = True
            self._last = self._last_error = None
            log(f"{self.label}: writing to {self.display.where()}")
        preview = self._previewing(now, self._preview_screen)
        screen = preview or self._pick(now)
        self._showing(screen.name)
        img = screen.render(now)
        opening, delay = screen.opening(now), screen.next_update(now)
        self._tend(opening)
        notice = None if opening or preview or self._phone_code else current(self._sources, now)
        if notice:
            age = now - notice.started
            img = notices.draw(notice, age, (screen.width, screen.height), img.mode != "1")
            delay = notices.next_change(age, SECONDS)
        raw = (img.mode, img.tobytes())
        if raw != self._last:
            low_res = self.display.color and img.mode == "1"
            self.display.show(enlarge(img, self.display.size) if low_res else img)
            self._last = raw
        return max(delay, MIN_FRAME)

    def _tend(self, opening):
        try:
            self.display.tend(opening)
        except Exception as e:
            if str(e) != self._tend_error:      # say it once
                self._tend_error = str(e)
                log(f"{self.label}: {e}")

    def _load(self, settings, sources):
        self._clear_on_exit = settings["clear_on_exit"]
        self._sources = sources
        self.display.options = settings["displays"][self.label]
        kinds, size = self._kinds(settings)
        old, self._screens = self._screens, {
            name: cls(settings, size, sources) for name, cls in kinds.items()}
        for s in old.values():
            s.close()

    def _kinds(self, settings):
        """(the screens that suit this display, by name, the size to draw them)"""
        color = self.display.color and not settings["eight_bit"]
        size = LOW_RES if self.display.color and not color else self.display.size
        return COLOR_SCREENS if color else SCREENS, size

    def _preview_screen(self, preview):
        kinds, size = self._kinds(preview.settings)
        return kinds["nowplaying"](preview.settings, size, preview.sources)

    def _pick(self, now):
        code = self._phone_code
        if code:
            if not code[1]():
                return code[0]
            self._phone_code = None
        return pick(self._screens, self.mode, self.options, now)

    def _finish(self):
        if self.is_open and self._clear_on_exit:
            try:
                self.display.clear()
            except Exception as e:
                log(f"{self.label}: couldn't clear: {e}")

    def _close(self):
        self.is_open = False
        self.shown = None
        try:
            self.display.close()
        except Exception as e:
            log(f"{self.label}: error while closing: {e}")


# Every value `type` can have in the config, and the worker for it.
WORKERS = dict.fromkeys(DISPLAYS, PictureWorker)
