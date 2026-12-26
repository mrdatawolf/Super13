# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The control socket, $XDG_RUNTIME_DIR/super13.sock.

One-line commands:
    status                  -> ok, the version, the web server, then one line per display
    screen NAME [DISPLAY]   -> show NAME (or "auto") until the config changes,
                               on every display unless one is given
    phonecode               -> show the phone page's QR code for a minute
    reload                  -> re-read the config now
"""
import os
import socket
import sys

from .config import socket_path


def request(line, path=None):
    """Send one command to a running super13. Returns its reply, or None."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            s.connect(path or socket_path())
            s.sendall(line.encode())
            s.shutdown(socket.SHUT_WR)
            reply = b""
            while chunk := s.recv(4096):
                reply += chunk
            return reply.decode().strip() or None
    except OSError:
        return None


def open_socket(path):
    """Listen on path. Exits if another super13 already answers there."""
    if os.path.exists(path):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                probe.connect(path)
            sys.exit(f"super13: already running (socket {path})")
        except OSError:
            os.unlink(path)  # stale socket from a crash
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(path)
    os.chmod(path, 0o600)
    sock.listen(4)
    sock.setblocking(False)
    return sock


def serve(sock, command):
    """Answer the waiting connections with command(line)."""
    while True:
        try:
            conn, _ = sock.accept()
        except BlockingIOError:
            return
        with conn:
            conn.settimeout(0.5)
            try:
                data = conn.recv(1024).decode(errors="replace")
                conn.sendall((command(data.strip()) + "\n").encode())
            except OSError:
                pass
