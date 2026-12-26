import ast
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from super13 import checks

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# Load what they import now: without() forgets anything first loaded inside it,
# and gi can't be loaded twice.
checks.now_playing(), checks.svg_artwork()


def without(*names):
    """Make importing these fail."""
    return mock.patch.dict(sys.modules, dict.fromkeys(names))


class ChecksTest(unittest.TestCase):
    def run_all(self):
        with redirect_stdout(io.StringIO()) as said:
            code = checks.run()
        return code, said.getvalue()

    def test_missing_required(self):
        with without("PIL"), mock.patch.object(checks, "distro", lambda: "debian"):
            code, said = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("MISSING Pillow", said)
        self.assertIn("sudo apt install python3-pil", said)
        with mock.patch.object(sys, "version_info", (3, 9, 1)):
            code, said = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("3.9", said)

    def test_missing_optional_still_runs(self):
        fine = lambda: (True, "", [])
        with without("gi", "gi.repository", "cairo"), mock.patch.object(checks, "REQUIRED", (fine,)):
            code, said = self.run_all()
        self.assertEqual(code, 0)
        self.assertIn("Now playing and easter eggs won't work", said)
        self.assertIn("runs without these", said)

    def test_old_versions(self):
        for text, want in (("6.19.3-200.fc44.x86_64", (6, 19)), ("7.0-rc1", (7, 0)), ("10.1.0", (10, 1)), ("x", (0,))):
            self.assertEqual(checks._numbers(text), want)
        with mock.patch.object(checks.platform, "release", lambda: "6.8.0-45-generic"):
            self.assertIn("6.19", checks.g13()[1])
        import PIL
        with mock.patch.object(PIL, "__version__", "9.4.0"):
            self.assertFalse(checks.pillow()[0])

    def test_advice_for_each_system(self):
        for text, want in (('ID=bazzite\nID_LIKE="fedora"\n', "fedora"), ("ID=ubuntu\nID_LIKE=debian\n", "debian"),
                           ("ID=linuxmint\nID_LIKE='ubuntu debian'\n", "debian"), ("ID=arch\n", "arch"),
                           ("ID=nixos\n", None), ("", None)):
            with tempfile.NamedTemporaryFile("w") as f:
                f.write(text)
                f.flush()
                self.assertEqual(checks.distro(f.name), want)
        self.assertEqual(checks.advice(["gi", "gi", "adb"], "fedora", False),
                         ["sudo dnf install python3-gobject android-tools"])
        both = checks.advice(["gi", "adb"], "fedora", True)
        self.assertEqual((len(both), both[0].split()[0], both[1].split()[0]), (2, "rpm-ostree", "brew"))
        self.assertEqual({len(p) for p in checks.PACKAGES.values()}, {7})

    def test_runs_on_an_old_python(self):
        for name in ("super13/checks.py", "super13/__init__.py", "bin/super13"):
            with open(os.path.join(REPO, name)) as f:
                ast.parse(f.read(), feature_version=(3, 6))

    def test_the_command_says_what_to_do(self):
        # A Python that has no Pillow.
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "PIL"))
            with open(os.path.join(d, "PIL", "__init__.py"), "w") as f:
                f.write("raise ImportError('no', name='PIL')")
            env = {**os.environ, "PYTHONPATH": d}
            for command, want in (("status", "run: super13 check"), ("check", "MISSING Pillow")):
                p = subprocess.run([sys.executable, "-B", os.path.join(REPO, "bin", "super13"), command],
                                   env=env, capture_output=True, text=True)
                self.assertEqual(p.returncode, 1)
                self.assertIn(want, p.stdout + p.stderr)
                self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
