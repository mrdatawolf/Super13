# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A Razer keyboard whose lights join in with easter eggs.

It uses the files that OpenRazer's kernel driver has for each keyboard; its
background service isn't needed. The lights are only touched during an
opening, and afterwards get the lighting chosen in the settings.
"""
import glob
import os

from . import lights, openings
from .lightworker import LightWorker, rgb
from .workers import WORKERS

DRIVER = "/sys/bus/hid/drivers/razerkbd"
ROWS, COLUMNS = 6, 22
FRAME_TIME = 0.06       # sending one takes a Cynosa Chroma 0.055 seconds


def find():
    """The folder with the lights' files, or None."""
    return next((os.path.dirname(p) for p in sorted(glob.glob(f"{DRIVER}/*/matrix_custom_frame"))), None)


class KeyboardWorker(LightWorker):
    type = "razer"

    def __init__(self, name, settings, sources):
        super().__init__(name, settings, sources)
        self._folder = None
        self._after = None          # the lighting to go back to

    def _write(self, name, data):
        # One write() is one command to the driver, so it can't be buffered.
        fd = os.open(os.path.join(self._folder, name), os.O_WRONLY)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)

    def _connect(self):
        self._folder = find()
        if not self._folder:
            raise OSError("no Razer keyboard found, or OpenRazer's driver isn't installed")

    def _play(self, opening, now):
        color = opening.color and tuple(v / 255 for v in opening.color)
        keys = lights.frame(ROWS, COLUMNS, opening.transition, now - opening.started, opening.start,
                            opening.length, opening.end, color)
        width = COLUMNS * 3
        self._write("matrix_custom_frame", b"".join(
            bytes((row, 0, COLUMNS - 1)) + keys[row * width:(row + 1) * width] for row in range(ROWS)))
        self._write("matrix_effect_custom", b"1")
        return FRAME_TIME

    def _restore(self):
        if self._after == "off":
            self._write("matrix_effect_none", b"1")
        elif openings.COLOR.fullmatch(self._after):
            self._write("matrix_effect_static", rgb(self._after))
        else:
            self._write(f"matrix_effect_{self._after}", b"1")

    def _load(self, settings, sources):
        super()._load(settings, sources)
        self._playing_id = None     # play the opening again, as other displays do
        before, self._after = self._after, self.options["after"]
        if self.is_open and before != self._after and not self._opening:
            self._restore()         # so that a new choice can be seen

    def _where(self):
        return self._folder


WORKERS["razer"] = KeyboardWorker
