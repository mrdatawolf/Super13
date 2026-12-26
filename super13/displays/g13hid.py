# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Low-level access to the Logitech G13's 160x43 monochrome LCD.

Frames are written straight to the G13's hidraw node as HID output report 3,
so the kernel's hid-lg-g15 driver keeps handling keys, stick and backlight.

Frame layout (992 bytes):
    byte 0       report ID 0x03
    bytes 1-31   padding (zero)
    bytes 32-991 960 bytes of pixels: 6 "pages" of 8 rows x 160 columns.
                 Pixel (x, y) is bit (y % 8) of byte 32 + x + (y // 8) * 160.
                 The 6th page covers rows 40-47; only 40-42 are visible.
"""
import glob
import os
import time

from PIL import Image

WIDTH, HEIGHT = 160, 43
REPORT_ID = 0x03
HEADER_LEN = 32
FRAME_LEN = HEADER_LEN + WIDTH * ((HEIGHT + 7) // 8)  # 992
G13_HID_ID = "0003:0000046D:0000C21C"


def find_device():
    """Return the /dev/hidrawN path of the first G13, or None."""
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(node, "device/uevent")) as f:
                if f"HID_ID={G13_HID_ID}" in f.read():
                    return "/dev/" + os.path.basename(node)
        except OSError:
            continue
    return None


def new_image(fill=0):
    """A blank 1-bit image the size of the LCD."""
    return Image.new("1", (WIDTH, HEIGHT), fill)


def pack(img):
    """Pack a 1-bit 160x43 image into a 992-byte G13 LCD report."""
    if img.size != (WIDTH, HEIGHT):
        raise ValueError(f"image must be {WIDTH}x{HEIGHT}, got {img.size[0]}x{img.size[1]}")
    if img.mode != "1":
        img = img.convert("1")
    buf = bytearray(FRAME_LEN)
    buf[0] = REPORT_ID
    px = img.load()
    for y in range(HEIGHT):
        row_off = HEADER_LEN + (y // 8) * WIDTH
        mask = 1 << (y % 8)
        for x in range(WIDTH):
            if px[x, y]:
                buf[row_off + x] |= mask
    return bytes(buf)


class LCD:
    """An open G13 LCD. Use as a context manager, or call close()."""

    def __init__(self, path=None):
        self.path = path or find_device()
        if not self.path:
            raise FileNotFoundError("no Logitech G13 found (looked for HID ID 046d:c21c)")
        self._f = open(self.path, "wb", buffering=0)

    def write_frame(self, frame):
        """Write an already-packed frame. Returns seconds the write took."""
        if len(frame) != FRAME_LEN:
            raise ValueError(f"frame must be {FRAME_LEN} bytes, got {len(frame)}")
        t0 = time.perf_counter()
        n = self._f.write(frame)
        dt = time.perf_counter() - t0
        if n != FRAME_LEN:
            raise OSError(f"short write: {n} of {FRAME_LEN} bytes")
        return dt

    def show(self, img):
        """Pack and write a PIL image. Returns seconds the write took."""
        return self.write_frame(pack(img))

    def close(self):
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
