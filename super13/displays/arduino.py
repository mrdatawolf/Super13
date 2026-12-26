# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""A color screen shield on an Arduino Uno, running arduino/super13.

The Uno draws blocks of pixels. This sends the parts of the picture that
changed, packed as described at the top of super13.ino.
"""
import array
import glob
import os
import re
import select
import struct
import termios
import time

from PIL import Image, ImageChops

from ..uno import open_port, restart
from .base import Display

# The Uno's own USB chip. Copies often have one that's also used by many other
# things, which mustn't be disturbed, so those need `device` in the config.
UNOS = {("2341", "0043"), ("2341", "0001"), ("2341", "0243"), ("2a03", "0043"), ("2a03", "0001")}
VERSION = 1
HELLO = re.compile(rb"S13 (\d+) (\d+) (\d+) (\d+)\n")
HELLO_TIME = 6.0        # seconds; opening the port restarts the Uno, which takes about 3
SILENCE = 3.0           # seconds without an answer before giving up
ASK_AGAIN = 60.0        # seconds before restarting an Uno that has another program
ACK_BYTES = 64          # how many bytes each "." stands for
SPARE = 16              # bytes of the Uno's buffer to leave free
CELL = 16               # pictures are compared in squares of this many pixels
SEND_AT = 4000          # bytes to collect before sending them
BLOCK_ROWS = 48         # the most rows sent in one block


def find(root="/sys/class/tty"):
    """The /dev path of the first Uno, or None."""
    for path in sorted(glob.glob(os.path.join(glob.escape(root), "ttyACM*"))):
        usb = os.path.dirname(os.path.realpath(os.path.join(path, "device")))
        try:
            ids = tuple(_read(os.path.join(usb, f)) for f in ("idVendor", "idProduct"))
        except OSError:
            continue
        if ids in UNOS:
            return "/dev/" + os.path.basename(path)
    return None


def _read(path):
    with open(path) as f:
        return f.read().strip()


def colors(img):
    """The 16-bit color of each pixel."""
    r, g, b = (array.array("B", c.tobytes()) for c in img.convert("RGB").split())
    return [(x & 0xF8) << 8 | (y & 0xFC) << 3 | z >> 3 for x, y, z in zip(r, g, b)]


def pack(x, y, w, h, pixels):
    """The bytes that draw pixels at x, y."""
    out = bytearray(struct.pack(">4H", x, y, w, h))
    seen, last, literal = [0] * 64, 0, None     # literal: where the open list of new colors is
    i, count = 0, len(pixels)
    while i < count:
        c = pixels[i]
        if c == last:
            start = i
            while i < count and pixels[i] == c:
                i += 1
            run, literal = i - start, None
            while run:
                n = min(run, 65536)
                if n <= 62:
                    out.append(n - 1)
                elif n <= 318:
                    out += bytes((62, n - 63))
                else:
                    out.append(63)
                    out += struct.pack(">H", n - 1)
                run -= n
            continue
        place = ((c >> 8) * 5 + (c & 255) * 11 & 255) >> 2
        if seen[place] == c:
            out.append(0x40 | place)
            literal = None
        else:
            seen[place] = c
            r = (c >> 11) - (last >> 11) + 2 & 31
            g = (c >> 5 & 63) - (last >> 5 & 63) + 2 & 63
            b = (c & 31) - (last & 31) + 2 & 31
            if r < 4 and g < 4 and b < 4:
                out.append(0x80 | r << 4 | g << 2 | b)
                literal = None
            else:
                if literal is None or out[literal] == 0xFF:
                    literal = len(out)
                    out.append(0xC0)
                else:
                    out[literal] += 1
                out += bytes((c >> 8, c & 255))
        last = c
        i += 1
    a = b = 0
    for v in out:
        a = a + v & 255
        b = b + a & 255
    return b"B" + bytes(out) + bytes((a, b))


def changes(old, new):
    """Boxes that cover every difference between two pictures of one size."""
    r, g, b = ImageChops.difference(old, new).split()
    differs = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v else 0)
    if not differs.getbbox():
        return []
    # One pixel for each cell, which isn't 0 if anything in it differs.
    small = differs.reduce(CELL)
    cells, wide = small.tobytes(), small.width
    done, above = [], {}        # above: boxes that reach the last row, by their left and right
    for y in range(small.height):
        row, here, x = cells[y * wide:(y + 1) * wide], {}, 0
        while x < wide:
            if not row[x]:
                x += 1
                continue
            start = x
            # A gap of one cell costs less than another block.
            while x < wide and (row[x] or (x + 1 < wide and row[x + 1])):
                x += 1
            top = above.pop((start, x), y)
            if (y + 1 - top) * CELL > BLOCK_ROWS:
                done.append((start, top, x, y))
                top = y
            here[start, x] = top
        done += [(a, top, b, y) for (a, b), top in above.items()]
        above = here
    done += [(a, top, b, small.height) for (a, b), top in above.items()]
    boxes = []
    for box in sorted(done, key=lambda b: (b[1], b[0])):
        left, top = box[0] * CELL, box[1] * CELL
        found = differs.crop((left, top, min(new.width, box[2] * CELL),
                              min(new.height, box[3] * CELL))).getbbox()
        boxes.append((left + found[0], top + found[1], left + found[2], top + found[3]))
    return boxes


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


class Link:
    """The serial connection to an Uno. Raises OSError for any trouble."""

    def __init__(self, path):
        self.fd = open_port(path, termios.B1000000)
        try:
            restart(self.fd)
            self.size, self.room = self._hello()
        except BaseException:
            self.close()
            raise
        self.sent = self.used = 0

    def _hello(self):
        got, until = b"", time.monotonic() + HELLO_TIME
        while time.monotonic() < until:
            got = (got + self._read(0.2))[-400:]
            found = HELLO.search(got)
            if found:
                version, width, height, room = map(int, found.groups())
                if version != VERSION:
                    raise NotOurs(f"the Uno has version {version} of the screen program, "
                                  f"but this needs {VERSION}")
                return (width, height), room
        raise NotOurs("the Uno doesn't have the Super13 screen program; run: super13 arduino upload")

    def _read(self, wait):
        if select.select([self.fd], [], [], wait)[0]:
            try:
                data = os.read(self.fd, 4096)
            except BlockingIOError:
                return b""
            if not data:
                raise OSError("the Uno was unplugged")
            return data
        return b""

    def send(self, blocks):
        """Send blocks, and wait until they're drawn."""
        data, left = b"".join(blocks), len(blocks)
        at, heard = 0, time.monotonic()
        while left:
            free = self.room - SPARE - (self.sent - self.used)
            if at < len(data) and free >= min(ACK_BYTES, len(data) - at):
                try:
                    n = os.write(self.fd, data[at:at + free])
                except BlockingIOError:
                    n = 0
                at += n
                self.sent += n
                free -= n
            more = at < len(data) and free >= min(ACK_BYTES, len(data) - at)
            for answer in self._read(0 if more else 0.2):
                heard = time.monotonic()
                if answer == ord("."):
                    self.used += ACK_BYTES
                elif answer == ord("K"):
                    left -= 1
                else:
                    raise OSError("some data was damaged on the way to the Uno")
            if time.monotonic() - heard > SILENCE:
                raise OSError("the Uno stopped answering")

    def close(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)


class NotOurs(OSError):
    """There's an Uno, but it can't be used."""


class ArduinoDisplay(Display):
    type = "arduino"
    size = (480, 320)
    color = True

    def __init__(self, options):
        super().__init__(options)
        self.link = self.path = self._shown = None
        self._refused = None        # (which device, until when, why)

    def open(self):
        path = self.options["device"] or find()
        if not path:
            raise OSError("no Arduino Uno found")
        which = path, os.stat(path).st_ctime_ns     # different once it's plugged in again
        now = time.monotonic()
        if self._refused and self._refused[0] == which and now < self._refused[1]:
            raise NotOurs(self._refused[2])
        try:
            link = Link(path)
            if link.size != self.size:
                link.close()
                raise NotOurs(f"its screen is {link.size[0]}x{link.size[1]}; "
                              f"only {self.size[0]}x{self.size[1]} works so far")
        except NotOurs as e:
            self._refused = which, now + ASK_AGAIN, str(e)
            raise
        self.link, self.path, self._refused = link, path, None
        self._draw(Image.new("RGB", self.size), None)

    def show(self, img):
        self._draw(img.convert("RGB"), self._shown)

    def _draw(self, img, old):
        self._shown = None          # not known until it's all there
        blocks = []
        for left, top, right, bottom in changes(old, img) if old else [(0, 0, *self.size)]:
            for y in range(top, bottom, BLOCK_ROWS):
                part = img.crop((left, y, right, min(bottom, y + BLOCK_ROWS)))
                blocks.append(pack(left, y, *part.size, colors(part)))
                if sum(map(len, blocks)) > SEND_AT:     # so a large picture starts sooner
                    self.link.send(blocks)
                    blocks = []
        self.link.send(blocks)
        self._shown = img

    def clear(self):
        self.show(Image.new("RGB", self.size))

    def close(self):
        self._shown = None
        if self.link is not None:
            link, self.link = self.link, None
            link.close()

    def where(self):
        return self.path if self.link else "none"
