import os
import tempfile
import time
import unittest
from unittest import mock

from super13 import config, keyboard, lights
from super13.screens.transitions import PULL, TRANSITIONS

SIZE = keyboard.ROWS, keyboard.COLUMNS
FILES = ("matrix_custom_frame", "matrix_effect_custom", "matrix_effect_spectrum", "matrix_effect_wave",
         "matrix_effect_none", "matrix_effect_static")


class LightsTest(unittest.TestCase):
    def test_every_transition_has_an_effect(self):
        self.assertEqual(set(lights.EFFECTS), set(TRANSITIONS))
        for name in (*lights.EFFECTS, ""):
            length = TRANSITIONS[name][1] if name else 0.0
            seen = set()
            for i in range(40):
                keys = lights.frame(*SIZE, name, i * 0.37, 4, length, 16)
                self.assertEqual(len(keys), 6 * 22 * 3)
                seen.add(keys)
            self.assertGreater(len(seen), 30, name)
            self.assertFalse(any(lights.frame(*SIZE, name, 16, 4, length, 16)), name)

    def test_sub_zero_is_pulled_to_the_left(self):
        def bluest(part):
            t = PULL[0] + part * (PULL[1] - PULL[0])
            row = lights.frame(*SIZE, "kunai", 4 + 3 * t, 4, 3, 30)[:66]
            return max(range(22), key=lambda c: row[c * 3 + 2] - row[c * 3])
        self.assertGreater(bluest(0.2), bluest(0.5))
        self.assertGreater(bluest(0.5), bluest(0.8))


class KeyboardTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = os.path.join(d.name, "0003:1532:022A.0004")
        os.mkdir(self.folder)
        for name in FILES:
            open(os.path.join(self.folder, name), "w").close()
        p = mock.patch.object(keyboard, "DRIVER", d.name)
        p.start()
        self.addCleanup(p.stop)
        self.media = None
        self.sources = mock.Mock()
        self.sources.media.get.side_effect = lambda now: (self.media, now)
        self.worker = keyboard.KeyboardWorker("kb", self.settings(), self.sources)
        self.writes = []
        self.worker._write = lambda name, data: self.writes.append((name, data))
        self.worker._take_settings()

    def settings(self, **options):
        c = config.load("/none")[0]
        c["displays"]["kb"] = {**config.DISPLAY_DEFAULTS, "type": "razer", **options}
        c["nowplaying"]["eggs"] = [{**config.EGG_DEFAULTS, "match": "ahsoka", "splash": __file__,
                                    "splash_seconds": 2.0}]
        return c

    def play(self, title, status="Playing"):
        self.media = {"title": title, "file": title, "status": status}

    def step(self, now):
        self.writes.clear()
        self.worker._step(now)
        return [name for name, _ in self.writes]

    def test_opening(self):
        self.play("Something else")
        self.assertEqual(self.step(1), [])          # the lights are left alone
        self.play("Ahsoka", "Paused")
        self.assertEqual(self.step(2), [])
        self.play("Ahsoka")
        self.assertEqual(self.step(3), ["matrix_custom_frame", "matrix_effect_custom"])
        data = self.writes[0][1]
        self.assertEqual([data[i:i + 3] for i in range(0, len(data), 69)], [bytes((r, 0, 21)) for r in range(6)])
        self.assertEqual(len(data), 6 * 69)
        self.play("Ahsoka", "Paused")               # carries on
        self.assertEqual(len(self.step(5)), 2)
        self.assertEqual(self.step(7), ["matrix_effect_spectrum"])
        self.assertEqual(self.step(8), [])

    def test_ends_early(self):
        for end in (lambda: setattr(self, "media", None), lambda: self.play("Something else")):
            self.play("Ahsoka")
            self.assertEqual(len(self.step(3)), 2)
            end()
            self.assertEqual(self.step(4), ["matrix_effect_spectrum"])
        self.play("Ahsoka")
        self.step(5)
        self.writes.clear()
        self.worker._close()
        self.assertEqual(self.writes, [("matrix_effect_spectrum", b"1")])

    def test_choosing_the_lighting(self):
        self.step(1)
        for after, name, data in (("off", "matrix_effect_none", b"1"), ("wave", "matrix_effect_wave", b"1"),
                                  ("#0102ff", "matrix_effect_static", b"\1\2\xff")):
            self.worker.apply(self.settings(after=after), self.sources)
            self.writes.clear()
            self.worker._take_settings()
            self.assertEqual(self.writes, [(name, data)])

    def test_missing(self):
        with mock.patch.object(keyboard, "DRIVER", "/none"), self.assertRaises(OSError):
            self.worker._step(1)

    def test_frames_are_quick_enough(self):
        start = time.perf_counter()
        for i in range(20):
            lights.frame(*SIZE, "blossoms", i, 1, 4, 30)
        self.assertLess((time.perf_counter() - start) / 20, keyboard.FRAME_TIME)


if __name__ == "__main__":
    unittest.main()
