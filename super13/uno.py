# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Talking to an Arduino Uno: opening its port, and `super13 arduino upload`,
which puts a program on it.

The Uno's bootloader does the writing, and is never written over, so an upload
that fails can always be tried again. It speaks a part of STK500 version 1.
"""
import fcntl
import os
import select
import struct
import termios
import time

FLASH = 32256           # bytes for programs; the bootloader has the last 512
PAGE = 128
CHIP = b"\x1e\x95\x0f"  # ATmega328P
OK, IN_SYNC, END = b"\x10", b"\x14", b" "
PROGRAM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "arduino", "super13.hex")


class UnoError(OSError):
    """Something went wrong. Worded for the user."""


# ------------------------------------------------------------ the port

def open_port(path, speed):
    """Open a serial port that nothing else may use meanwhile. Raises OSError."""
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, termios.TIOCEXCL)
        a = termios.tcgetattr(fd)
        a[0] = a[1] = a[3] = 0
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL | termios.HUPCL
        a[4] = a[5] = speed
        termios.tcsetattr(fd, termios.TCSANOW, a)
    except termios.error as e:
        os.close(fd)
        raise OSError(*e.args) from None
    except BaseException:
        os.close(fd)
        raise
    return fd


def restart(fd):
    """Restart the Uno, as its reset button does."""
    lines = struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS)
    fcntl.ioctl(fd, termios.TIOCMBIC, lines)
    time.sleep(0.1)
    termios.tcflush(fd, termios.TCIOFLUSH)
    fcntl.ioctl(fd, termios.TIOCMBIS, lines)


# ---------------------------------------------------------- program files

def read_program(path):
    """The program in a .hex or .bin file, as bytes. Raises UnoError."""
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 20)
    except OSError as e:
        raise UnoError(f"can't read {path}: {e.strerror}") from None
    if path.lower().endswith(".bin"):
        if len(data) > FLASH + 512:
            raise UnoError(f"{path} is too large for an Uno")
        program = data[:FLASH]      # a copy of the whole chip ends with the bootloader
    else:
        program = _from_hex(data, path)
    program = program.rstrip(b"\xff")
    if not program:
        raise UnoError(f"{path} has no program in it")
    return program


def _from_hex(data, path):
    out, ended = bytearray(b"\xff" * FLASH), False
    try:
        for line in data.decode("ascii").split():
            if line[0] != ":" or ended:
                raise ValueError
            record = bytes.fromhex(line[1:])
            count, at, kind, body = record[0], record[1] << 8 | record[2], record[3], record[4:-1]
            if sum(record) & 255 or len(body) != count:
                raise ValueError
            if kind == 0:
                if at + count > FLASH:
                    raise UnoError(f"{path} is too large for an Uno")
                out[at:at + count] = body
            elif kind == 1:
                ended = True
            elif any(body) or kind > 5:
                raise ValueError    # for a larger chip
        if not ended:
            raise ValueError
    except (ValueError, IndexError):
        raise UnoError(f"{path} isn't a program for an Uno, or it's damaged") from None
    return bytes(out)


# ----------------------------------------------------------- bootloader

class Bootloader:
    """A connection to the bootloader, which listens just after a restart."""

    def __init__(self, path):
        self.fd = open_port(path, termios.B115200)
        try:
            self._connect()
        except BaseException:
            self.close()
            raise

    def _connect(self):
        # It blinks its light before it listens, and holds only 3 bytes until
        # then: a second greeting sent too soon would be cut in half.
        for pause in (0.25, 0.1, 0.4):
            restart(self.fd)
            time.sleep(pause)
            termios.tcflush(self.fd, termios.TCIFLUSH)      # what the program said
            os.write(self.fd, b"0" + END)
            if self._read(2, 0.8) == IN_SYNC + OK:
                if self._ask(b"u", 3) != CHIP:
                    raise UnoError("that isn't an Arduino Uno's chip")
                self._ask(b"P")
                return
        raise UnoError("the Uno's bootloader didn't answer. Unplug the Uno, plug it in again, and "
                       "try once more")

    def _read(self, count, wait):
        out, until = b"", time.monotonic() + wait
        while len(out) < count:
            left = until - time.monotonic()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                break
            data = os.read(self.fd, count - len(out))
            if not data:
                raise UnoError("the Uno was unplugged")
            out += data
        return out

    def _ask(self, command, count=0):
        os.write(self.fd, command + END)
        got = self._read(count + 2, 1.0)
        if len(got) != count + 2 or got[:1] != IN_SYNC or got[-1:] != OK:
            raise UnoError("the Uno stopped answering")
        return got[1:-1]

    def _go_to(self, at):
        self._ask(b"U" + struct.pack("<H", at // 2))        # counted in words

    def read(self, size=FLASH):
        out = b""
        for at in range(0, size, PAGE):
            self._go_to(at)
            out += self._ask(b"t" + struct.pack(">H", PAGE) + b"F", PAGE)
        return out[:size]

    def write(self, program):
        """Write a program and check it."""
        if len(program) > FLASH:
            raise UnoError("the program is too large for an Uno")
        for at in range(0, len(program), PAGE):
            self._go_to(at)
            page = program[at:at + PAGE].ljust(PAGE, b"\xff")
            self._ask(b"d" + struct.pack(">H", PAGE) + b"F" + page)
        if self.read(len(program)) != program:
            raise UnoError("the program on the Uno doesn't match. Try again")

    def close(self, leave=False):
        """leave: start the program now rather than in a second."""
        if self.fd is not None:
            fd, self.fd = self.fd, None
            try:
                if leave:
                    os.write(fd, b"Q" + END)
                    time.sleep(0.05)
            except OSError:
                pass
            finally:
                os.close(fd)


# --------------------------------------------------------------- upload

def backup_folder():
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(state, "super13")


def upload(port, program, say=print):
    """Put a program on the Uno at port. One that's already there is saved
    first, even an older screen program: parts of one can be left behind a
    shorter program, so they can't be told apart for sure. Returns the saved
    file, or None."""
    boot = Bootloader(port)
    try:
        say("Reading the program that's on the Uno...")
        old = boot.read().rstrip(b"\xff")
        if old[:len(program)] == program:
            say("The Uno already has this program.")
            return None
        saved = None
        if old:
            os.makedirs(backup_folder(), exist_ok=True)
            name = saved = os.path.join(backup_folder(), time.strftime("uno-%Y%m%d-%H%M%S"))
            count = 1
            while os.path.exists(saved + ".bin"):
                count += 1
                saved = f"{name}-{count}"
            saved += ".bin"
            with open(saved, "xb") as f:
                f.write(old)
            say(f"Saved it as {saved}")
        say("Writing the new one...")
        boot.write(program)
        say("Done, and checked.")
        return saved
    finally:
        boot.close(leave=True)
