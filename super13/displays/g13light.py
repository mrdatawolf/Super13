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
    """The levels of the G13 lights UPower knows of, setting them to level
    unless it's None."""
    levels = []
    for path in _call(UPOWER_PATH, UPOWER, "EnumerateKbdBacklights")[0]:
        native = _call(path, "org.freedesktop.DBus.Properties", "Get",
                       GLib.Variant("(ss)", (KBD_IFACE, "NativePath")))[0]
        if os.path.basename(native).startswith(LIGHT):
            levels.append(_call(path, KBD_IFACE, "GetBrightness")[0])
            if level not in (None, levels[-1]):
                _call(path, KBD_IFACE, "SetBrightness", GLib.Variant("(i)", (level,)))
    return levels


def _sysfs(level):
    levels = []
    for path in glob.glob(f"{LEDS}/{LIGHT}*/brightness"):
        with open(path) as f:
            levels.append(int(f.read()))
        if level not in (None, levels[-1]):
            with open(path, "w") as f:
                f.write(str(level))
    return levels


def _lights(level=None):
    levels = []
    if Gio is not None:
        try:
            levels = _upower(level)
        except GLib.Error:      # no UPower, or one too old for this
            pass
    levels = levels or _sysfs(level)
    if not levels:
        raise OSError("the G13's light wasn't found")
    return levels


def brightness():
    """How bright the light is, 0 to 255. Raises OSError if that's unknown."""
    return max(_lights())


def set_brightness(level):
    """Make the light this bright, 0 to 255. Raises OSError when that isn't
    possible."""
    _lights(level)
