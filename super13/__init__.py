# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Super13: put a clock, now playing and more on small displays."""
import os


def _read_version():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSION.txt")
    try:
        with open(path) as f:
            return f.read().strip() or "unknown"
    except OSError:
        return "unknown"


# Read once, so a running service keeps reporting the version it started with.
__version__ = _read_version()
