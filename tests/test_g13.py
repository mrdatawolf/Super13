import unittest

from PIL import Image

from super13 import config
from super13.displays import g13hid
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
