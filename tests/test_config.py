import os
import tempfile
import tomllib
import unittest

from super13 import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "config.toml")

    def write(self, text):
        with open(self.path, "w") as f:
            f.write(text)

    def test_missing_file_gives_a_g13_display(self):
        c, problems = config.load(self.path)
        self.assertEqual(problems, [])
        self.assertEqual(c["displays"]["g13"]["type"], "g13")

    def test_partial_display_and_type_from_name(self):
        self.write('[displays.g13]\nscreen = "clock"\n[displays.file]\ndevice = "x.png"\n')
        c, problems = config.load(self.path)
        self.assertEqual(problems, [])
        self.assertEqual(c["displays"]["g13"],
                         {"type": "g13", "enabled": True, "screen": "clock", "idle": "clock", "device": "",
                          "brightness": 60, "dim_again": False, "after": "spectrum"})
        self.assertEqual(c["displays"]["file"]["type"], "file")

    def test_bad_values_are_reported_and_ignored(self):
        self.write('nope = 1\n[clock]\nseconds = "yes"\n[displays.g13]\ncolour = 1\n[displays]\n')
        self.assertTrue(config.load(self.path)[1])   # duplicate table: whole file rejected
        self.write('nope = 1\n[clock]\nseconds = "yes"\n[displays.g13]\ncolour = 1\n')
        c, problems = config.load(self.path)
        self.assertEqual(len(problems), 3)
        self.assertIs(c["clock"]["seconds"], True)

    def test_brightness_range(self):
        for level, used in ((0, 0), (255, 255), (256, 60), (-1, 60)):
            self.write(f"[displays.g13]\nbrightness = {level}\n")
            c, problems = config.load(self.path)
            self.assertEqual((c["displays"]["g13"]["brightness"], len(problems)), (used, int(level != used)))

    def test_lighting(self):
        for value, used in (("wave", "wave"), ("#12aBcd", "#12aBcd"), ("#12", "spectrum"), ("x/../y", "spectrum")):
            self.write(f'[displays.razer]\nafter = "{value}"\n')
            c, problems = config.load(self.path)
            self.assertEqual((c["displays"]["razer"]["after"], len(problems)), (used, int(value != used)))

    def test_save_round_trip(self):
        self.write('[displays."my phone"]\ntype = "file"\ndevice = "a.png"\n'
                   '[[nowplaying.eggs]]\nmatch = "a \\"b\\""\n[[nowplaying.eggs]]\nmatch = "c"\n')
        c, problems = config.load(self.path)
        self.assertEqual(problems, [])
        config.save(c, self.path)
        self.assertEqual(config.load(self.path), (c, []))

    def test_migrating_from_g13_display(self):
        self.write('screen = "clock"\nclear_on_exit = false\n[clock]\ntwelve_hour = true\n'
                   '[[nowplaying.eggs]]\nmatch = "ahsoka"\n')
        c, problems = config.from_g13(self.path)
        self.assertEqual(problems, [])
        self.assertEqual(c["displays"]["g13"]["screen"], "clock")
        self.assertIs(c["clear_on_exit"], False)
        self.assertIs(c["clock"]["twelve_hour"], True)
        self.assertEqual(c["nowplaying"]["eggs"][0]["match"], "ahsoka")
        tomllib.loads(config.dumps(c))
