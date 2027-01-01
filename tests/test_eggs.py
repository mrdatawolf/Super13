import os
import tempfile
import time
import unittest
from unittest import mock

from PIL import Image

from super13 import config
from super13.openings import match_pattern, series_name, shown_title
from super13.screens import SCREENS, transitions
from super13.screens.base import lettering

SIZE = (160, 43)


class NameTest(unittest.TestCase):
    def test_series_name(self):
        sw, br = match_pattern("star wars"), match_pattern("blade runner")
        for pattern, title, want in (
                (sw, "Star Wars: Andor S01E02", "Andor"),
                (sw, "Star Wars Episode IV - A New Hope (1977)", "A New Hope"),
                (sw, "Star Wars Episode IV", "Episode IV"),
                (sw, "Star Wars", None),
                (sw, "Star Wars S01E01", None),
                (br, "Blade Runner 2049", "2049"),
                (br, "Blade Runner 2049 2017 1080p BluRay x265", "2049"),
                (br, "Blade Runner 1982", None),
                (br, "Blade Runner: Black Lotus S01E03", "Black Lotus"),
                (br, "Blade Runner " + "x" * 60, None)):
            with self.subTest(title):
                self.assertEqual(series_name(title, pattern), want)

    def test_lettering_fits_and_is_quick(self):
        for text in ("ANDOR", "THE EMPIRE STRIKES BACK", "A B C D E F G H I J K L", "W" * 40):
            for box in ((156, 39), (51, 39)):
                start = time.perf_counter()
                img = lettering(text, box)
                self.assertLess(time.perf_counter() - start, 1)
                self.assertTrue(img.width <= box[0] and img.height <= box[1])
                self.assertIsNotNone(img.getbbox())


    def test_shown_title(self):
        for title, want in (
                ("The Last Samurai 2003.1080p", "The Last Samurai"),
                ("The Last Samurai (2003) [1080p] [BluRay]", "The Last Samurai"),
                ("Highlander 1986 REMASTERED 1080p BluRay x264-GRP", "Highlander"),
                ("Highlander (1986 720p)", "Highlander"), ("Highlander (1986)", "Highlander"),
                ("Dune 2021 2160p UHD", "Dune"), ("Dune 2021 4K", "Dune"),
                ("Blade Runner 2049 2017 1080p", "Blade Runner 2049"),
                ("Blade Runner 2049 1080p WEB-DL", "Blade Runner 2049"),
                ("1917 2019 1080p", "1917"), ("2012 1080p", "2012"), ("1080p", "1080p"),
                ("Ahsoka S01E01 Master and Apprentice 1080p WEB h264", "Ahsoka S01E01 Master and Apprentice"),
                # These may be part of the name.
                ("Death Race 2000", "Death Race 2000"), ("Fantastic Mr.", "Fantastic Mr."),
                ("Charlotte's Web", "Charlotte's Web"), ("The Remastered Life", "The Remastered Life"),
                ("My 4K test", "My 4K test"), ("The 1080 Club", "The 1080 Club")):
            with self.subTest(title):
                self.assertEqual(shown_title({"title": title, "file": "a.mkv"}), want)
        for file in ("", "watch", "a.flac"):        # not a video file: left alone
            for title in ("Song (1999)", "4K or 1080p: which is better?"):
                self.assertEqual(shown_title({"title": title, "file": file}), title)
        # Beside a logo that says the name.
        for match, title, want in (
                ("the last samurai", "The Last Samurai 2003.1080p", "The Last Samurai"),
                ("the last samurai", "The Last Samurai 2003", "The Last Samurai"),
                ("blade runner", "Blade Runner 2049 2017 1080p", "2049"),
                ("ahsoka", "Ahsoka S01E01 1080p", "S01E01")):
            with self.subTest(title, match=match):
                self.assertEqual(shown_title({"title": title, "file": "a.mkv"}, match_pattern(match)), want)


class SequenceTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.art = {}
        for i, name in enumerate(("franchise", "series", "logo")):
            path = os.path.join(d.name, name + ".png")
            img = Image.new("1", (53, 43) if name == "logo" else SIZE)
            img.paste(1, (10 * i, 0, 10 * i + 7, 40))
            img.save(path)
            self.art[name] = (path, img)

    def screen(self, **egg):
        c = config.load("/none")[0]
        c["nowplaying"]["eggs"] = [{**config.EGG_DEFAULTS, **egg}]
        self.state = None
        media = mock.Mock(error=None)
        media.get.side_effect = lambda now: (self.state, now)
        return SCREENS["nowplaying"](c, SIZE, mock.Mock(media=media))

    def play(self, title, status="Playing", file=""):
        self.state = {"player": "vlc", "status": status, "title": title, "file": file,
                      "position": 1.0, "length": 100.0}

    def same(self, img, name):
        return img.tobytes() == self.art[name][1].tobytes()

    def test_intro_then_splash_then_normal(self):
        s = self.screen(match="ahsoka", intro=self.art["franchise"][0],
                        splash=self.art["series"][0], logo=self.art["logo"][0])
        self.play("Ahsoka S01E01")
        self.assertTrue(self.same(s.render(20), "franchise"))
        self.assertTrue(self.same(s.render(25.8), "franchise"))
        self.assertAlmostEqual(s.next_update(25.8), 0.2)
        self.assertTrue(self.same(s.render(26), "series"))
        self.assertTrue(self.same(s.render(31.8), "series"))
        normal = s.render(34)
        self.assertEqual(normal.crop((0, 0, 53, 43)).tobytes(), self.art["logo"][1].tobytes())
        self.play("Ahsoka S01E02")
        self.assertTrue(self.same(s.render(40), "franchise"))

    def test_a_corrected_title_doesnt_restart_it(self):
        s = self.screen(match="ahsoka", splash=self.art["series"][0])
        self.play("Ahsoka.S01E01", file="Ahsoka.S01E01.mkv")
        s.render(20)
        self.play("Ahsoka S01E01", file="Ahsoka.S01E01.mkv")
        s.render(22)
        self.assertFalse(self.same(s.render(27), "series"))

    def test_series_card(self):
        s = self.screen(match="star wars", titles="andor, rogue one", series_card=True,
                        splash=self.art["franchise"][0], logo=self.art["logo"][0])
        for title in ("Andor S01E01", "Star Wars - Andor S01E01"):
            self.play(title)
            self.assertTrue(self.same(s.render(20), "franchise"))
            card = s.render(26)
            self.assertFalse(self.same(card, "franchise"))
            self.assertEqual(card.tobytes(), s.render(31.8).tobytes())
            self.assertNotEqual(card.tobytes(), s.render(34).tobytes())
        self.play("Star Wars")      # no series: franchise art, then its logo
        s.render(40)
        self.assertEqual(s.render(48).crop((0, 0, 53, 43)).tobytes(),
                         self.art["logo"][1].tobytes())
        self.play("Pandora")        # whole words only
        self.assertFalse(self.same(s.render(60), "franchise"))

    def test_slide_into_the_panel(self):
        s = self.screen(match="ahsoka", splash=self.art["series"][0], logo=self.art["logo"][0])
        self.play("Ahsoka S01E01")
        s.render(20)
        first = s.render(26)
        self.assertTrue(self.same(first, "series"))     # starts where the card was
        frames = [s.render(26 + i * 0.08) for i in range(1, 20)]
        self.assertTrue(all(f.size == SIZE for f in frames))
        self.assertGreater(len({f.tobytes() for f in frames}), 10)
        self.assertEqual(s.next_update(27.52), 0)
        s.render(27.6)
        self.assertGreater(s.next_update(27.6), 0)      # over: back to normal redraws

    def test_pausing_during_the_slide_shows_the_splash(self):
        s = self.screen(match="ahsoka", intro=self.art["franchise"][0],
                        splash=self.art["series"][0], logo=self.art["logo"][0])
        self.play("Ahsoka S01E01")
        s.render(20)
        s.render(32.4)
        self.play("Ahsoka S01E01", status="Paused")
        self.assertEqual(s.render(32.8).crop((40, 0, 160, 43)).tobytes(),
                         self.art["series"][1].crop((40, 0, 160, 43)).tobytes())
        self.assertGreater(s.next_update(32.8), 0)

    def test_scrolling_between_cards(self):
        s = self.screen(match="ahsoka", intro=self.art["franchise"][0], transition="scroll",
                        splash=self.art["series"][0], logo=self.art["logo"][0])
        self.play("Ahsoka S01E01")
        s.render(20)
        self.assertTrue(self.same(s.render(23.8), "franchise"))     # still for 4 seconds
        self.assertAlmostEqual(s.next_update(23.8), 0.2)
        half = s.render(25)       # 47 rows in all, so 24 (rounded) by half way
        self.assertEqual(s.next_update(25), 0)
        self.assertEqual(half.crop((0, 0, 160, 19)).tobytes(),
                         self.art["franchise"][1].crop((0, 24, 160, 43)).tobytes())
        self.assertEqual(half.crop((0, 23, 160, 43)).tobytes(),
                         self.art["series"][1].crop((0, 0, 160, 20)).tobytes())
        self.assertTrue(s.opening(25))
        for now in (26, 31.8):      # then the series for its full 6 seconds
            self.assertTrue(self.same(s.render(now), "series"))
        s.render(32.8)
        self.assertEqual(s.next_update(32.8), 0)    # the slide is unchanged
        self.assertTrue(s.opening(32.8))
        self.assertFalse(s.opening(40))
        self.play("Ahsoka S01E02")
        s.render(40)
        self.play("Ahsoka S01E02", status="Paused")
        s.render(45)
        self.assertEqual(s.next_update(45), 0)      # an opening carries on through a pause
        s.render(60)
        self.assertGreater(s.next_update(60), 0)

    def test_opening_waits_for_loading(self):
        s = self.screen(match="ahsoka", intro=self.art["franchise"][0], splash=self.art["series"][0])
        self.play("Ahsoka", status="Paused")
        s.render(20)
        self.play("Ahsoka")
        self.assertTrue(self.same(s.render(40), "franchise"))
        self.play("Ahsoka", status="Paused")        # some pause again just after starting
        for now, name in ((43, "franchise"), (46, "series")):
            # The same picture, apart from the pause sign at the top.
            below = (0, 12, 160, 43)
            self.assertEqual(s.render(now).crop(below).tobytes(), self.art[name][1].crop(below).tobytes())
        s.render(60)
        self.play("Ahsoka")         # it's only shown once
        self.assertFalse(self.same(s.render(61), "franchise"))

    def test_rain_between_cards(self):
        s = self.screen(match="blade runner", transition="rain", series_card=True,
                        splash=self.art["franchise"][0])
        self.play("Blade Runner 2049")
        s.render(20)
        self.assertTrue(self.same(s.render(23.8), "franchise"))     # still for 4 seconds
        series = s.render(27.4)     # 2 seconds of rain and 1.2 of wiping
        self.assertEqual(series.tobytes(), s.render(33).tobytes())
        wiping = s.render(26.6)
        self.assertEqual(wiping.crop((0, 0, 70, 43)).tobytes(),
                         series.crop((0, 0, 70, 43)).tobytes())
        self.assertEqual(s.next_update(26.6), 0)
        self.play("Blade Runner")   # nothing to change to: no rain
        s.render(40)
        self.assertTrue(self.same(s.render(45), "franchise"))

    def test_rain_washes_everything_away(self):
        full, blank = Image.new("1", SIZE, 1), Image.new("1", SIZE)
        lit = []
        for i in range(0, 100):
            img = blank.copy()
            transitions.rain(img, full, blank, i / 160)
            lit.append(160 * 43 - img.histogram()[0])
        self.assertGreater(lit[0], 5000)
        self.assertLess(lit[-1], 600)       # only the falling lines are left

    def test_transitions_start_and_end_with_the_pictures(self):
        old, new = Image.new("1", SIZE), Image.new("1", SIZE)
        old.paste(1, (20, 10, 60, 30))
        new.paste(1, (90, 5, 150, 40))
        for name in ("lightning", "blossoms", "kunai", "web", "webbing", "sand", "speed", "beam", "pullback", "inscription", "katana", "trunk", "montage", "breath", "gust", "overwrite", "slime"):
            def at(t):
                img = Image.new("1", SIZE)
                transitions.TRANSITIONS[name][0](img, old, new, t)
                return img.tobytes()
            with self.subTest(name):
                self.assertEqual(at(0), old.tobytes())
                self.assertEqual(at(1), new.tobytes())
                self.assertNotIn(at(0.5), (old.tobytes(), new.tobytes()))
                self.assertEqual(at(0.5), at(0.5))

    def test_shout_is_part_of_the_first_picture(self):
        art = {"intro": self.art["franchise"][0], "splash": self.art["series"][0]}
        for transition, before, during in (("kunai", True, False), ("scroll", False, False)):
            with self.subTest(transition):
                plain = self.screen(match="show", transition=transition, **art)
                loud = self.screen(match="show", transition=transition, shout="HEY", **art)
                self.play("Show")
                same = [plain.render(t).tobytes() == loud.render(t).tobytes()
                        for t in (20, 21.9, 22.1, 25.2, 29.9)]
                self.assertEqual(same, [True, True, before, during, True])

    def test_lightning_does_not_flash_quickly(self):
        # More than three flashes in a second can cause seizures.
        times = [at for at, _ in transitions.STRIKES] + [transitions.CROSSING[1]]
        self.assertGreaterEqual(min(b - a for a, b in zip(times, times[1:])), 0.45)

    def test_an_article_alone_is_not_a_name(self):
        pattern = match_pattern("lord of the rings")
        self.assertIsNone(series_name("The Lord of the Rings (1978)", pattern))
        self.assertEqual(series_name("Lord of the Rings: The Rings of Power S01E01", pattern), "The Rings of Power")
        self.assertEqual(shown_title({"title": "The Lord of the Rings", "file": ""}, pattern), "The Lord of the Rings")

    def test_half_of_a_pair_is_not_a_name(self):
        for title, name in (("Deadpool & Wolverine", "deadpool"), ("Deadpool & Wolverine", "wolverine")):
            self.assertEqual(shown_title({"title": title, "file": ""}, match_pattern(name)), title)
        self.assertEqual(shown_title({"title": "Deadpool 2", "file": ""}, match_pattern("deadpool")), "2")

    def test_unknown_transition_is_a_straight_cut(self):
        with mock.patch("builtins.print") as said:
            s = self.screen(match="ahsoka", intro=self.art["franchise"][0], transition="nope",
                            splash=self.art["series"][0])
        said.assert_called_once()
        self.play("Ahsoka")
        s.render(20)
        self.assertTrue(self.same(s.render(25.8), "franchise"))
        self.assertTrue(self.same(s.render(26), "series"))
