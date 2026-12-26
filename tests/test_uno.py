import fcntl
import hashlib
import os
import pty
import select
import tempfile
import termios
import threading
import time
import tty
import unittest
from unittest import mock

from super13 import cli, uno

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeBootloader(threading.Thread):
    """An Uno's bootloader on a pretend serial port."""

    def __init__(self, flash=b"", chip=uno.CHIP, wrong_page=None, busy=0):
        super().__init__(daemon=True)
        self.flash = bytearray(flash.ljust(uno.FLASH + 512, b"\xff"))
        self.chip, self.wrong_page, self.busy = chip, wrong_page, busy
        self.held = b""
        self.fd, self.slave = pty.openpty()
        tty.setraw(self.slave)
        self.path = os.ttyname(self.slave)
        self.at, self.written, self.left, self.done = 0, [], False, False

    def take(self, n):
        out, self.held = self.held[:n], self.held[n:]
        while len(out) < n:
            if self.done:
                raise EOFError
            if select.select([self.fd], [], [], 0.05)[0]:
                out += os.read(self.fd, n - len(out))
        return out

    def run(self):
        try:
            if self.busy:       # it blinks its light first, and can hold only 3 bytes meanwhile
                time.sleep(self.busy)
                if select.select([self.fd], [], [], 0)[0]:
                    self.held = os.read(self.fd, 64)[:3]
            while True:
                self.answer(self.take(1))
        except (EOFError, OSError):
            pass

    def answer(self, command):
        size = body = b""
        if command == b"U":
            low, high = self.take(2)
            self.at = 2 * (high << 8 | low)
        elif command in (b"d", b"t"):
            size = int.from_bytes(self.take(2), "big")
            assert self.take(1) == b"F"
            if command == b"d":
                self.flash[self.at:self.at + size] = self.take(size)
                self.written.append(self.at)
                if self.at == self.wrong_page:
                    self.flash[self.at] ^= 1
            else:
                body = bytes(self.flash[self.at:self.at + size])
        elif command == b"u":
            body = self.chip
        elif command == b"Q":
            self.left = True
        if self.take(1) != b" ":
            raise EOFError          # it gives up and starts the program
        os.write(self.fd, b"\x14" + body + b"\x10")

    def stop(self):
        self.done = True
        self.join()
        os.close(self.fd)
        os.close(self.slave)


class UploadTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        for p in (mock.patch.object(uno, "restart"),
                  mock.patch.dict(os.environ, XDG_STATE_HOME=os.path.join(d.name, "state"))):
            p.start()
            self.addCleanup(p.stop)
        self.program = uno.read_program(uno.PROGRAM)

    def board(self, *args, **kw):
        board = FakeBootloader(*args, **kw)
        self.addCleanup(board.stop)
        board.start()
        return board

    def upload(self, board, program=None):
        # A real port does this when it's closed; the pretend one stays open.
        fcntl.ioctl(board.slave, termios.TIOCNXCL)
        return uno.upload(board.path, program or self.program, say=lambda text: None)

    def test_saves_the_old_program_and_it_can_go_back(self):
        old = bytes(range(1, 200)) * 9
        board = self.board(old)
        saved = self.upload(board)
        self.assertEqual(bytes(board.flash[:len(self.program)]), self.program)
        self.assertTrue(board.left)
        self.assertLess(max(board.written), uno.FLASH)
        self.assertEqual(uno.read_program(saved), old)
        self.upload(board, old)
        self.assertEqual(bytes(board.flash[:len(old)]), old)
        # Ours is longer, so its end is still there. The old one is saved even so.
        again = self.upload(board)
        self.assertNotEqual(again, saved)
        self.assertEqual(uno.read_program(again)[:len(old)], old)

    def test_nothing_to_do(self):
        for busy in (0, 0.45):
            board = self.board(self.program, busy=busy)
            self.assertIsNone(self.upload(board))
            self.assertEqual(board.written, [])

    def test_mistakes_are_noticed(self):
        with self.assertRaisesRegex(OSError, "doesn't match"):
            self.upload(self.board(wrong_page=1280))
        board = self.board(b"old", chip=b"\x1e\x98\x01")
        with self.assertRaisesRegex(OSError, "isn't an Arduino Uno"):
            self.upload(board)
        self.assertEqual(board.written, [])

    def test_program_files(self):
        def file(name, data):
            path = os.path.join(self.dir, name)
            with open(path, "wb") as f:
                f.write(data)
            return path
        self.assertEqual(uno.read_program(file("whole.bin", b"abc".ljust(uno.FLASH, b"\xff") + b"b" * 512)),
                         b"abc")
        self.assertEqual(uno.read_program(file("a.hex", b":03000000010203F7\r\n:00000001FF\r\n")), b"\1\2\3")
        for name, data in (("big.bin", b"x" * 40000), ("empty.bin", b"\xff" * 9), ("a.hex", b"hello"),
                           ("sum.hex", b":03000000010203F8\n:00000001FF\n"),
                           ("cut.hex", b":03000000010203F7\n"), ("odd.hex", b":0\n"),
                           ("boot.hex", b":017E000000 81\n:00000001FF\n".replace(b" ", b""))):
            with self.subTest(name), self.assertRaises(uno.UnoError):
                uno.read_program(file(name, data))
        with self.assertRaises(uno.UnoError):
            uno.read_program(os.path.join(self.dir, "missing.hex"))

    def test_command_asks_first_and_gives_the_port_back(self):
        asked = []

        def request(line, *_):
            asked.append(line)
            return "ok"
        with mock.patch("builtins.print"), mock.patch.object(cli.control, "request", request), \
                mock.patch.object(uno, "upload", side_effect=OSError("no")) as upload:
            with mock.patch("builtins.input", return_value=""):
                self.assertEqual(cli.main(["arduino", "upload", "--port", "/dev/x"]), 1)
            upload.assert_not_called()
            self.assertEqual(asked, [])
            with self.assertRaises(SystemExit):
                cli.main(["arduino", "upload", "--port", "/dev/x", "--yes"])
            self.assertEqual(upload.call_args[0][0], "/dev/x")
            self.assertEqual(asked, ["release arduino", "reload"])

    def test_built_program_is_up_to_date(self):
        folder = os.path.join(ROOT, "arduino")
        with open(os.path.join(folder, "super13", "super13.ino"), "rb") as f, \
                open(os.path.join(folder, "super13.hex.source")) as built:
            self.assertEqual(built.read().split()[0], hashlib.sha256(f.read()).hexdigest(),
                             "run arduino/build.sh")
        self.assertIn(b"Waiting for Super13", self.program)


if __name__ == "__main__":
    unittest.main()
