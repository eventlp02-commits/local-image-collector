from __future__ import annotations

import os
import shutil
import threading
import time
import resource
import re
import subprocess
from pathlib import Path


class ResourceScheduler:
    """Keeps a background job from monopolizing the local machine."""

    def __init__(self, max_workers: int = 4, load_threshold: float = 0.85, min_workers: int = 1, memory_threshold: float = 0.85, network_threshold_bps: int = 0):
        self.max_workers = max(1, max_workers)
        self.min_workers = max(1, min(min_workers, self.max_workers))
        self.load_threshold = load_threshold
        self.memory_threshold = memory_threshold
        self.network_threshold_bps = max(0, network_threshold_bps)
        self._active_workers = self.max_workers
        self._lock = threading.Lock()

    @property
    def active_workers(self) -> int:
        with self._lock:
            return self._active_workers

    def refresh(self) -> int:
        load = self._system_load()
        with self._lock:
            if load >= self.load_threshold or self._memory_fraction() >= self.memory_threshold or (self.network_threshold_bps and self._network_rate() >= self.network_threshold_bps):
                self._active_workers = max(self.min_workers, self._active_workers - 1)
            elif load < self.load_threshold * 0.65:
                self._active_workers = min(self.max_workers, self._active_workers + 1)
            return self._active_workers

    def _memory_fraction(self) -> float:
        if os.name == "posix" and os.uname().sysname == "Darwin":
            try:
                stats = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=2, check=True).stdout
                page_size = int(re.search(r"page size of (\d+) bytes", stats).group(1))
                values = {key: int(value.replace(".", "")) for key, value in re.findall(r"^(Pages \w+):\s+(\d+)", stats, re.M)}
                available = sum(values.get(key, 0) for key in ("Pages free", "Pages inactive", "Pages speculative")) * page_size
                total = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
                return max(0.0, min(1.0, 1 - available / total))
            except (AttributeError, IndexError, OSError, ValueError, subprocess.SubprocessError):
                return 0.0
        try:
            meminfo = Path("/proc/meminfo").read_text()
            values = {key: int(value) for key, value in re.findall(r"^(Mem\w+):\s+(\d+)", meminfo, re.M)}
            total = values.get("MemTotal", 0)
            available = values.get("MemAvailable", values.get("MemFree", 0))
            return max(0.0, min(1.0, 1 - available / total)) if total else 0.0
        except (AttributeError, OSError):
            return 0.0

    def _network_rate(self) -> float:
        return 0.0

    def _system_load(self) -> float:
        try:
            load_1m = os.getloadavg()[0]
            cpu_count = os.cpu_count() or 1
            return load_1m / cpu_count
        except (AttributeError, OSError):
            return 0.0

    def disk_has_space(self, path: str, minimum_bytes: int = 1024 * 1024 * 512) -> bool:
        try:
            return shutil.disk_usage(path).free >= minimum_bytes
        except OSError:
            return True

    def wait_for_capacity(self, path: str = ".") -> None:
        while not self.disk_has_space(path):
            time.sleep(5)
