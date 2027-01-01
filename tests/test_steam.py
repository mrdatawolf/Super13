import os
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image, ImageDraw

from super13 import config, keyboard, mouse, openings
from super13.screens import COLOR_SCREENS, SCREENS
from super13.sources import playing, steam
from super13.web import WebWorker

NAME = "Moon Snails: Tides"


def track(title="Song", status="Playing"):
    return {"player": "vlc", "bus_name": "x", "status": status, "title": title, "file": "",
            "position": 1.0, "length": 100.0}


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root, self.proc = f"{d.name}/Steam", f"{d.name}/proc"
        self.library = f"{d.name}/Other [1] Library"
        for folder in (f"{self.root}/steamapps", f"{self.library}/steamapps", self.proc):
            os.makedirs(folder)
        with open(f"{self.root}/steamapps/libraryfolders.vdf", "w") as f:
            f.write(f'"libraryfolders"\n{{\n"1"\n{{\n"path"\t\t"{self.library}"\n}}\n}}\n')
        for p in (mock.patch.object(steam, "ROOTS", (self.root,)),
                  mock.patch.object(steam, "PROC", self.proc),
                  mock.patch.object(steam, "CACHE", f"{d.name}/cache"),
                  mock.patch.object(steam, "_log")):
            p.start()
            self.addCleanup(p.stop)

    def install(self, app="42", name=NAME, art=True, logo=(400, 160)):
        with open(f"{self.library}/steamapps/appmanifest_{app}.acf", "w") as f:
            f.write(f'"AppState"\n{{\n\t"appid"\t"{app}"\n\t"name"\t\t"{name}"\n}}\n')
        if art:
            folder = f"{self.root}/appcache/librarycache/{app}"
            os.makedirs(f"{folder}/abc", exist_ok=True)
            Image.linear_gradient("L").resize((1920, 620)).save(f"{folder}/library_hero.jpg")
            img = Image.new("RGBA", (640, 360))
            ImageDraw.Draw(img).rectangle((50, 50, 49 + logo[0], 49 + logo[1]), fill="#ff2020")
            img.save(f"{folder}/abc/logo.png")       # some are a folder further down

    def launch(self, app="42", pid=900, age=1.0):
        os.makedirs(f"{self.proc}/{pid}", exist_ok=True)
        with open(f"{self.proc}/{pid}/cmdline", "wb") as f:
            f.write(b"/x/reaper\0SteamLaunch\0AppId=%s\0--\0/x/game.exe\0" % app.encode())
        ticks = int((time.clock_gettime(time.CLOCK_BOOTTIME) - age) * os.sysconf("SC_CLK_TCK"))
        with open(f"{self.proc}/{pid}/stat", "w") as f:
            f.write(f"{pid} (a (b) c) S " + "0 " * 18 + f"{ticks} 0 0\n")

    def quit(self, pid=900):
        os.unlink(f"{self.proc}/{pid}/cmdline")
        os.unlink(f"{self.proc}/{pid}/stat")
        os.rmdir(f"{self.proc}/{pid}")


class SteamTest(Base):
    def test_command_lines(self):
        for line, want in ((b"/x/reaper\0SteamLaunch\0AppId=42\0--\0game\0", "42"),
                           (b"grep\0SteamLaunch AppId=42\0", None), (b"x\0SteamLaunch\0", None),
                           (b"x\0SteamLaunch\0AppId=../4\0", None), (b"", None)):
            self.assertEqual(steam.app_id(line), want, line)

    def test_finds_a_real_process(self):
        p = subprocess.Popen([sys.executable, "-c", "input()", "SteamLaunch", "AppId=987654321"],
                             stdin=subprocess.PIPE)
        try:
            with mock.patch.object(steam, "PROC", "/proc"):
                end = time.monotonic() + 5
                while steam._app_of(p.pid) is None and time.monotonic() < end:
                    time.sleep(0.01)
                self.assertEqual(steam._app_of(p.pid), "987654321")
                self.assertLess(steam._age(p.pid), 10)
        finally:
            p.communicate(b"\n")

    def test_follows_a_game(self):
        self.install(name=NAME + "\u2122")
        source = steam.SteamSource()
        self.assertIsNone(source.get(0))
        self.launch()
        self.assertIsNone(source.get(1))        # it doesn't look that often
        game = source.get(2)
        self.assertEqual((game["app"], game["name"], game["fresh"]), ("42", NAME, True))
        self.assertAlmostEqual(game["started"], 1, delta=0.5)
        self.launch(pid=901)                    # the launcher is replaced by another
        self.quit()
        self.assertIs(source.get(4), game)
        self.quit(901)
        self.assertIsNone(source.get(6))

    def test_leaves_some_alone(self):
        self.launch()                           # not in a library, so there's no name
        self.launch("228980", 901)
        self.assertIsNone(steam.SteamSource().get(0))
        self.install()
        self.assertIsNone(steam.SteamSource(enabled=False).get(0))
        self.assertIsNotNone(steam.SteamSource().get(0))
        with mock.patch.object(steam, "ROOTS", ("/none",)), mock.patch.object(steam, "running") as look:
            self.assertIsNone(steam.SteamSource().get(0))
            look.assert_not_called()

    def test_pictures(self):
        self.install()
        egg = steam.opening_for(self.root, "42", NAME)
        for key, size in (("intro", (160, 43)), ("splash", None), ("logo", None)):
            self.assertTrue(os.path.exists(egg[key]), key)
            with Image.open(os.path.splitext(egg[key])[0] + ".160x43.png") as img:
                self.assertEqual(img.mode, "1")
                self.assertIsNotNone(img.getbbox())
                self.assertTrue(img.width <= 160 and img.height <= 43)
                if size:
                    self.assertEqual(img.size, size)
        self.assertIsNone(egg["name"])
        with mock.patch.object(steam, "_make_hero") as hero, mock.patch.object(steam, "_make_logo") as logo:
            steam.opening_for(self.root, "42", NAME)        # already made
            hero.assert_not_called()
            os.utime(f"{self.root}/appcache/librarycache/42/abc/logo.png", (1, 1))
            steam.opening_for(self.root, "42", NAME)        # Steam has a new one
            hero.assert_not_called()
            logo.assert_called_once()

    def test_a_wide_logo_is_lettered_in_the_panel(self):
        self.install(logo=(500, 40))
        egg = steam.opening_for(self.root, "42", NAME)
        with Image.open(os.path.splitext(egg["logo"])[0] + ".160x43.png") as img:
            self.assertGreaterEqual(img.height, steam.LOW_LOGO)

    def test_missing_and_damaged_artwork(self):
        self.install(art=False)
        egg = steam.opening_for(self.root, "42", NAME)
        self.assertEqual((egg["intro"], egg["splash"], egg["logo"], egg["name"]), ("", "", "", NAME.upper()))
        self.install()
        with open(f"{self.root}/appcache/librarycache/42/abc/logo.png", "wb") as f:
            f.write(b"not a picture")
        egg = steam.opening_for(self.root, "42", NAME)
        self.assertEqual((egg["intro"], egg["name"]), ("", NAME.upper()))
        self.assertTrue(egg["splash"].endswith("hero.jpg"))


class PlayingTest(Base):
    def setUp(self):
        super().setUp()
        self.track = None
        self.settings = config.load("/none")[0]

    def source(self, show_game=True):
        media = SimpleNamespace(error=None, get=lambda now: (self.track, now))
        return playing.PlayingSource(media, steam.SteamSource(), self.settings["nowplaying"]["eggs"], show_game)

    def test_order(self):
        self.install()
        s = self.source()
        self.track = track()
        self.assertEqual(s.get(0)[0]["title"], "Song")
        self.launch()
        state = s.get(2)[0]
        self.assertEqual((state["title"], state["quiet"]), (NAME, False))
        over = s._opening[1]
        self.assertTrue(2 + 2 * steam.SECONDS < over < 30, over)
        state = s.get(over + 1)[0]              # the song comes back, without an opening
        self.assertEqual((state["title"], state["quiet"]), ("Song", True))
        self.track = track("Other")
        self.assertFalse(s.get(over + 2)[0]["quiet"])
        self.track = track("Other", "Paused")
        state = s.get(over + 3)[0]
        self.assertEqual((state["title"], state["quiet"]), (NAME, True))
        self.quit()
        self.assertEqual(s.get(over + 9)[0]["title"], "Other")

    def test_not_shown_after_the_opening(self):
        self.install()
        self.launch()
        s = self.source(show_game=False)
        self.assertEqual(s.get(0)[0]["title"], NAME)
        self.assertIsNone(s.get(60)[0])

    def test_already_running(self):
        self.install()
        self.launch(age=600)
        state = self.source().get(0)[0]
        self.assertTrue(state["quiet"])
        self.assertAlmostEqual(state["position"], 600, delta=1)

    def test_a_module_comes_first(self):
        self.install()
        egg = {**config.EGG_DEFAULTS, "match": "moon snails", "series_card": True}
        self.settings["nowplaying"]["eggs"] = [egg]
        self.launch()
        s = self.source()
        state = s.get(0)[0]
        entry, name = openings.find(s._entries, state)
        self.assertEqual((entry["match"], name), (" moon snails ", "TIDES"))
        self.settings["nowplaying"]["eggs"] = []
        self.assertIs(openings.find([], state)[0], state["egg"])

    def test_displays_agree_on_the_decoy(self):
        art = []
        for i in range(30):
            art.append(f"{self.root}/{i}.png")
            Image.new("1", (20 + i, 20), 1).save(art[-1])
        egg = {**config.EGG_DEFAULTS, "match": "joker", "splash": art[0], "transition": "katana",
               "decoys": art[1:]}
        self.settings["nowplaying"]["eggs"] = [egg]
        self.settings["displays"] = {"p": {**config.DISPLAY_DEFAULTS, "type": "web"}}
        sources = SimpleNamespace(media=self.source(), stats=None)
        low = SCREENS["nowplaying"](self.settings, (160, 43), sources)
        color = COLOR_SCREENS["nowplaying"](self.settings, (480, 320), sources)
        page = WebWorker("p", self.settings, sources)
        page._load(self.settings, sources)
        seen = set()
        for i in range(8):
            now = i * 100
            self.track = track(f"Joker {i}")
            picture = low.render(now)
            color.render(now)
            shown = page._look(now)["opening"]["cards"]
            pick = openings.find(color.eggs, color.state)[0]["intro"]
            width = Image.open(pick).width
            box = picture.getbbox()
            self.assertAlmostEqual((box[2] - box[0]) / (box[3] - box[1]), width / 20, delta=0.06)
            self.assertEqual(len(color._cards), 2)
            self.assertAlmostEqual(shown[0]["ratio"], width / 20, delta=0.01)
            self.assertEqual(page._look(now + 1)["opening"]["cards"], shown)
            seen.add(pick)
        self.assertGreater(len(seen), 1)

    def test_every_display(self):
        self.install()
        sources = SimpleNamespace(media=self.source(), stats=None)
        low = SCREENS["nowplaying"](self.settings, (160, 43), sources)
        color = COLOR_SCREENS["nowplaying"](self.settings, (480, 320), sources)
        self.settings["displays"] = {n: {**config.DISPLAY_DEFAULTS, "type": t}
                                     for n, t in (("p", "web"), ("k", "razer"), ("m", "redragon"))}
        page = WebWorker("p", self.settings, sources)
        lights = keyboard.KeyboardWorker("k", self.settings, sources)
        lights._restore = mock.Mock()           # there's no keyboard
        with mock.patch.object(mouse, "STATE", f"{self.root}/mouse.json"):
            mice = mouse.MouseWorker("m", self.settings, sources)
        for w in (page, lights, mice):
            w._load(self.settings, sources)

        def look(now):
            pictures = low.render(now), color.render(now)
            lights._look(now)
            mice._look(now)
            return *pictures, page._look(now)

        self.track = track()
        look(0)
        self.launch()
        *pictures, state = look(2)
        for picture in pictures:
            self.assertIsNotNone(picture.getbbox())
        self.assertTrue(low.opening(2))
        self.assertEqual(len(color._cards), 2)
        self.assertEqual(len(state["opening"]["cards"]), 2)
        self.assertTrue(state["media"]["game"])
        self.assertTrue(lights._opening)
        self.assertIsNone(mice._opening)        # its few openings are for modules
        for now, status in ((60, "Playing"), (62, "Paused"), (64, "Playing"), (66, "Paused")):
            self.track = track(status=status)
            *_, state = look(now)
            self.assertEqual(state["media"]["title"], "Song" if status == "Playing" else NAME)
            self.assertFalse(low.opening(now))
            self.assertEqual(color._cards, [])
            self.assertIsNone(state["opening"])


if __name__ == "__main__":
    unittest.main()
