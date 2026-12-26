# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A display that writes a PNG file: for trying screens without hardware."""
import os

from PIL import Image

from .base import Display


class FileDisplay(Display):
    type = "file"
    size = (160, 43)

    def open(self):
        if not self.options["device"]:
            raise OSError("set `device` to the PNG file to write")
        self.path = os.path.expanduser(self.options["device"])

    def show(self, img):
        # Replace the file in one step, so a viewer never sees half an image.
        tmp = f"{self.path}.tmp"
        img.save(tmp, "PNG")
        os.replace(tmp, self.path)

    def clear(self):
        self.show(Image.new("1", self.size))

    def where(self):
        return self.path
