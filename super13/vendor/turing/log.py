# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Replaces upstream's library/log.py, which changes the locale and writes a
log.log file into the current folder as soon as it's imported."""
import logging

logger = logging.getLogger("super13.turing")
