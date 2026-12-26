import os
import tempfile
import unittest
from unittest import mock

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
