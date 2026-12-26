# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""How busy and warm the PC is, read from the kernel and the graphics driver.

Nothing is read unless a display is showing it. Anything this PC doesn't
report is None.
"""
import ctypes
import glob
import os
import threading

POLL_TIME = 2.0         # seconds between readings
FIRST_WAIT = 0.5        # the first ones need two readings to compare

# hwmon drivers for the processor's own sensor, and the reading to prefer.
CPU_SENSORS = {"k10temp": ("Tdie", "Tctl"), "zenpower": ("Tdie", "Tctl"),
               "coretemp": ("Package id 0",), "cpu_thermal": ()}


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _number(path):
    text = _read(path)
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def cpu_times():
    """(busy, total) since the PC started, in ticks."""
    # user nice system idle iowait irq softirq steal
    ticks = [int(n) for n in (_read("/proc/stat") or "cpu 0").splitlines()[0].split()[1:9]]
    return sum(ticks) - sum(ticks[3:5]), sum(ticks)


def cpu_sensor(root="/sys/class/hwmon"):
    """The file with the processor's temperature, or None."""
    for folder in sorted(glob.glob(os.path.join(glob.escape(root), "hwmon*"))):
        labels = CPU_SENSORS.get(_read(os.path.join(folder, "name")))
        if labels is None:
            continue
        inputs = sorted(glob.glob(os.path.join(glob.escape(folder), "temp*_input")))
        named = {_read(p.replace("_input", "_label")): p for p in inputs}
        found = next((named[n] for n in labels if n in named), inputs[0] if inputs else None)
        if found:
            return found
    return None


def memory():
    """{"used", "total"} in bytes, or None."""
    lines = dict(line.split(":", 1) for line in (_read("/proc/meminfo") or "").splitlines()
                 if ":" in line)
    try:
        total, free = (int(lines[k].split()[0]) * 1024 for k in ("MemTotal", "MemAvailable"))
    except (KeyError, ValueError, IndexError):
        return None
    return {"used": total - free, "total": total}


def network_bytes():
    """(received, sent) by the real network adapters, not VPNs or containers."""
    down = up = 0
    for line in (_read("/proc/net/dev") or "").splitlines()[2:]:
        name, _, rest = line.partition(":")
        fields = rest.split()
        if len(fields) > 8 and os.path.exists(f"/sys/class/net/{name.strip()}/device"):
            down, up = down + int(fields[0]), up + int(fields[8])
    return down, up


class AmdGpu:
    """Graphics whose driver reports in /sys: AMD's."""

    def __init__(self, path):
        self.path = path
        found = glob.glob(os.path.join(path, "hwmon/hwmon*/temp1_input"))
        self.sensor = found[0] if found else None

    def read(self):
        temp = _number(self.sensor) if self.sensor else None
        used, total = (_number(os.path.join(self.path, f"mem_info_vram_{n}"))
                       for n in ("used", "total"))
        return {"percent": _number(os.path.join(self.path, "gpu_busy_percent")),
                "temp": None if temp is None else temp / 1000,
                "used": used, "total": total}


class NvidiaGpu:
    """NVIDIA's, through the library that nvidia-smi uses."""

    class _Use(ctypes.Structure):
        _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

    class _Memory(ctypes.Structure):    # nvmlMemory_v2_t
        _fields_ = [("version", ctypes.c_uint), ("total", ctypes.c_ulonglong),
                    ("reserved", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong),
                    ("used", ctypes.c_ulonglong)]

    def __init__(self, address):
        """address: the card's PCI address. Raises OSError if it can't be read."""
        self.lib = ctypes.CDLL("libnvidia-ml.so.1")
        self.card = ctypes.c_void_p()
        if self.lib.nvmlInit_v2() or self.lib.nvmlDeviceGetHandleByPciBusId_v2(
                address.encode(), ctypes.byref(self.card)):
            raise OSError("the NVIDIA driver didn't answer")

    def read(self):
        use, temp = self._Use(), ctypes.c_uint()
        mem = self._Memory(version=ctypes.sizeof(self._Memory) | 2 << 24)
        ok = [not call for call in (
            self.lib.nvmlDeviceGetUtilizationRates(self.card, ctypes.byref(use)),
            self.lib.nvmlDeviceGetTemperature(self.card, 0, ctypes.byref(temp)),
            self.lib.nvmlDeviceGetMemoryInfo_v2(self.card, ctypes.byref(mem)))]
        return {"percent": use.gpu if ok[0] else None, "temp": temp.value if ok[1] else None,
                "used": mem.used if ok[2] else None, "total": mem.total if ok[2] else None}


def find_gpu(root="/sys/class/drm"):
    """(reader, folder) for the graphics card with the most memory of its own,
    or (None, None)."""
    cards = []
    for path in sorted(glob.glob(os.path.join(glob.escape(root), "card[0-9]*", "device"))):
        if not os.path.isfile(os.path.join(path, "vendor")):
            continue    # an output, such as card1-DP-1
        try:
            if _read(os.path.join(path, "vendor")) == "0x10de":
                cards.append((float("inf"), NvidiaGpu(os.path.basename(os.path.realpath(path))), path))
            elif os.path.exists(os.path.join(path, "gpu_busy_percent")):
                size = _number(os.path.join(path, "mem_info_vram_total")) or 0
                cards.append((size, AmdGpu(path), path))
        except (OSError, AttributeError):   # no library, or one too old
            pass
    return max(cards, key=lambda c: c[0])[1:] if cards else (None, None)


class StatsSource:
    def __init__(self):
        self._lock = threading.Lock()
        self._state = None
        self._due = 0.0
        self._last = None           # (when, cpu_times, network_bytes)
        self._ready = False

    def get(self, now):
        """The latest reading. now is time.monotonic()."""
        with self._lock:
            if self._state is None or now >= self._due:
                self._state = self._poll(now)
            return self._state

    def _poll(self, now):
        if not self._ready:
            self._sensor, (self._gpu, self._gpu_path) = cpu_sensor(), find_gpu()
            self._ready = True
        last, self._last = self._last, (now, cpu_times(), network_bytes())
        # After a pause, the old reading would give the average since then.
        if last and now - last[0] > 3 * POLL_TIME:
            last = None
        self._due = now + (POLL_TIME if last else FIRST_WAIT)
        percent = network = None
        if last and now > last[0]:
            (busy, total), (down, up) = ([b - a for a, b in zip(last[i], self._last[i])]
                                         for i in (1, 2))
            percent = round(100 * busy / total) if total > 0 else None
            network = {"down": max(0, down) / (now - last[0]), "up": max(0, up) / (now - last[0])}
        temp = _number(self._sensor) if self._sensor else None
        return {"cpu": {"percent": percent, "temp": None if temp is None else temp / 1000},
                "gpu": self._read_gpu(), "memory": memory(), "network": network}

    def _read_gpu(self):
        if not self._gpu:
            return None
        # Asking would wake a laptop's second graphics card.
        if _read(os.path.join(self._gpu_path, "power/runtime_status")) == "suspended":
            return {"percent": 0, "temp": None, "used": None, "total": None}
        return self._gpu.read()


def degrees(temp, fahrenheit):
    """A temperature in Celsius as a whole number in the chosen unit, or None."""
    if temp is None:
        return None
    return round(temp * 9 / 5 + 32 if fahrenheit else temp)
