import os
import tempfile
import unittest
from unittest import mock

from super13 import config, mouse
from super13.screens.transitions import TRANSITIONS

RED = bytes((255, 0, 0, 7, 8, 0))


class FakeMouse(mouse.Mouse):
    """Its memory, and the only writes that are allowed."""

    def __init__(self, path=None):
        self.memory = bytearray(0x500)
        self.memory[mouse.PROFILE] = 1
        for p in range(5):
            self.memory[mouse.LIGHT + 8 * p:mouse.LIGHT + 8 * p + 7] = RED + b"\2"
        self.writes = self.applied = 0
        self.gone = False
        self.reply = None

    def close(self):
        pass

    def _send(self, r):
        if self.gone:
            raise OSError("gone")
        assert len(r) == 16 and r[0] == 2
        address, size = r[2] | r[3] << 8, r[4]
        if r[1] == 0xF2:
            self.reply = bytes(r[:8]) + bytes(self.memory[address:address + size]).ljust(8, b"\0")
        elif r[1] == 0xF3:
            assert size == 6 and address in range(0x449, 0x470, 8), "only lights may be written"
            self.memory[address:address + 6] = r[8:14]
            self.writes += 1
        else:
            assert r == mouse.APPLY
            self.applied += 1

    def _receive(self):
        return self.reply


class MouseTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.state = os.path.join(d.name, "x", "mouse.json")
        self.mouse = FakeMouse()
        self.day = "2026-01-01"
        for p in (mock.patch.object(mouse, "STATE", self.state), mock.patch.object(mouse, "find", lambda: "/x"),
                  mock.patch.object(mouse, "Mouse", lambda path: self.mouse),
                  mock.patch.object(mouse, "today", lambda: self.day), mock.patch("super13.workers.log")):
            p.start()
            self.addCleanup(p.stop)
        self.media = None
        self.worker = self.make()

    def make(self):
        sources = mock.Mock()
        sources.media.get.side_effect = lambda now: (self.media, now)
        c = config.load("/none")[0]
        c["displays"]["mouse"] = {**config.DISPLAY_DEFAULTS, "type": "redragon"}
        c["nowplaying"]["eggs"] = [{**config.EGG_DEFAULTS, "match": m, "splash": __file__, "intro": __file__,
                                    "transition": t, "splash_seconds": 2.0}
                                   for m, t in (("last samurai", "blossoms"), ("mortal kombat", "kunai"))]
        w = mouse.MouseWorker("mouse", c, sources)
        w._take_settings()
        return w

    def play(self, title):
        self.media = title and {"title": title, "file": title, "status": "Playing"}

    def light(self, profile=1):
        return self.mouse.light(profile)

    def opening(self, now, title="The Last Samurai"):
        self.play(title)
        self.worker._step(now)
        during = self.light()
        self.worker._step(now + 60)
        self.play(None)
        self.worker._step(now + 61)
        return during

    def test_two_changes_for_an_opening(self):
        self.play("Something else")
        self.worker._step(1)
        self.assertEqual(self.mouse.writes, 0)
        self.play("The Last Samurai")
        for now in (2, 2.5, 3, 4):
            self.worker._step(now)
        self.assertEqual(self.light(), bytes((255, 60, 130, 1, 8, 4)))
        self.assertEqual(self.light(0), RED)            # only the profile in use
        self.assertEqual(self.mouse.writes, 1)
        self.worker._step(60)
        self.assertEqual((self.light(), self.mouse.writes, self.mouse.applied), (RED, 2, 2))
        self.assertEqual(self.mouse.memory[mouse.LIGHT + 8 + 6], 2)     # the brightness

    def test_a_few_a_day(self):
        for i in range(5):
            changed = self.opening(100 * i + 1) != RED
            self.assertEqual(changed, i < mouse.PER_DAY)
            self.assertEqual(self.light(), RED)
        self.assertTrue(self.worker.resting)
        self.assertEqual(self.mouse.writes, 2 * mouse.PER_DAY)
        self.worker = self.make()                       # starting again doesn't allow more
        self.assertEqual(self.opening(1000), RED)
        self.day = "2026-01-02"
        self.assertNotEqual(self.opening(2000), RED)

    def test_put_back_after_a_crash(self):
        self.play("Mortal Kombat")
        self.worker._step(1)
        self.assertNotEqual(self.light(), RED)
        self.play(None)
        self.mouse.memory[mouse.PROFILE] = 3            # the profile was changed meanwhile
        self.worker = self.make()                       # as if super13 had been killed
        self.worker._step(1)
        self.assertEqual(self.light(1), RED)

    def test_unplugged_during_an_opening(self):
        self.play("Mortal Kombat")
        self.worker._step(1)
        self.mouse.gone = True
        with self.assertRaises(OSError):
            self.worker._step(60)
        self.worker._close()
        self.mouse.gone = False
        self.play(None)
        self.worker._step(70)
        self.assertEqual(self.light(), RED)

    def test_a_new_choice_is_kept(self):
        self.play("Mortal Kombat")
        self.worker._step(1)
        green = bytes((0, 255, 0, 1, 8, 2))
        self.mouse.memory[mouse.LIGHT + 8:mouse.LIGHT + 14] = green
        self.worker._step(60)
        self.assertEqual((self.light(), self.mouse.writes), (green, 1))

    def test_settings_changes_dont_repeat_it(self):
        self.play("Mortal Kombat")
        self.worker._step(1)
        self.worker.apply({**config.load("/none")[0], "displays": {"mouse": self.worker.options}},
                          self.worker._sources)
        self.worker._take_settings()
        self.assertIsNotNone(self.worker._opening)
        self.worker._close()
        self.assertEqual((self.light(), self.mouse.writes), (RED, 2))

    def test_nonsense_is_never_written_back(self):
        self.play("Mortal Kombat")
        for bad in (b"\2\xf2\x2c\0\7" + bytes(11), b"\2" + bytes(15), b"\2\xf2\x2c\0\1\0\0\0\x09" + bytes(7)):
            with mock.patch.object(self.mouse, "_receive", lambda: bad), self.assertRaises(OSError):
                self.worker._step(1)
            self.worker._close()
        self.assertEqual(self.mouse.writes, 0)

    def test_a_state_that_cant_be_saved(self):
        self.play("Mortal Kombat")
        with mock.patch.object(mouse.State, "save", side_effect=OSError("full")), self.assertRaises(OSError):
            self.worker._step(1)
        self.assertEqual(self.mouse.writes, 0)

    def test_every_transition_has_an_effect(self):
        self.assertEqual(set(mouse.EFFECTS), {*TRANSITIONS, ""})


if __name__ == "__main__":
    unittest.main()
