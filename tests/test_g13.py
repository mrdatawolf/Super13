import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from super13 import config
from super13.displays import g13hid, g13light
from super13.displays.g13 import G13Display
from super13.screens import SCREENS

SIZE = (160, 43)


class G13Test(unittest.TestCase):
    def test_frame_layout(self):
        for x, y, byte, bit in ((0, 0, 32, 0), (159, 0, 191, 0), (3, 7, 35, 7),
                                (0, 8, 192, 0), (159, 42, 991, 2)):
            img = Image.new("1", SIZE)
            img.putpixel((x, y), 255)
            want = bytearray(992)
            want[0], want[byte] = 3, 1 << bit
            self.assertEqual(g13hid.pack(img), bytes(want), (x, y))
        with self.assertRaises(ValueError):
            g13hid.pack(Image.new("1", (160, 44)))

    def test_clock_options_fit(self):
        for options in ({}, {"seconds": False}, {"date": False}, {"twelve_hour": True},
                        {"twelve_hour": True, "seconds": False, "date_format": "%d/%m"}):
            with self.subTest(options):
                c = config.load("/none")[0]
                c["clock"].update(options)
                img = SCREENS["clock"](c, SIZE, None).render(0)
                self.assertEqual(img.size, SIZE)
                left, top, right, bottom = img.getbbox()
                self.assertTrue(left > 0 and right < 160, "touches the edge")
                date_rows = img.crop((0, 33, 160, 43)).getbbox()
                if options.get("date", True):
                    self.assertIsNotNone(date_rows)

    def test_light_is_kept_while_settling(self):
        d = G13Display({**config.DISPLAY_DEFAULTS, "type": "g13"})
        with mock.patch.object(g13hid, "LCD"), mock.patch.object(g13light, "set_brightness") as light:
            d.open()
            self.assertEqual(d.tend(100), 2)
            light.assert_called_once_with(60)
            d.tend(101)
            self.assertEqual(light.call_count, 1)
            d.tend(102)
            self.assertEqual(light.call_count, 2)
            self.assertIsNone(d.tend(131))      # then it's up to the light key
            self.assertEqual(light.call_count, 2)
            d.options = {**d.options, "brightness": 90}
            d.tend(200)
            light.assert_called_with(90)
            d.close()
            d.open()                            # plugged in again
            d.tend(300)
            self.assertEqual(light.call_count, 4)

    def test_light_through_upower(self):
        levels = {"/a": 0, "/other": 5}
        natives = {"/a": "/sys/x/leds/g13:rgb:kbd_backlight", "/other": "/sys/x/leds/tpacpi::kbd_backlight"}

        def call(path, iface, method, args=None):
            if method == "EnumerateKbdBacklights":
                return (list(levels),)
            if method == "Get":
                return (natives[path],)
            if method == "SetBrightness":
                levels[path] = args.unpack()[0]
                return ()
            return (levels[path],)
        with mock.patch.object(g13light, "_call", call):
            g13light.set_brightness(60)
        self.assertEqual(levels, {"/a": 60, "/other": 5})

    def test_light_through_the_kernel(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(g13light, "LEDS", d), \
                mock.patch.object(g13light, "Gio", None):
            with self.assertRaises(OSError):
                g13light.set_brightness(60)
            os.mkdir(os.path.join(d, g13light.LIGHT))
            path = os.path.join(d, g13light.LIGHT, "brightness")
            with open(path, "w") as f:
                f.write("0\n")
            g13light.set_brightness(60)
            with open(path) as f:
                self.assertEqual(f.read(), "60")
