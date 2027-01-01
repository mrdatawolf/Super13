import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from super13 import config, modules, openings
from super13.screens import SCREENS


class ModulesTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def make(self, name, toml, *pictures, root=None):
        folder = os.path.join(root or self.root, name)
        os.makedirs(folder, exist_ok=True)
        if toml is not None:
            with open(os.path.join(folder, "module.toml"), "w") as f:
                f.write(toml)
        for p in pictures:
            Image.new("1", (160, 43), 1).save(os.path.join(folder, p + ".png"))

    def path(self, name):
        return os.path.join(self.root, name)

    def load(self, *roots):
        entries, problems = modules.load(list(roots) or [self.root])
        return {e["match"]: e for e in entries}, problems, [e["match"] for e in entries]

    def test_the_planned_layout_gives_the_entries_used_today(self):
        self.make("StarWars", 'match = "star wars"\ntitles = "Andor, Rogue One"\n'
                  'series_card = true\ntransition = "scroll"\nsplash_seconds = 5\nname_color = "#ffd60a"\n',
                  "franchise", "logo")
        self.make("StarWars/Ahsoka", 'match = "ahsoka"', "splash", "logo")
        self.make("BladeRunner", 'match = "blade runner"\ntransition = "rain"',
                  "franchise", "splash", "logo")
        self.make("BladeRunner/2049", 'match = "blade runner 2049"', "splash", "logo")
        got, problems, order = self.load()
        self.assertEqual(problems, [])
        self.assertEqual(order, ["blade runner 2049", "ahsoka", "blade runner", "star wars"])
        same = {"name_edge": "", "studios": "", "panel_width": 53, "shout": ""}
        self.assertEqual(got["star wars"], {
            **same, "match": "star wars", "titles": "Andor, Rogue One", "intro": "",
            "series_card": True, "transition": "scroll", "splash_seconds": 5, "name_color": "#ffd60a",
            "splash": self.path("StarWars/franchise.png"), "logo": self.path("StarWars/logo.png")})
        self.assertEqual(got["ahsoka"], {
            **same, "match": "ahsoka", "titles": "", "series_card": False,
            "transition": "scroll", "splash_seconds": 5, "name_color": "#ffd60a",
            "intro": self.path("StarWars/franchise.png"),
            "splash": self.path("StarWars/Ahsoka/splash.png"),
            "logo": self.path("StarWars/Ahsoka/logo.png")})
        for match, folder in (("blade runner", "BladeRunner"),
                              ("blade runner 2049", "BladeRunner/2049")):
            self.assertEqual(got[match], {
                **same, "match": match, "titles": "", "series_card": False,
                "transition": "rain", "splash_seconds": 6.0, "name_color": "",
                "intro": self.path("BladeRunner/franchise.png"),
                "splash": self.path(folder + "/splash.png"),
                "logo": self.path(folder + "/logo.png")})

    def test_shout(self):
        self.make("A", 'match = "a"\nshout = " Get  over here! "', "franchise", "splash")
        self.make("A/B", 'match = "b"', "splash")
        self.make("A/C", 'match = "c"\nshout = "' + "x" * 25 + '"', "splash")
        got, problems, _ = self.load()
        self.assertEqual({got[m]["shout"] for m in "abc"}, {"Get over here!"})
        self.assertEqual(len(problems), 1)
        self.assertIn("shout", problems[0])

    def test_a_show_without_pictures_gets_its_name_lettered(self):
        self.make("StarWars", 'match = "star wars"', "franchise")
        self.make("StarWars/Andor", 'match = "Andor"')
        entries, problems = modules.load([self.root])
        self.assertEqual(problems, [])
        c = config.load("/none")[0]
        c["nowplaying"]["eggs"] = entries
        state = {"player": "v", "status": "Playing", "title": "Andor S01E01", "file": "",
                 "position": 1.0, "length": 9.0}
        media = mock.Mock(error=None)
        media.get.side_effect = lambda now: (state, now)
        s = SCREENS["nowplaying"](c, (160, 43), mock.Mock(media=media))
        s.render(0)
        self.assertEqual(len(s._cards), 2)
        self.assertEqual(s._egg["pattern"].sub("", "Andor S01E01"), " S01E01")

    def test_your_own_module_replaces_a_built_in_one(self):
        with tempfile.TemporaryDirectory() as mine:
            self.make("StarWars", 'match = "built in"')
            self.make("Other", 'match = "other"')
            self.make("starwars", 'match = "mine"', root=mine)
            self.assertEqual(sorted(self.load(mine, self.root)[2]), ["mine", "other"])

    def test_bad_modules_are_reported_and_leave_the_rest_alone(self):
        self.make("Good", 'match = "good"', "splash")
        self.make("NoFile", None)
        self.make("BadToml", "match = ")
        self.make("BadToml/Child", 'match = "child"')
        self.make("NoMatch", 'match = " -- "')
        self.make("Binary", None)
        with open(self.path("Binary/module.toml"), "wb") as f:
            f.write(b"\xff\xfe\x00")
        self.make("Huge", "#" * 70000)
        self.make(".git", None)
        got, problems, order = self.load()
        self.assertEqual(order, ["good"])
        self.assertEqual(sorted(p.split(":")[0] for p in problems),
                         ["BadToml", "Binary", "Huge", "NoFile", "NoMatch"])

    def test_bad_settings_and_pictures_fall_back(self):
        self.make("A", 'match = "a"\nsplash_seconds = nan\ntransition = "explode"\n'
                  'command = "rm"\nname_color = "red;x:y"\npanel_width = "wide"\nintro = "/etc/passwd"\n'
                  f'titles = "ok, {"x" * 50}"\n', "splash")
        with open(self.path("A/franchise.png"), "wb") as f:
            f.write(b"not a picture")
        Image.new("1", (5000, 5000)).save(self.path("A/logo.png"))
        got, problems, _ = self.load()
        self.assertEqual(len(problems), 9, problems)
        self.assertEqual(got["a"], {**config.EGG_DEFAULTS, "match": "a", "titles": "ok",
                                    "splash": self.path("A/splash.png"),
                                    "logo": self.path("A/splash.png")})

    def test_the_users_own_wins_over_what_comes_with_super13(self):
        with tempfile.TemporaryDirectory() as built_in:
            self.make("Director", 'match = "a long director name"\ntitles = "Big Film, Other Film"', "splash", root=built_in)
            self.make("Director/Deep", 'match = "big film two"', "splash", root=built_in)
            self.make("Mine", 'match = "big film"', "splash")

            def used(title):
                found, problems = modules.scan([self.root, built_in])
                self.assertEqual(problems, [])
                eggs = [{**openings.prepare(f.entry), "label": f.label} for f in found]
                egg, _ = openings.find(eggs, {"title": title, "file": ""})
                return egg and egg["label"]
            self.assertEqual(used("Big Film"), "Mine")          # with another name, and a shorter match
            self.assertEqual(used("Big Film Two"), "Mine")      # and less deep
            self.assertEqual(used("Other Film"), "Director")
            self.make("director", 'match = "other"', "splash")  # the same name replaces all of it
            self.assertEqual(used("Other Film"), "director")
            self.assertIsNone(used("A Long Director Name"))

    def test_name_edge(self):
        self.make("A", 'match = "a"\nseries_card = true\nname_edge = "#e0202a"', "franchise")
        self.make("A/B", 'match = "b"')
        self.make("C", 'match = "c"\nname_edge = "red"', "splash")
        entries, problems, _ = self.load()
        self.assertEqual([entries[m]["name_edge"] for m in "abc"], ["#e0202a", "#e0202a", ""])
        self.assertEqual(len(problems), 1)
        self.assertIn("name_edge should be like", problems[0])

    def test_decoy(self):
        self.make("Joker", 'match = "joker"\ndecoy = true', "franchise", "splash")
        self.make("Joker/Two", 'match = "two"')
        self.make("A", 'match = "a film"', "franchise")
        self.make("A/Inside", 'match = "inside"', "splash")
        self.make("B", 'match = "b film"', "franchise", "splash")
        self.make("Plain", 'match = "plain"')
        self.make("Off", 'match = "off"', "splash")
        found, problems = modules.scan([self.root], {"Off": {**config.MODULE_DEFAULTS, "enabled": False}})
        self.assertEqual(problems, [])
        entries = {f.entry["match"]: f.entry for f in found}
        others = [self.path("A/franchise.png"), self.path("B/franchise.png")]
        self.assertEqual(sorted(entries["joker"]["decoys"]), others)
        self.assertEqual([m for m in entries if "decoys" in entries[m]], ["joker"])     # not inherited
        prepared = [{**f.entry, **openings.prepare(f.entry)} for f in found]
        state = {"title": "Joker", "file": ""}
        shown = {openings.find(prepared, {**state, "pick": i})[0]["intro"] for i in range(4)}
        self.assertEqual(sorted(shown), others)

        found, problems = modules.scan_one(self.path("Joker"))      # on its own, it has its own picture
        entry, _ = openings.find([f.entry | openings.prepare(f.entry) for f in found], state)
        self.assertEqual((entry["intro"], problems), (self.path("Joker/franchise.png"), []))

        self.make("Bare", 'match = "bare"\ndecoy = true', "franchise")
        entries, problems, _ = self.load()
        self.assertNotIn("decoys", entries["bare"])
        self.assertIn("decoy needs a splash", problems[0])

    def test_endless_folders(self):
        self.make("A", 'match = "a"')
        os.symlink(self.path("A"), self.path("A/again"))
        got, problems, order = self.load()
        self.assertEqual(len(order), modules.MAX_DEPTH)
        self.assertEqual(len(problems), 1)
        modules.stamp([self.root])

    def test_stamp_notices_changes(self):
        self.make("A", 'match = "a"')
        before = modules.stamp([self.root])
        self.assertEqual(before, modules.stamp([self.root]))
        self.make("A", None, "splash")
        self.assertNotEqual(before, modules.stamp([self.root]))
        self.assertEqual(modules.stamp(["/none"]), [])

    def test_choices_in_the_config(self):
        self.make("StarWars", 'match = "star wars"')
        self.make("StarWars/Ahsoka", 'match = "ahsoka"')
        self.make("StarWars/Andor", 'match = "andor"\nsplash_seconds = 2')
        self.make("BladeRunner", 'match = "blade runner"')

        def load(text):
            path = self.path("config.toml")
            with open(path, "w") as f:
                f.write(text)
            c, problems = config.load(path)
            self.assertEqual(problems, [])
            config.save(c, path)        # survives being written back out
            self.assertEqual(config.load(path), (c, []))
            entries, problems = modules.load([self.root], c["modules"])
            return {e["match"]: e["splash_seconds"] for e in entries}, problems

        self.assertEqual(load('[modules."starwars/ahsoka"]\nenabled = false\n'
                              '[modules.StarWars]\nsplash_seconds = 4\n'),
                         ({"star wars": 4, "andor": 2, "blade runner": 6}, []))
        self.assertEqual(load('[modules.StarWars]\nenabled = false\n'
                              '[modules."StarWars/Andor"]\nsplash_seconds = 1\n'),
                         ({"blade runner": 6}, []))
        got, problems = load('[modules.Nope]\nenabled = false\n'
                             '[modules.BladeRunner]\nsplash_seconds = -1\n')
        self.assertEqual(got["blade runner"], 6)
        self.assertEqual(len(problems), 2)


REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class GuideTest(unittest.TestCase):
    def test_the_example_works(self):
        found, problems = modules.scan_one(os.path.join(REPO, "examples", "MoonSnails"))
        self.assertEqual(problems, [])
        self.assertEqual(len(found), 3)

    def test_the_module_that_comes_with_super13_works(self):
        self.assertEqual(modules.folders()[1], os.path.join(REPO, "modules"))
        found, problems = modules.scan([os.path.join(REPO, "modules")])
        self.assertEqual(problems, [])
        self.assertEqual(len(found), 1)
        for file in ("franchise.svg", "franchise.160x43.png"):
            self.assertTrue(os.path.isfile(os.path.join(REPO, "modules", "Tarantino", file)))

    def test_the_guide_covers_every_setting_and_transition(self):
        with open(os.path.join(REPO, "MODULES.md")) as f:
            guide = f.read()
        for name in modules.OWN + modules.INHERITED:
            self.assertIn(f"| `{name}` |", guide)
        for name in modules.TRANSITIONS:
            self.assertIn(f'`"{name}"`', guide)
        for name in modules.PICTURES:
            self.assertIn(f"| `{name}` |", guide)
