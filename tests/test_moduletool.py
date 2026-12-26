import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from super13 import cli, config, modules


class ModuleToolTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        for p in (mock.patch.object(config, "CONFIG_PATH", self.path("config.toml")),
                  mock.patch.object(modules, "folders", lambda: [self.path("modules")])):
            p.start()
            self.addCleanup(p.stop)

    def path(self, *names):
        return os.path.join(self.dir, *names)

    def make(self, name, toml, *files):
        folder = self.path("modules", name)
        os.makedirs(folder)
        with open(os.path.join(folder, "module.toml"), "w") as f:
            f.write(toml)
        for i, name in enumerate(files):
            path = os.path.join(folder, name)
            if name.endswith(".svg"):
                with open(path, "w") as f:
                    f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 43">'
                            '<rect width="90" height="30" fill="#f00"/></svg>')
            else:
                img = Image.new("1", (160, 43))
                img.paste(1, (i * 9, 0, i * 9 + 30, 30))
                img.save(path)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(["module", *args])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def shows(self):
        self.make("Films", 'match = "films"\ntransition = "scroll"\nsplash_seconds = 3',
                  "franchise.png")
        self.make("Films/One", 'match = "one"', "splash.svg", "logo.png")

    def test_check(self):
        code, out, _ = self.run_cli("check")
        self.assertEqual(code, 0)
        self.assertIn("no modules found", out)
        self.shows()
        for args in ([], [self.path("modules", "Films")], [self.path("modules", "Films", "One")]):
            code, out, _ = self.run_cli("check", *args)
            self.assertEqual(code, 0, out)
            self.assertIn("Films/One: matches 'one'", out)
            self.assertIn("../franchise.png", out)
            self.assertIn("splash.svg has no splash.160x43.png", out)
            self.assertIn("2 found, no problems", out)
        self.make("Broken", 'match = "one"\nspeed = 9')
        code, out, _ = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("Broken: unknown setting 'speed' ignored", out)
        self.assertIn("'one' is also in", out)
        self.assertNotEqual(self.run_cli("check", "/none")[0], 0)

    def test_preview(self):
        self.shows()
        png, gif = self.path("x.png"), self.path("x.gif")
        code, out, err = self.run_cli("preview", "One S01E01", "-o", png)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("uses Films/One", out)
        with Image.open(png) as img:
            self.assertGreater(img.height, 500)
        code, _, _ = self.run_cli("preview", "One S01E01", "-o", gif,
                                  "--module", self.path("modules", "Films", "One"))
        self.assertEqual(code, 0)
        with Image.open(gif) as img:
            length = 0
            for i in range(img.n_frames):
                img.seek(i)
                length += img.info["duration"]
        # 1 still, 2 scrolling, 3 still, 1.6 sliding, 2 playing
        self.assertAlmostEqual(length / 1000, 9.6, delta=0.2)

    def test_preview_refuses(self):
        self.shows()
        code, _, _ = self.run_cli("preview", "Unknown", "-o", self.path("x.png"))
        self.assertIn("no module matches", code)
        self.assertIn(".png or .gif", self.run_cli("preview", "One", "-o", "x.txt")[0])
        self.assertFalse(os.path.exists(self.path("x.png")))
