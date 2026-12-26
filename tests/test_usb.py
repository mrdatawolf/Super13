import json
import os
import stat
import tempfile
import time
import unittest
from unittest import mock

from super13 import cli, config, usb, web

# A stand-in for adb. It keeps its state in state.json beside it.
FAKE = '''#!/usr/bin/env python3
import json, os, sys
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
s, args = json.load(open(path)), sys.argv[1:]
s["calls"].append(args)
if args[:1] == ["-s"]:
    args = args[2:]
code = 0
if args == ["devices", "-l"]:
    print("List of devices attached\\n" + s["devices"])
elif args == ["reverse", "--list"]:
    print("\\n".join("UsbFfs " + r for r in s["rules"]))
elif args[:2] == ["reverse", "--remove"]:
    s["rules"] = [r for r in s["rules"] if not r.startswith(args[2] + " ")]
elif args[:1] == ["reverse"]:
    if s.get("fail"):
        print("adb: error: cannot bind listener", file=sys.stderr)
        code = 1
    else:
        s["rules"].append(" ".join(args[1:]))
json.dump(s, open(path, "w"))
sys.exit(code)
'''
PHONE = "ABC123  device usb:3-1 product:shiba model:Pixel_8 device:shiba transport_id:1"


class UsbTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        path = os.path.join(d.name, "adb")
        with open(path, "w") as f:
            f.write(FAKE)
        os.chmod(path, stat.S_IRWXU)
        self.set(devices=PHONE, rules=[], calls=[])
        self.worker = mock.Mock()
        self.worker.open_on.return_value = []
        self.usb = usb.Usb(mock.Mock(**{"display.return_value": self.worker}))
        self.usb.enabled = self.usb.open_page = True
        self.usb.port = 5000
        for p in (mock.patch.object(usb, "find_adb", return_value=path),
                  mock.patch.object(usb, "plugged_in", return_value=True),
                  mock.patch.object(usb, "SETTLE", 0),
                  mock.patch.object(usb, "WAKE", 0), mock.patch.object(usb, "log")):
            p.start()
            self.addCleanup(p.stop)

    def set(self, **new):
        path = os.path.join(self.dir, "state.json")
        old = self.state() if os.path.exists(path) else {}
        with open(path, "w") as f:
            json.dump({**old, **new}, f)

    def state(self):
        with open(os.path.join(self.dir, "state.json")) as f:
            return json.load(f)

    def opened(self):
        return [c for c in self.state()["calls"] if "shell" in c]

    def test_plugging_in(self):
        self.assertEqual(self.usb.look(), "Connected to Pixel 8")
        self.assertEqual(self.state()["rules"], ["tcp:5000 tcp:5000"])
        self.assertIn("http://localhost:5000/?usb=", " ".join(self.opened()[0]))
        self.usb.look()
        self.assertEqual((len(self.state()["rules"]), len(self.opened())), (1, 1))  # once is enough
        self.set(rules=[])                      # adb forgot
        self.usb.look()
        self.assertEqual(len(self.state()["rules"]), 1)
        self.usb.port = 5001
        self.usb.look()
        self.assertEqual(self.state()["rules"], ["tcp:5001 tcp:5001"])
        self.usb.enabled = False
        self.assertEqual(self.usb.look(), "Off")
        self.assertEqual(self.state()["rules"], [])

    def test_a_page_already_open_is_left_alone(self):
        self.worker.open_on.return_value = ["Android over USB"]
        self.usb.look()
        self.assertEqual(self.opened(), [])
        self.set(rules=[])
        self.worker.open_on.return_value = ["Android at 192.168.1.9"]
        self.usb.open_page = False
        self.usb.look()
        self.assertEqual(self.opened(), [])

    def test_a_page_is_given_time_to_come_back(self):
        self.usb._wake.set()        # as when the settings have just been loaded
        self.worker.open_on.side_effect = [[], [], *[["Android over USB"]] * 9]
        with mock.patch.object(usb, "SETTLE", 5):
            self.usb.look()
        self.assertEqual(self.opened(), [])

    def test_the_old_tab_is_tried_before_a_new_address(self):
        def plug_in(ms):
            self.usb._connected.clear()
            before = len(self.opened())
            with mock.patch.object(usb.time, "time_ns", return_value=ms * 1_000_000):
                self.usb.look()
            return [c[c.index("-d") + 1] for c in self.opened()[before:]]
        first, second = (f"http://localhost:5000/?usb={n}" for n in (1, 2))
        self.assertEqual(plug_in(1), [first])
        self.assertEqual(plug_in(2), [first, second])       # the tab was dead
        self.worker.open_on.side_effect = [[], ["Android over USB"]]
        self.assertEqual(plug_in(3), [second])              # it was only paused

    def test_a_page_from_before_does_not_count(self):
        # Plugged back in before the old page was noticed to be gone.
        self.worker = web.WebWorker.__new__(web.WebWorker)
        self.worker._pages = {"x": (time.monotonic() - 1, "Android over USB")}
        self.usb.site.display.return_value = self.worker
        self.assertEqual(self.worker.open_on(), ["Android over USB"])
        self.usb.look()
        self.assertEqual(len(self.opened()), 1)

    def test_problems_are_explained(self):
        for state, words in (("unauthorized", "allow USB debugging"),
                             ("no permissions (user in plugdev group; are your udev rules wrong?); "
                              "see [http://developer.android.com/tools/device.html]", "isn't allowed"),
                             ("offline", "Waiting")):
            self.set(devices=f"ABC123  {state} usb:3-1 transport_id:1")
            self.assertIn(words, self.usb.look())
        self.set(devices="emulator-5554 device product:x model:y\n192.168.1.5:5555 device model:z")
        self.assertIn("Waiting", self.usb.look())       # not on a cable: left alone
        self.assertEqual(self.state()["rules"], [])
        self.set(devices=PHONE, fail=True)
        self.assertIn("cannot bind", self.usb.look())
        with mock.patch.object(usb, "find_adb", return_value=None):
            with self.assertRaisesRegex(usb.AdbError, "isn't installed"):
                self.usb.look()

    def test_adb_is_left_alone_without_a_phone(self):
        usb.plugged_in.return_value = False
        self.assertEqual(self.usb.look(), usb.WAITING)
        self.usb.site.display.return_value = None
        self.assertIn("phone page", self.usb.look())
        self.assertEqual(self.state()["calls"], [])

    def test_command_turns_the_page_on_too(self):
        path = os.path.join(self.dir, "config.toml")
        with mock.patch.object(config, "CONFIG_PATH", path), mock.patch("builtins.print") as said, \
                mock.patch.object(cli.control, "request",
                                  return_value="ok\nweb: http://x\nusb: Connected to Pixel 8"):
            cli.main(["usb", "on"])
            c = config.load()[0]
            self.assertTrue(c["usb"]["enabled"] and c["displays"]["phone"]["enabled"])
            said.assert_called_with("Connected to Pixel 8")
            cli.main(["usb", "off"])
            self.assertFalse(config.load()[0]["usb"]["enabled"])


class PluggedInTest(unittest.TestCase):
    def test_only_debugging_counts(self):
        with tempfile.TemporaryDirectory() as root:
            for i, parts in enumerate((("03", "01", "01"), ("ff", "42", "01"))):
                folder = os.path.join(root, f"3-{i}:1.0")
                os.makedirs(folder)
                for name, value in zip(("Class", "SubClass", "Protocol"), parts):
                    with open(os.path.join(folder, f"bInterface{name}"), "w") as f:
                        f.write(value + "\n")
                self.assertIs(usb.plugged_in(root), i == 1)
