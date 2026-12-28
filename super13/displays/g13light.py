# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The brightness of the G13's light, which is behind both the LCD and the keys.

Only root may write to the kernel's file for it, but UPower lets the person at
the computer change it over D-Bus. The file is tried when UPower can't help,
for systems with a udev rule that opens it up.
"""
import glob
import os

try:
    from gi.repository import Gio, GLib
except ImportError:  # python3-gobject missing
    Gio = GLib = None

LEDS = "/sys/class/leds"
LIGHT = "g13:rgb:kbd_backlight"     # the kernel adds _1 and so on for more G13s
UPOWER = "org.freedesktop.UPower"
UPOWER_PATH = "/org/freedesktop/UPower"
KBD_IFACE = "org.freedesktop.UPower.KbdBacklight"
TIMEOUT_MS = 500


def _call(path, iface, method, args=None):
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    return bus.call_sync(UPOWER, path, iface, method, args, None,
                         Gio.DBusCallFlags.NONE, TIMEOUT_MS, None).unpack()


def _upower(level):
    """Set every G13 light UPower knows of. Returns how many there were."""
    found = 0
    for path in _call(UPOWER_PATH, UPOWER, "EnumerateKbdBacklights")[0]:
        native = _call(path, "org.freedesktop.DBus.Properties", "Get",
                       GLib.Variant("(ss)", (KBD_IFACE, "NativePath")))[0]
        if not os.path.basename(native).startswith(LIGHT):
            continue
        found += 1
        if _call(path, KBD_IFACE, "GetBrightness")[0] != level:
            _call(path, KBD_IFACE, "SetBrightness", GLib.Variant("(i)", (level,)))
    return found


def _sysfs(level):
    paths = glob.glob(f"{LEDS}/{LIGHT}*/brightness")
    if not paths:
        raise OSError("the G13's light wasn't found")
    for path in paths:
        with open(path) as f:
            now = int(f.read())
        if now != level:
            with open(path, "w") as f:
                f.write(str(level))


def set_brightness(level):
    """Make the light this bright, 0 to 255, if it isn't already. Raises
    OSError when that isn't possible."""
    if Gio is not None:
        try:
            if _upower(level):
                return
        except GLib.Error:      # no UPower, or one too old for this
            pass
    _sysfs(level)
