# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The media player's current track, read over MPRIS (D-Bus).

Works with VLC and any other MPRIS player (mpv with mpv-mpris, Firefox,
Spotify, ...).
"""
import os
import re
import sys
import threading
from urllib.parse import unquote, urlparse

try:
    from gi.repository import Gio, GLib
except ImportError:  # python3-gobject missing: the screen shows a message instead
    Gio = GLib = None

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
MPRIS_PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"

POLL_TIME = 0.5       # seconds between player queries

# What control() can do, and the player's own names for it.
ACTIONS = {"playpause": "PlayPause", "previous": "Previous", "next": "Next"}


def pretty_filename(name):
    """'Blade_Runner_2049.mkv' -> 'Blade Runner 2049'."""
    base, ext = os.path.splitext(name)
    if not (1 < len(ext) <= 5):  # not a real extension (e.g. 'Mr. Robot')
        base = name
    if " " not in base:
        base = re.sub(r"[._]+", " ", base)
    return base.strip()


class Mpris:
    def __init__(self, preferred=""):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.preferred = preferred

    def _call(self, dest, path, iface, method, args, reply="(v)"):
        return self.bus.call_sync(dest, path, iface, method, args,
                                  GLib.VariantType(reply), Gio.DBusCallFlags.NONE,
                                  500, None).unpack()

    def _get(self, dest, prop):
        return self._call(dest, MPRIS_PATH, "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (PLAYER_IFACE, prop)))[0]

    def _players(self):
        names = self._call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                           "org.freedesktop.DBus", "ListNames", None, "(as)")[0]
        players = sorted(n for n in names if n.startswith(MPRIS_PREFIX))
        if self.preferred:
            want = MPRIS_PREFIX + self.preferred
            players = [p for p in players if p == want or p.startswith(want + ".")]
        return players

    def state(self):
        """Dict for the most relevant player, or None if there is none.

        Preference: a playing player, then a paused one, then any.
        """
        found = []
        for p in self._players():
            try:
                found.append((p, self._get(p, "PlaybackStatus")))
            except GLib.Error:
                pass
        if not found:
            return None
        rank = {"Playing": 0, "Paused": 1}
        player, status = min(found, key=lambda ps: rank.get(ps[1], 2))
        try:
            md = self._get(player, "Metadata")
        except GLib.Error:
            return None
        try:
            pos = self._get(player, "Position") / 1e6
        except GLib.Error:
            pos = None
        # Tidy separators left at the ends, e.g. Plex in a browser gives " - Plex".
        title = (md.get("xesam:title") or "").strip(" -_.:|")
        url = md.get("xesam:url") or ""
        filename = os.path.basename(unquote(urlparse(url).path)) if url else ""
        if not title or title == filename:
            title = pretty_filename(filename)
        artist = md.get("xesam:artist") or []
        if artist and isinstance(artist, list):
            title = f"{', '.join(artist)} - {title}"
        length = md.get("mpris:length")
        return {
            "bus_name": player,
            "player": player[len(MPRIS_PREFIX):].split(".")[0],
            "status": status,
            "title": title or "(untitled)",
            "file": filename,
            "position": pos,
            "length": length / 1e6 if length else None,
        }

    def control(self, bus_name, action):
        self._call(bus_name, MPRIS_PATH, PLAYER_IFACE, ACTIONS[action], None, "()")


class MediaSource:
    """Polls the player at most every POLL_TIME, however many displays ask."""

    def __init__(self, player=""):
        self.error = None
        self._mpris = None
        self._lock = threading.Lock()
        self._state = None
        self._polled_at = float("-inf")
        if Gio is None:
            self.error = "needs python3-gobject"
            return
        try:
            self._mpris = Mpris(player)
        except GLib.Error as e:
            self.error = "no D-Bus session"
            print(f"media: {e.message}", file=sys.stderr, flush=True)

    def get(self, now):
        """(state, when it was read). state is Mpris.state()'s dict or None;
        now and the returned time are time.monotonic() values."""
        with self._lock:
            if self._mpris is not None and now - self._polled_at >= POLL_TIME:
                self._polled_at = now
                try:
                    self._state = self._mpris.state()
                except GLib.Error as e:
                    print(f"media: D-Bus error: {e.message}", file=sys.stderr, flush=True)
                    self._state = None
            return self._state, self._polled_at

    def control(self, action):
        """Do one of ACTIONS on the player being shown. Returns whether it worked."""
        with self._lock:
            if self._mpris is None or not self._state:
                return False
            try:
                self._mpris.control(self._state["bus_name"], action)
            except GLib.Error as e:
                print(f"media: can't {action}: {e.message}", file=sys.stderr, flush=True)
                return False
            self._polled_at = float("-inf")     # look again straight away
            return True
