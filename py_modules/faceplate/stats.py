"""System readings from /proc and /sys. Busy percentages are smoothed between samples."""

import glob
import os


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _hwmon(name):
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if _read(os.path.join(h, "name")) == name:
            return h
    return None


def _num(path, scale=1.0):
    v = _read(path) if path else None
    try:
        return float(v) / scale
    except (TypeError, ValueError):
        return None


class Stats:
    def __init__(self):
        self.cpu_mon = _hwmon("k10temp")
        self.gpu_mon = _hwmon("amdgpu")
        self.fan_mon = _hwmon("steamdeck_hwmon")
        busy = glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")
        self.gpu_busy = busy[0] if busy else None
        self.prev = None
        self.cpu = None
        self.gpu = None

    def _cpu_sample(self):
        line = _read("/proc/stat")
        if not line:
            return None
        f = [int(x) for x in line.splitlines()[0].split()[1:]]
        idle = f[3] + f[4]
        total = sum(f[:8])
        if self.prev is None:
            self.prev = (idle, total)
            return None
        di, dt = idle - self.prev[0], total - self.prev[1]
        self.prev = (idle, total)
        return 100.0 * (1 - di / dt) if dt > 0 else None

    @staticmethod
    def _ease(old, new, k=0.3):
        if new is None:
            return old
        return new if old is None else old + (new - old) * k

    def sample(self):
        """Call every few seconds so the busy figures are averages, not single spikes."""
        self.cpu = self._ease(self.cpu, self._cpu_sample())
        self.gpu = self._ease(self.gpu, _num(self.gpu_busy))

    def read(self):
        mem = {}
        for line in (_read("/proc/meminfo") or "").splitlines():
            k, _, v = line.partition(":")
            mem[k] = int(v.split()[0]) if v.split() else 0
        total, avail = mem.get("MemTotal"), mem.get("MemAvailable")
        ram = 100.0 * (total - avail) / total if total and avail is not None else None
        ram_gb = (total - avail) / 1048576 if total and avail is not None else None
        return {
            "cpu": self.cpu,
            "cpu_temp": _num(self.cpu_mon and os.path.join(self.cpu_mon, "temp1_input"), 1000),
            "gpu": self.gpu,
            "gpu_temp": _num(self.gpu_mon and os.path.join(self.gpu_mon, "temp1_input"), 1000),
            "gpu_watts": _num(self.gpu_mon and os.path.join(self.gpu_mon, "power1_average"), 1e6),
            "ram": ram,
            "ram_gb": ram_gb,
            "fan": _num(self.fan_mon and os.path.join(self.fan_mon, "fan1_input")),
        }
