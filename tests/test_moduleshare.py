import io
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest import mock

from super13 import cli, config, modules, moduleshare

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4"><path d="M0 0h4v4z"/></svg>'


def zipped(files, **more):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", **more) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


class ShareTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.computer("one")
        p = mock.patch.dict(os.environ, XDG_STATE_HOME=os.path.join(d.name, "state"))
        p.start()
        self.addCleanup(p.stop)

    def computer(self, name):
        """Use another config folder from here on."""
        folder = os.path.join(self.dir, name)
        self.root = os.path.join(folder, "modules")
        for p in (mock.patch.object(config, "CONFIG_DIR", folder),
                  mock.patch.object(config, "CONFIG_PATH", os.path.join(folder, "config.toml"))):
            p.start()
            self.addCleanup(p.stop)

    def make(self, files):
        for name, data in files.items():
            path = os.path.join(self.root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)

    def files(self):
        return {os.path.relpath(os.path.join(w, n), self.root): open(os.path.join(w, n), "rb").read()
                for w, _, names in os.walk(self.root) for n in names}

    MINE = {"Films/module.toml": b'match = "films"', "Films/franchise.svg": SVG,
            "Films/One/module.toml": b'match = "one"', "Films/One/splash.svg": SVG,
            "Films/LICENSE.txt": b"free", "Other/module.toml": b'match = "other"'}

    def test_there_and_back(self):
        self.make({**self.MINE, "Films/drawing.xcf": b"x", "Notes/notes.txt": b"x"})
        choices = {"films/One": {"enabled": False, "splash_seconds": 0.0},
                   "Gone": {"enabled": False, "splash_seconds": 0.0}}
        data, names, others = moduleshare.pack(choices=choices)
        self.assertEqual((names, others), (["Films", "Other"], 1))
        self.computer("two")
        told = moduleshare.unpack(data)
        self.assertEqual((told["added"], told["problems"]), (["Films", "Other"], []))
        self.assertEqual(self.files(), self.MINE)
        self.assertEqual(config.load()[0]["modules"], {"films/One": choices["films/One"]})
        self.assertEqual(moduleshare.unpack(data)["same"], ["Films", "Other"])
        self.assertEqual(os.listdir(os.path.dirname(self.root)).count("modules"), 1)
        self.assertFalse([n for n in os.listdir(os.path.dirname(self.root)) if n.startswith(".")])

    def test_only_those_named(self):
        self.make(self.MINE)
        self.assertEqual(moduleshare.pack(["other"])[1], ["Other"])
        with self.assertRaises(moduleshare.ShareError):
            moduleshare.pack(["Nope"])
        self.computer("empty")
        with self.assertRaises(moduleshare.ShareError):
            moduleshare.pack()

    def test_replaces_only_when_asked_and_keeps_the_old_one(self):
        self.make(self.MINE)
        config.update(lambda c: c["modules"].update(Other={"enabled": False, "splash_seconds": 3.0}))
        data = zipped({"other/module.toml": b'match = "else"', "New/module.toml": b'match = "new"',
                       moduleshare.CHOICES: json.dumps({"choices": {"other": {"enabled": True}}})})
        told = moduleshare.unpack(data)
        self.assertEqual((told["added"], told["kept"], told["old"]), (["New"], ["other"], ""))
        self.assertEqual(self.files()["Other/module.toml"], b'match = "other"')
        told = moduleshare.unpack(data, replace=True)
        self.assertEqual((told["replaced"], told["same"]), (["other"], ["New"]))
        self.assertEqual(self.files()["other/module.toml"], b'match = "else"')
        self.assertNotIn("Other/module.toml", self.files())
        with open(os.path.join(told["old"], "Other", "module.toml"), "rb") as f:
            self.assertEqual(f.read(), b'match = "other"')
        self.assertEqual(config.load()[0]["modules"]["Other"]["splash_seconds"], 3.0)

    def test_zips_made_by_hand(self):
        told = moduleshare.unpack(zipped({
            "modules/A/module.toml": b'match = "a"', "modules/A/run.sh": b"rm", "modules/A/.DS_Store": b"x",
            "__MACOSX/modules/A/._module.toml": b"x"}))
        self.assertEqual((told["added"], list(self.files())), (["A"], ["A/module.toml"]))

    def test_broken_modules_are_not_added(self):
        told = moduleshare.unpack(zipped({
            "Bad/module.toml": b"match = ", "Good/module.toml": b'match = "g"',
            "Good/splash.svg": b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>'}))
        self.assertEqual((told["added"], len(told["problems"])), (["Good"], 2))
        self.assertEqual([f.entry["splash"] for f in modules.scan([self.root])[0]], [""])     # not used

    def test_harmful_files_change_nothing(self):
        toml = b'match = "a"'
        big = zipped({"A/module.toml": toml, "A/splash.svg": b" " * (moduleshare.MAX_FILE + 1)},
                     compression=zipfile.ZIP_DEFLATED)
        good = zipped({"A/module.toml": toml})
        for bad in (b"", b"hello", good[:-30], good.replace(toml, b'match = "b"'), big,
                    zipped({"../A/module.toml": toml}), zipped({"/A/module.toml": toml}),
                    zipped({"A/../../module.toml": toml}), zipped({"A\\B/module.toml": toml}),
                    zipped({"A/module.toml": toml, "a/module.toml": toml}), zipped({"x.txt": b"x"}),
                    zipped({"module.toml": toml}), zipped({".A/module.toml": toml}),
                    zipped({"A/module.toml": toml}, compression=zipfile.ZIP_BZIP2)):
            with self.subTest(bad[:60]), self.assertRaises(moduleshare.ShareError):
                moduleshare.unpack(bad)
        for odd in (b"[]", b"{", b'{"choices": {"A": {"x": 1}}}', b'{"choices": {"A": 1}}'):
            told = moduleshare.unpack(zipped({"A/module.toml": toml, moduleshare.CHOICES: odd}))
            self.assertEqual(told["problems"], [])
        self.assertEqual(list(self.files()), ["A/module.toml"])
        self.assertEqual(os.listdir(self.dir), ["one"])
        self.assertEqual(os.listdir(os.path.dirname(self.root)), ["modules"])

    def test_commands(self):
        self.make(self.MINE)
        path = os.path.join(self.dir, "m.zip")
        with redirect_stdout(io.StringIO()) as said:
            self.assertEqual(cli.main(["module", "export", "films", "-o", path]), 0)
            self.computer("two")
            self.assertEqual(cli.main(["module", "import", path]), 0)
        self.assertIn("Added: Films", said.getvalue())
        with self.assertRaises(SystemExit):
            cli.main(["module", "import", path + "x"])


if __name__ == "__main__":
    unittest.main()
