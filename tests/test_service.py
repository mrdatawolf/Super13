import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from PIL import Image

from super13 import control, modules, screens, service, workers
from super13.displays import DISPLAYS, Display


class FakeDisplay(Display):
    """Behaves as FakeDisplay.plan[device] says."""
    type = "fake"
    size = (160, 43)
    plan = {}
    made = []

    def __init__(self, options):
        super().__init__(options)
        self.shown = self.opened = self.closed = self.cleared = 0
        self.made.append(self)

    def _do(self, action):
        self.plan.get(self.options["device"], lambda *_: None)(self, action)

    def open(self):
        self._do("open")
        self.opened += 1

    def show(self, img):
        self._do("show")
        self.shown += 1

    def clear(self):
        self.cleared += 1

    def close(self):
        self.closed += 1


STATS = {"cpu": {"percent": 42, "temp": 61.4},
         "gpu": {"percent": 100, "temp": 70, "used": 2 * 1024 ** 3, "total": 8 * 1024 ** 3},
         "memory": {"used": 10 * 1024 ** 3, "total": 32 * 1024 ** 3},
         "network": {"down": 1.2e6, "up": 300}}


class FakeSources:
    def __init__(self, settings):
        self.stats = mock.Mock(get=lambda now: STATS)
        self.media = mock.Mock(error=None)
        self.media.get.side_effect = lambda now: (None, now)


def wait_for(check, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.01)
    return False


class ServiceTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.path = os.path.join(d.name, "config.toml")
        FakeDisplay.plan, FakeDisplay.made = {}, []
        for p in (mock.patch.dict(DISPLAYS, fake=FakeDisplay),
                  mock.patch.object(service, "Sources", FakeSources),
                  mock.patch.object(modules, "folders", lambda: [os.path.join(d.name, "modules")]),
                  mock.patch.dict(workers.WORKERS, fake=workers.PictureWorker),
                  mock.patch.object(workers, "DEVICE_RETRY", 0.05),
                  mock.patch.object(workers, "log"),
                  mock.patch.object(service, "log")):
            p.start()
            self.addCleanup(p.stop)

    def start(self, text, **kw):
        self.write(text)
        s = service.Service(self.path, **kw)
        self.addCleanup(s.stop)
        return s

    def write(self, text):
        # The real G13 is on by default: keep it out of these tests.
        with open(self.path, "w") as f:
            f.write("[displays.g13]\nenabled = false\n" + text)

    def test_file_display(self):
        png = os.path.join(self.dir, "out.png")
        s = self.start(f'[displays.file]\ndevice = "{png}"\n')
        self.assertTrue(wait_for(lambda: os.path.exists(png)))
        with Image.open(png) as img:
            self.assertEqual(img.size, (160, 43))
            self.assertIsNotNone(img.getbbox())
        s.stop()
        with Image.open(png) as img:
            self.assertIsNone(img.getbbox())    # cleared on exit

    def test_blocked_and_exiting_displays_dont_affect_others(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def exits(d, action):
            raise SystemExit(0)
        FakeDisplay.plan = {"stuck": lambda d, a: release.wait(), "exits": exits}
        s = self.start("".join(f'[displays.{n}]\ntype = "fake"\ndevice = "{n}"\n'
                               for n in ("stuck", "exits", "good")))
        good = s.workers["good"]
        self.assertTrue(wait_for(lambda: good.display.shown >= 2))
        self.assertTrue(s.workers["exits"].is_alive())
        self.assertIn("good: screen=clock mode=auto type=fake", s.command("status"))
        self.assertIn("stuck: screen=none", s.command("status"))

    def test_release_and_reload(self):
        s = self.start('[displays.a]\ntype = "fake"\ndevice = "x"\n')
        first = s.workers["a"]
        self.assertTrue(wait_for(lambda: first.display.shown))
        self.assertEqual(s.command("release fake"), "ok")
        self.assertEqual((s.workers, first.display.closed > 0), ({}, True))
        s.load()                                # a change to the config doesn't take it back
        self.assertEqual(s.workers, {})
        s.command("reload")
        self.assertIn("a", s.workers)
        s.command("release fake")
        s._released = "fake", 0
        s.check_config()
        self.assertIn("a", s.workers)
        self.assertIn("error", s.command("release nothing"))

    def test_unplug_and_replug(self):
        broken = threading.Event()

        def flaky(d, action):
            if broken.is_set():
                raise OSError("unplugged")
        FakeDisplay.plan = {"x": flaky}
        s = self.start('[displays.a]\ntype = "fake"\ndevice = "x"\nscreen = "clock"\n')
        d = s.workers["a"].display
        self.assertTrue(wait_for(lambda: d.shown))
        broken.set()
        self.assertTrue(wait_for(lambda: d.closed))
        self.assertIn("device=none", s.command("status"))
        broken.clear()
        before = d.shown
        self.assertTrue(wait_for(lambda: d.shown > before))

    def test_tending(self):
        def tend(d, opening):
            self.assertTrue(d.opened)
            tended.append((d.options["brightness"], d.shown, opening))
            raise OSError("no light")
        tended = []
        with mock.patch.object(FakeDisplay, "tend", tend):
            s = self.start("[displays.a]\ntype = 'fake'\n")
            self.assertTrue(wait_for(lambda: FakeDisplay.made and FakeDisplay.made[0].shown))
            self.assertEqual(tended[0], (60, 0, False)) # before the first picture
            self.write("[displays.a]\ntype = 'fake'\nbrightness = 200\n")
            s.check_config()
            self.assertTrue(wait_for(lambda: tended[-1][0] == 200))
        self.assertEqual(len(FakeDisplay.made), 1)      # and the display carried on
        said = [c for c in workers.log.call_args_list if "no light" in str(c)]
        self.assertEqual(len(said), 1)

    def test_choosing_screens(self):
        s = self.start('[displays.a]\ntype = "fake"\n[displays.b]\ntype = "fake"\n')
        s.command("screen nowplaying b")
        self.assertTrue(wait_for(lambda: s.workers["b"].shown == "nowplaying"))
        self.assertEqual(s.workers["a"].mode, "auto")
        s.command("screen clock")
        self.assertEqual([w.mode for w in s.workers.values()], ["clock", "clock"])
        for bad in ("", "nope", "screen", "screen nope", "screen clock nope"):
            self.assertTrue(s.command(bad).startswith("error"), bad)

    def test_idle_screens(self):
        s = self.start('[displays.a]\ntype = "fake"\nidle = "stats"\n[displays.b]\ntype = "fake"\n'
                       '[displays.c]\ntype = "fake"\nidle = "x"\n')
        a, b, c = (s.workers[n] for n in "abc")
        self.assertTrue(wait_for(lambda: (a.shown, b.shown, c.shown) == ("stats", "clock", "clock")))
        turns = {"idle": "both"}
        self.assertEqual([screens.idle_screen(turns, t) for t in (0, 9, 10, 20)],
                         ["clock", "clock", "stats", "clock"])

    def test_phone_code(self):
        s = self.start('[displays.a]\ntype = "fake"\n')
        self.assertIn("error", s.command("phonecode"))      # there's no phone page
        a, page = s.workers["a"], mock.Mock(opened=0)
        with mock.patch.object(s.site, "display", return_value=page), \
                mock.patch.object(service, "own_address", return_value="192.168.229.29"):
            self.assertEqual(s.command("phonecode"), "ok")
            self.assertTrue(wait_for(lambda: a.shown == "phonecode"))
            page.opened = 1             # a phone scanned it
            self.assertTrue(wait_for(lambda: a.shown == "clock"))
            s.command("phonecode")
            self.assertTrue(wait_for(lambda: a.shown == "phonecode"))
            s.command("screen stats a")
            self.assertTrue(wait_for(lambda: a.shown == "stats"))
            with mock.patch.object(service, "PHONE_CODE_TIME", 0):
                s.command("screen auto a")
                s.command("phonecode")
            self.assertTrue(wait_for(lambda: a.shown == "clock"))

    def test_config_changes(self):
        s = self.start('[displays.a]\ntype = "fake"\n[displays.b]\ntype = "fake"\n')
        a, b = s.workers["a"], s.workers["b"]
        self.assertTrue(wait_for(lambda: b.display.shown))
        s.command("screen nowplaying a")
        self.write('[displays.a]\ntype = "fake"\nscreen = "clock"\n[displays.c]\ntype = "fake"\n'
                   '[displays.d]\ntype = "nope"\n')
        os.utime(self.path, ns=(1, 1))
        s.check_config()
        self.assertEqual(list(s.workers), ["a", "c"])
        self.assertIs(s.workers["a"], a)            # kept running
        self.assertEqual(a.mode, "clock")           # the config takes over again
        self.assertFalse(b.is_alive())
        self.assertEqual(b.display.cleared, 1)

    def test_modules_are_loaded_and_reloaded(self):
        s = self.start('[displays.a]\ntype = "fake"\n[[nowplaying.eggs]]\nmatch = "mine"\n')
        a = s.workers["a"]
        eggs = lambda: [e["match"].strip() for e in a._screens["nowplaying"].eggs]
        self.assertTrue(wait_for(lambda: a._screens and eggs() == ["mine"]))
        folder = os.path.join(self.dir, "modules", "New")
        os.makedirs(folder)
        with open(os.path.join(folder, "module.toml"), "w") as f:
            f.write('match = "new show"\n')
        s.check_config()
        self.assertTrue(wait_for(lambda: eggs() == ["mine", "new show"]))

    def test_control_socket(self):
        path = os.path.join(self.dir, "s.sock")
        sock = control.open_socket(path)
        self.addCleanup(sock.close)
        long = "ok\n" + "x" * 9000
        t = threading.Thread(target=lambda: (time.sleep(0.1), control.serve(sock, lambda c: long)))
        t.start()
        self.assertEqual(control.request("status", path), long)
        t.join()
        with self.assertRaises(SystemExit):
            control.open_socket(path)
