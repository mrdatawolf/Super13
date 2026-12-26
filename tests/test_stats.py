import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from super13 import config
from super13.screens.stats import StatsScreen, rate
from super13.sources import stats
from tests.test_service import STATS


class StatsTest(unittest.TestCase):
    def tree(self, files):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for path, text in files.items():
            path = os.path.join(d.name, path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(str(text) + "\n")
        return d.name

    def test_cpu_sensor(self):
        root = self.tree({"hwmon0/name": "nvme", "hwmon0/temp1_input": 1,
                          "hwmon1/name": "k10temp", "hwmon1/temp1_input": 2,
                          "hwmon1/temp1_label": "Tccd1", "hwmon1/temp2_input": 3,
                          "hwmon1/temp2_label": "Tctl"})
        self.assertTrue(stats.cpu_sensor(root).endswith("hwmon1/temp2_input"))
        self.assertIsNone(stats.cpu_sensor(self.tree({"hwmon0/name": "nvme"})))

    def test_amd_graphics(self):
        card = {"vendor": "0x1002", "gpu_busy_percent": 37, "mem_info_vram_used": 5,
                "mem_info_vram_total": 10, "hwmon/hwmon3/temp1_input": 55000}
        small = {**card, "mem_info_vram_total": 2, "gpu_busy_percent": 1}
        root = self.tree({**{f"card0/device/{k}": v for k, v in small.items()},
                          **{f"card1/device/{k}": v for k, v in card.items()},
                          "card2/device/vendor": "0x8086"})
        gpu, path = stats.find_gpu(root)
        self.assertEqual(gpu.read(), {"percent": 37, "temp": 55.0, "used": 5, "total": 10})
        self.assertEqual(stats.find_gpu(self.tree({"card0/device/vendor": "0x8086"})), (None, None))
        s = stats.StatsSource()
        s._gpu, s._gpu_path = mock.Mock(), self.tree({"power/runtime_status": "suspended"})
        self.assertEqual(s._read_gpu()["percent"], 0)
        s._gpu.read.assert_not_called()     # it's left asleep

    def test_figures_are_since_the_last_reading(self):
        s = stats.StatsSource()
        with mock.patch.object(stats, "cpu_times", side_effect=[(10, 100), (35, 200), (0, 0), (0, 0)]) as times, \
                mock.patch.object(stats, "network_bytes", side_effect=[(0, 0), (4000, 200), (0, 0), (0, 0)]), \
                mock.patch.object(stats, "find_gpu", return_value=(None, None)):
            first = s.get(100.0)
            self.assertEqual((first["cpu"]["percent"], first["network"], first["gpu"]), (None,) * 3)
            self.assertIs(s.get(100.2), first)
            now = s.get(102.0)
            self.assertEqual(now["cpu"]["percent"], 25)
            self.assertEqual(now["network"], {"down": 2000, "up": 100})
            s.get(103.0)
            self.assertEqual(times.call_count, 2)
            self.assertIsNone(s.get(500.0)["cpu"]["percent"])   # not the average since then

    def test_this_pc(self):
        s = stats.StatsSource()
        s.get(0.0)
        with mock.patch.object(stats, "cpu_times", return_value=(10 ** 12, 2 * 10 ** 12)):
            now = s.get(1.0)
        self.assertTrue(0 <= now["cpu"]["percent"] <= 100)
        self.assertTrue(0 < now["memory"]["used"] < now["memory"]["total"])

    def test_screen(self):
        self.assertEqual([rate(n) for n in (0, 850e3, 1.24e6, 45e6, 2.5e9)],
                         ["0K", "850K", "1.2M", "45M", "2.5G"])
        self.assertEqual(stats.degrees(100, True), 212)
        c = config.load("/none")[0]
        nothing = {"cpu": {"percent": None, "temp": None}, "gpu": None, "memory": None,
                   "network": None}
        images = []
        for reading in (STATS, {**STATS, "gpu": None}, nothing):
            source = SimpleNamespace(stats=SimpleNamespace(get=lambda now, r=reading: r))
            images.append(StatsScreen(c, (160, 43), source).render(0).tobytes())
        self.assertEqual(len(set(images)), 3)
