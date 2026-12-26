# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The phone page over a USB cable, for Android phones.

`adb reverse` makes the phone's own http://localhost:PORT lead to this
computer. It needs no network, and because the address is localhost the
browser lets the page keep the screen on.

adb is only run while a phone with USB debugging turned on is plugged in,
which the kernel can tell us without it.
"""
import glob
import os
import re
import shutil
import subprocess
import threading
import time

from .workers import log

CHECK = 3.0             # seconds between looks at what's plugged in
SETTLE = 12.0           # seconds to give a page that's already open to check in
WAKE = 5.0              # seconds to give one that was in the background
TIMEOUT = 15            # starting adb's own service can take a few seconds
DEBUGGING = "ff4201"    # the USB class, subclass and protocol of Android debugging
PLACES = ("/home/linuxbrew/.linuxbrew/bin", "~/.local/bin", "~/platform-tools",
          "~/Android/Sdk/platform-tools")

NEEDS_ADB = ("adb isn't installed. With Homebrew: brew install --cask android-platform-tools. "
             "On Fedora: sudo dnf install android-tools")
WAITING = "No phone found. Plug one in and turn on USB debugging in its developer options"


class AdbError(Exception):
    """adb didn't do what it was asked. The text says why."""


def plugged_in(root="/sys/bus/usb/devices"):
    """Whether any USB device offers Android debugging."""
    for folder in glob.glob(os.path.join(glob.escape(root), "*:*")):
        try:
            found = ""
            for name in ("Class", "SubClass", "Protocol"):
                with open(os.path.join(folder, f"bInterface{name}")) as f:
                    found += f.read().strip()
        except OSError:
            continue
        if found == DEBUGGING:
            return True
    return False


def find_adb():
    return shutil.which("adb") or shutil.which(
        "adb", path=os.pathsep.join(os.path.expanduser(p) for p in PLACES))


def adb(*args):
    path = find_adb()
    if not path:
        raise AdbError(NEEDS_ADB)
    try:
        done = subprocess.run([path, *args], capture_output=True, text=True, timeout=TIMEOUT,
                              stdin=subprocess.DEVNULL, errors="replace")
    except subprocess.TimeoutExpired:
        raise AdbError("adb isn't answering") from None
    except OSError as e:
        raise AdbError(f"can't run adb: {e.strerror}") from e
    if done.returncode:
        lines = (done.stderr or done.stdout).strip().splitlines()
        raise AdbError(lines[-1] if lines else "adb failed")
    return done.stdout


def phones():
    """[(serial, state, name)] for each phone on a cable."""
    found = []
    for line in adb("devices", "-l").splitlines():
        # SERIAL  device usb:3-1 product:x model:Pixel_8 device:y transport_id:1
        match = re.match(r"(\S+)\s+(.*?)\s*\busb:\S+(.*)", line)
        if match:
            model = re.search(r"\bmodel:(\S+)", match[3])
            found.append((match[1], match[2].split(";")[0].strip(),
                          model[1].replace("_", " ") if model else "Android phone"))
    return found


class Usb(threading.Thread):
    """Connects phones as they're plugged in. Has its own thread, as adb can
    be slow."""

    def __init__(self, site):
        super().__init__(name="usb", daemon=True)
        self.site = site
        self.enabled = self.open_page = False
        self.port = 0
        self.message = "Off"
        self._connected = {}        # serial: the port it's connected to
        self._opened = {}           # serial: the address last opened there
        self._wake = threading.Event()
        self._stopping = False

    def apply(self, settings):
        self.enabled, self.open_page = settings["usb"]["enabled"], settings["usb"]["open_page"]
        self.port = settings["web"]["port"]
        if self.enabled and not self.is_alive() and not self._stopping:
            self.start()
        self._wake.set()

    def stop(self):
        self._stopping = True
        self._wake.set()

    def run(self):
        while not self._stopping:
            self._wake.clear()
            try:
                message = self.look()
            except AdbError as e:
                message = str(e)
            except Exception as e:      # this thread must keep going
                message = f"{type(e).__name__}: {e}"
            if message != self.message:
                log(f"usb: {message}")
                self.message = message
            self._wake.wait(CHECK)
        self._disconnect()

    def look(self):
        """Connect what's plugged in. Returns how things are, for people."""
        if not self.enabled or not self.site.display():
            self._disconnect()
            return "Off" if not self.enabled else "Waiting for the phone page to be turned on"
        if not plugged_in():
            self._connected.clear()
            return WAITING if find_adb() else NEEDS_ADB
        said, port, present = [], self.port, phones()
        for serial in set(self._connected) - {p[0] for p in present}:
            del self._connected[serial]
        for serial, state, name in present:
            if state == "device":
                try:
                    self._connect(serial, port, name)
                    said.append(f"Connected to {name}")
                except AdbError as e:
                    self._connected.pop(serial, None)
                    said.append(f"Can't connect to {name}: {e}")
            elif state == "unauthorized":
                said.append("Look at the phone, and allow USB debugging from this computer")
            elif state.startswith("no permissions"):
                said.append("This account isn't allowed to use the phone. Unplug it and plug it "
                            "in again; if that doesn't help, install android-udev-rules")
            else:
                said.append("Waiting for the phone to answer")
        return "; ".join(said) or "Waiting for the phone to answer"

    def _connect(self, serial, port, name):
        rule = f"tcp:{port} tcp:{port}"
        if self._connected.get(serial) == port and rule in adb("-s", serial, "reverse", "--list"):
            return
        old = self._connected.get(serial)
        if old and old != port:
            self._remove(serial, old)
        since = time.monotonic()    # pages seen before this may be gone
        adb("-s", serial, "reverse", *rule.split())
        self._connected[serial] = port
        if not self.open_page:
            return
        # The page may be open from last time, and will find its way back.
        if self._page_opens(SETTLE, since):
            return
        # Android pauses pages in the background. Given an address it already
        # has in a tab, a browser may only show that tab: enough to wake a page
        # that was paused, but not one that failed to load.
        old = self._opened.get(serial, "")
        if old.startswith(f"http://localhost:{port}/"):
            self._show(serial, old)
            if self._page_opens(WAKE, since):
                log(f"usb: brought the page back on {name}")
                return
        # So a new page needs a new address.
        self._opened[serial] = f"http://localhost:{port}/?usb={time.time_ns() // 1_000_000}"
        self._show(serial, self._opened[serial])
        log(f"usb: opened the page on {name}")

    def _show(self, serial, address):
        if self.enabled and not self._stopping and self.site.display():
            # The application_id asks for one tab to be reused.
            adb("-s", serial, "shell", "am", "start", "-a", "android.intent.action.VIEW",
                "-d", address, "--es", "com.android.browser.application_id", "super13")

    def _page_opens(self, seconds, since):
        """Wait for a page to check in after since. Returns whether one did, or
        whether it's no longer wanted."""
        until = time.monotonic() + seconds
        while not self._page_open(since):
            if self._stopping or not self.enabled:
                return True
            if time.monotonic() >= until:
                return False
            time.sleep(0.25)
        return True

    def _page_open(self, since):
        worker = self.site.display()
        return bool(worker) and any("over USB" in who for who in worker.open_on(since))

    def _remove(self, serial, port):
        try:
            adb("-s", serial, "reverse", "--remove", f"tcp:{port}")
        except AdbError:
            pass        # unplugged

    def _disconnect(self):
        for serial, port in self._connected.items():
            self._remove(serial, port)
        self._connected.clear()
