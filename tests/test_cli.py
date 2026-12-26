import os
import tempfile
import unittest
from unittest import mock

import super13
from super13 import cli, config, service


class FirstRunTest(unittest.TestCase):
    def test_first_run_copies_g13_display_settings(self):
        with tempfile.TemporaryDirectory() as d:
            old, new = os.path.join(d, "old.toml"), os.path.join(d, "new", "config.toml")
            with open(old, "w") as f:
                f.write('[[nowplaying.eggs]]\nmatch = "ahsoka"\n')
            with mock.patch.object(config, "CONFIG_PATH", new), \
                    mock.patch.object(config, "G13_CONFIG_PATH", old), \
                    mock.patch.object(service, "run") as run, \
                    mock.patch.object(cli.signal, "signal"), mock.patch("builtins.print"):
                cli.main(["run", "--no-socket"])
            run.assert_called_once()
            self.assertEqual(config.load(new)[0]["nowplaying"]["eggs"][0]["match"], "ahsoka")
            self.assertTrue(config.load(new)[0]["first_run"])

    def test_first_run_is_only_for_new_configs(self):
        with tempfile.TemporaryDirectory() as d:
            new = os.path.join(d, "config.toml")
            with mock.patch.object(config, "CONFIG_PATH", new), \
                    mock.patch.object(config, "G13_CONFIG_PATH", os.path.join(d, "none")), \
                    mock.patch("builtins.print"):
                cli.main(["migrate"])
                self.assertTrue(config.load()[0]["first_run"])
                with open(new, "w") as f:
                    f.write("clear_on_exit = true\n")
                cli.main(["migrate"])
                self.assertFalse(config.load()[0]["first_run"])


class VersionTest(unittest.TestCase):
    def test_version_comes_from_the_file(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "VERSION.txt")) as f:
            version = f.read().strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertEqual(super13.__version__, version)
        with mock.patch("sys.stdout") as out, self.assertRaises(SystemExit):
            cli.main(["--version"])
        self.assertIn(version, "".join(c.args[0] for c in out.write.call_args_list))
