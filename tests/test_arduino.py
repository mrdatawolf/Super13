import os
import pty
import random
import select
import tempfile
import threading
import time
import tty
import unittest
from unittest import mock

from PIL import Image, ImageChops, ImageDraw

from super13 import config, workers
from super13.displays import arduino
from super13.screens import COLOR_SCREENS, SCREENS
from super13.screens.coloreffects import EFFECTS
from super13.screens.phonecode import PhoneCodeScreen
from super13.screens.transitions import KUNAI_TIME, THROW, TRANSITIONS

SIZE = arduino.ArduinoDisplay.size


def unpack(take, screen):
    """Draw one block on screen (a list of rows) just as super13.ino does.
    take() gives the next byte. Returns whether the block was right."""
    a = b = 0

    def byte():
        nonlocal a, b
        v = take()
        a = a + v & 255
        b = b + a & 255
        return v

    def two():
        return byte() << 8 | byte()
    x, y, w, h = two(), two(), two(), two()
    if not w or not h or x + w > SIZE[0] or y + h > SIZE[1]:
        return False
    out, seen, last = [], [0] * 64, 0
    while len(out) < w * h:
        op = byte()
        n = op & 63
        if op < 0x40:
            out += [last] * (n + 1 if n < 62 else 63 + byte() if n == 62 else two() + 1)
            continue
        if op < 0x80:
            last = seen[n]
            out.append(last)
            continue
        if op < 0xC0:
            new = [((last >> 11) + (n >> 4) - 2 & 31) << 11
                   | ((last >> 5 & 63) + (n >> 2 & 3) - 2 & 63) << 5 | (last & 31) + (n & 3) - 2 & 31]
        else:
            new = [two() for _ in range(n + 1)]
        for last in new:
            seen[((last >> 8) * 5 + (last & 255) * 11 & 255) >> 2] = last
            out.append(last)
    if len(out) != w * h:
        return False
    for row in range(h):
        screen[y + row][x:x + w] = out[row * w:(row + 1) * w]
    sums = a, b
    return (take(), take()) == sums


class FakeUno(threading.Thread):
    """The other end of a serial port, with a screen."""

    def __init__(self, hello=b"S13 1 480 320 1024\n", damage=False):
        super().__init__(daemon=True)
        self.fd, slave = pty.openpty()
        tty.setraw(slave)
        self.path, self.slave = os.ttyname(slave), slave
        self.hello, self.damage = hello, damage
        self.screen = [[0] * SIZE[0] for _ in range(SIZE[1])]
        self.blocks = self.used = 0
        self.waiting, self.most = b"", 0
        self.done = False

    def take(self):
        while not self.waiting:
            if self.done:
                raise EOFError
            if select.select([self.fd], [], [], 0.05)[0]:
                self.waiting = os.read(self.fd, 65536)
                self.most = max(self.most, len(self.waiting))
        v, self.waiting = self.waiting[0], self.waiting[1:]
        self.used += 1
        if self.used % 64 == 0:
            os.write(self.fd, b".")
        return v

    def run(self):
        try:
            time.sleep(0.15)        # the port is emptied as it's opened
            os.write(self.fd, b"\x00junk" + self.hello)
            while True:
                fine = self.take() == ord("B") and unpack(self.take, self.screen)
                self.blocks += 1
                os.write(self.fd, b"K" if fine and not self.damage else b"E")
        except (EOFError, OSError):
            pass

    def stop(self):
        self.done = True
        self.join()
        os.close(self.fd)
        os.close(self.slave)


def picture(seed=1):
    rng = random.Random(seed)
    img = Image.linear_gradient("L").resize(SIZE).convert("RGB")
    d = ImageDraw.Draw(img)
    for _ in range(12):
        x, y = rng.randrange(400), rng.randrange(280)
        d.ellipse((x, y, x + 70, y + 30), fill=tuple(rng.randrange(256) for _ in range(3)))
    return img


class PackTest(unittest.TestCase):
    def test_every_kind_of_pixel_survives(self):
        rng = random.Random(3)
        runs = [c for n in (1, 62, 63, 318, 319, 5000) for c in [rng.randrange(65536)] * n]
        for name, w, pixels in (
                ("runs", 1, runs[:320]), ("noise", 480, [rng.randrange(65536) for _ in range(9600)]),
                ("few colors", 100, [rng.choice((0, 9, 0xFFFF)) for _ in range(5000)]),
                ("one color", 480, [0x1234] * 480 * 320), ("black", 480, [0] * 480 * 320),
                ("gradient", 256, [v % 32 << 11 | v % 64 << 5 | v % 32 for v in range(1024)]),
                ("long runs", 113, (runs + [0] * 113)[:len(runs) // 113 * 113])):
            with self.subTest(name):
                h = len(pixels) // w
                data = iter(arduino.pack(0, 0, w, h, pixels))
                screen = [[1] * SIZE[0] for _ in range(SIZE[1])]
                self.assertEqual(next(data), ord("B"))
                self.assertTrue(unpack(lambda: next(data), screen))
                self.assertEqual([c for row in screen[:h] for c in row[:w]], pixels)
                self.assertIsNone(next(data, None))

    def test_changes_cover_what_changed_and_little_else(self):
        old = picture()
        self.assertEqual(arduino.changes(old, old), [])
        new = old.copy()
        d = ImageDraw.Draw(new)
        d.rectangle((400, 10, 440, 30), fill="red")
        d.rectangle((20, 200, 300, 208), fill="blue")
        boxes = arduino.changes(old, new)
        fixed = old.copy()
        for box in boxes:
            fixed.paste(new.crop(box), box)
        self.assertEqual(fixed.tobytes(), new.tobytes())
        self.assertLess(sum((r - l) * (b - t) for l, t, r, b in boxes), 41 * 21 + 281 * 9 + 500)


class DisplayTest(unittest.TestCase):
    def uno(self, **kinds):
        uno = FakeUno(**kinds)
        self.addCleanup(uno.stop)
        # A pretend port has no reset line.
        patch = mock.patch.object(arduino, "restart")
        patch.start()
        self.addCleanup(patch.stop)
        display = arduino.ArduinoDisplay({"device": uno.path})
        self.addCleanup(display.close)
        uno.start()
        return uno, display

    def shows(self, uno, img):
        return [c for row in uno.screen for c in row] == arduino.colors(img)

    def test_pictures_arrive(self):
        uno, display = self.uno()
        display.open()
        for seed in (1, 2):
            display.show(picture(seed))
            self.assertTrue(self.shows(uno, picture(seed)))
        before = uno.used
        img = picture(2)
        ImageDraw.Draw(img).rectangle((100, 100, 120, 110), fill="white")
        display.show(img)
        self.assertTrue(self.shows(uno, img))
        self.assertLess(uno.used - before, 1000)
        self.assertLessEqual(uno.most, 1024)
        display.clear()
        self.assertFalse(any(map(any, uno.screen)))

    def test_damage_is_an_error(self):
        _, display = self.uno(damage=True)
        with self.assertRaisesRegex(OSError, "damaged"):
            display.open()
            display.show(picture())

    def test_another_program_is_left_alone_for_a_while(self):
        for hello, why in ((b"hello\n", "arduino upload"), (b"S13 9 480 320 1024\n", "version 9"),
                           (b"S13 1 320 240 1024\n", "320x240")):
            with self.subTest(why), mock.patch.object(arduino, "HELLO_TIME", 0.5):
                _, display = self.uno(hello=hello)
                for _ in range(2):
                    with self.assertRaisesRegex(OSError, why):
                        display.open()
                with mock.patch.object(arduino, "Link") as link, self.assertRaises(OSError):
                    display.open()
                link.assert_not_called()

    def test_find_only_takes_an_uno(self):
        with tempfile.TemporaryDirectory() as root:
            for name, vendor, product in (("ttyACM0", "2886", "1668"), ("ttyACM1", "2341", "0043")):
                self.assertIsNone(arduino.find(os.path.join(root, "tty")))
                usb = os.path.join(root, "usb", name)
                os.makedirs(os.path.join(usb, "1.0"))
                os.makedirs(os.path.join(root, "tty", name))
                os.symlink(os.path.join(usb, "1.0"), os.path.join(root, "tty", name, "device"))
                for f, text in (("idVendor", vendor), ("idProduct", product)):
                    with open(os.path.join(usb, f), "w") as out:
                        out.write(text + "\n")
            self.assertEqual(arduino.find(os.path.join(root, "tty")), "/dev/ttyACM1")


class ColorScreensTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.settings = config.load("/none")[0]
        self.state = None
        self.media = mock.Mock(error=None)
        self.media.get.side_effect = lambda now: (self.state, now)
        gb = 1024 ** 3
        self.stats = {"cpu": {"percent": None, "temp": None}, "gpu": None, "memory": None,
                      "network": None}
        self.full = {"cpu": {"percent": 100, "temp": 60}, "memory": {"used": gb, "total": 2 * gb},
                     "gpu": {"percent": 0, "temp": None, "used": None, "total": None},
                     "network": {"down": 1e9, "up": 0}}
        self.sources = mock.Mock(media=self.media, notices=None, stats=mock.Mock(get=lambda now: self.stats))

    def screen(self, name):
        return COLOR_SCREENS[name](self.settings, SIZE, self.sources)

    def play(self, title, status="Playing", **more):
        self.state = {"player": "v", "status": status, "title": title, "file": "", "position": 5.0,
                      "length": 100.0, **more}

    def art(self, name, color):
        path = os.path.join(self.dir.name, name + ".png")
        Image.new("RGB", (400, 200), color).save(path)
        return path

    def has(self, img, color):
        return any(c == color for _, c in img.getcolors(1 << 20))

    def test_all_screens_draw_with_and_without_data(self):
        self.assertEqual(set(COLOR_SCREENS), set(SCREENS))
        for twelve in (False, True):
            self.settings["clock"]["twelve_hour"] = twelve
            for name in COLOR_SCREENS:
                screen = self.screen(name)
                for stats in (self.stats, self.full):
                    self.stats = stats
                    img = screen.render(1.0)
                    self.assertEqual((img.size, img.mode), (SIZE, "RGB"))
                    self.assertIsNotNone(img.getbbox())
        for more in ({}, {"length": None}, {"position": None}, {"status": "Stopped"},
                     {"position": 500.0}, {"title": "word " * 60}, {"title": "x" * 300}, {"title": ""}):
            with self.subTest(more):
                self.play(**{"title": "A film", **more})
                self.assertEqual(self.screen("nowplaying").render(1.0).size, SIZE)

    def test_opening_words_and_pause(self):
        red, blue, green = (255, 0, 0), (0, 0, 255), (0, 255, 0)
        self.settings["nowplaying"]["eggs"] = [{
            **config.EGG_DEFAULTS, "match": "film", "intro": self.art("a", red),
            "splash": self.art("b", blue), "logo": self.art("c", green), "transition": "kunai",
            "shout": "HEY", "splash_seconds": 6.0}]
        screen, yellow = self.screen("nowplaying"), (255, 210, 30)
        self.play("Film")
        hit, change = 24 + KUNAI_TIME * THROW[1], 24 + KUNAI_TIME
        for now, shown, words in ((20, red, False), (hit - 0.05, red, False), (hit + 0.05, red, True),
                                  (24 + KUNAI_TIME * 0.4, red, True), (change + 0.05, blue, False),
                                  (change + 5.9, blue, False), (change + 7.7, green, False)):
            img = screen.render(now)
            with self.subTest(now):
                self.assertTrue(self.has(img, shown))
                self.assertEqual(self.has(img, yellow), words)
        screen.render(20)
        self.play("Film", "Paused")
        self.assertTrue(self.has(screen.render(60), blue))

    def test_effects_start_and_end_with_the_pictures(self):
        self.assertEqual(set(EFFECTS), set(TRANSITIONS))
        old, new = Image.new("RGB", SIZE), Image.new("RGB", SIZE)
        ImageDraw.Draw(old).rectangle((60, 90, 400, 200), fill="yellow")
        ImageDraw.Draw(new).ellipse((150, 40, 350, 280), fill="red")
        for name, effect in EFFECTS.items():
            with self.subTest(name):
                self.assertEqual(effect(old, new, 0).tobytes(), old.tobytes())
                self.assertEqual(effect(old, new, 1).tobytes(), new.tobytes())
                for t in (0.02, 0.3, 0.5, 0.7, 0.99):
                    img = effect(old, new, t)
                    self.assertEqual((img.size, img.mode), (SIZE, "RGB"))
                    self.assertEqual(img.tobytes(), effect(old, new, t).tobytes())

    def test_lightning_lights_the_whole_screen_once(self):
        black, lit = Image.new("RGB", SIZE), []
        for i in range(241):
            img = EFFECTS["lightning"](black, black, i / 240)
            lit.append(img.convert("L").resize((1, 1), Image.BOX).getpixel((0, 0)) > 90)
        self.assertEqual(sum(b and not a for a, b in zip(lit, lit[1:])), 1)

    def test_slide_ends_in_the_logos_place(self):
        self.settings["nowplaying"]["eggs"] = [{
            **config.EGG_DEFAULTS, "match": "film", "splash": self.art("a", (0, 0, 255)),
            "logo": self.art("b", (0, 0, 255)), "splash_seconds": 6.0}]
        screen = self.screen("nowplaying")
        self.play("Film")
        screen.render(20)
        self.assertEqual(screen.render(26.01).getpixel((240, 160)), (0, 0, 255))
        self.assertEqual(screen.next_update(26.01), 0)
        nearly, after = screen.render(27.599), screen.render(27.61)
        self.assertGreater(screen.next_update(27.61), 0)
        differs = ImageChops.difference(nearly, after).convert("L").point(lambda v: 255 if v else 0)
        self.assertLess(differs.histogram()[255], 1500)

    def test_opening_waits_for_loading(self):
        red, blue = (255, 0, 0), (0, 0, 255)
        self.settings["nowplaying"]["eggs"] = [{
            **config.EGG_DEFAULTS, "match": "film", "intro": self.art("a", red), "splash": self.art("b", blue)}]
        screen = self.screen("nowplaying")
        self.play("Film", "Paused")
        screen.render(20)
        self.play("Film")
        self.assertTrue(self.has(screen.render(40), red))
        self.play("Film", "Paused")
        self.assertTrue(self.has(screen.render(43), red))
        self.assertTrue(self.has(screen.render(47), blue))
        screen.render(60)
        self.play("Film")
        self.assertFalse(self.has(screen.render(61), red))

    def test_wakes_for_the_next_card(self):
        self.settings["nowplaying"]["eggs"] = [{
            **config.EGG_DEFAULTS, "match": "film", "splash": self.art("a", (9, 9, 200)),
            "splash_seconds": 6.0}]
        screen = self.screen("nowplaying")
        self.play("Film")
        screen.render(20)
        self.assertLessEqual(screen.next_update(25.9), 0.1001)

    def test_eight_bit_enlarges_the_g13s_picture(self):
        shown = []
        self.settings["displays"] = {"a": {**config.DISPLAY_DEFAULTS, "type": "arduino"}}
        self.play("Some Film")
        w = workers.PictureWorker("a", self.settings, self.sources)
        with mock.patch.multiple(w.display, open=mock.Mock(), show=shown.append, where=lambda: ""), \
                mock.patch.object(workers, "log"):
            for on in (True, False):
                w._load({**self.settings, "eight_bit": on}, self.sources)
                w._step(10.0)
        low, color = shown
        self.assertEqual((low.mode, low.size, color.size), ("RGB", SIZE, SIZE))
        self.assertEqual({c for _, c in low.getcolors()}, {(0, 0, 0), (255, 255, 255)})
        self.assertGreater(len(color.getcolors(1 << 20)), 2)
        top = (320 - 43 * 3) // 2
        self.assertTrue(top <= low.getbbox()[1] and low.getbbox()[3] <= top + 43 * 3)
        small = low.crop((0, top, 480, top + 129)).resize((160, 43), Image.NEAREST)
        self.assertEqual(small.resize((480, 129), Image.NEAREST).tobytes(), low.crop((0, top, 480, top + 129)).tobytes())

    def test_phone_code_is_dark_on_light(self):
        img = PhoneCodeScreen("192.168.1.2", 5000, SIZE, True).render(0)
        self.assertEqual((img.size, img.mode, img.getpixel((2, 2))), (SIZE, "RGB", (255, 255, 255)))


if __name__ == "__main__":
    unittest.main()
