"""Host system stats for the TV dashboard.

Reads /proc directly (the container shares the host kernel, so CPU / load /
memory / uptime reflect the whole box) plus disk usage from a bind-mounted
host path. A tiny background sampler keeps a rolling history so the frontend
can draw a CPU / memory trend without doing its own bookkeeping.
"""

from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path
import time
from collections import deque
from typing import Any

DISK_PATH = os.getenv("DISK_PATH", "/homework")
if not os.path.isdir(DISK_PATH):
    DISK_PATH = "/"

_HISTORY_MAX = 60  # ~4 min at 4s cadence
_SAMPLE_SECONDS = 4.0

_cpu_history: deque[float] = deque(maxlen=_HISTORY_MAX)
_mem_history: deque[float] = deque(maxlen=_HISTORY_MAX)
_prev_cpu: dict[str, int] = {"total": 0, "idle": 0}
_latest: dict[str, Any] = {}
_sampler_task: asyncio.Task | None = None


def _read_cpu_times() -> tuple[int, int]:
    """Return (total, idle) jiffies from /proc/stat's aggregate cpu line."""
    with open("/proc/stat", "r", encoding="utf-8") as fh:
        line = fh.readline()
    fields = [int(x) for x in line.split()[1:]]
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    return sum(fields), idle


def _cpu_percent() -> float:
    total, idle = _read_cpu_times()
    d_total = total - _prev_cpu["total"]
    d_idle = idle - _prev_cpu["idle"]
    _prev_cpu["total"], _prev_cpu["idle"] = total, idle
    if d_total <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (1.0 - d_idle / d_total) * 100.0)), 1)


def _mem() -> tuple[int, int, int, int]:
    info: dict[str, int] = {}
    with open("/proc/meminfo", "r", encoding="utf-8") as fh:
        for line in fh:
            key, _, rest = line.partition(":")
            info[key] = int(rest.strip().split()[0]) * 1024  # kB -> bytes
    total = info.get("MemTotal", 0)
    avail = info.get("MemAvailable", info.get("MemFree", 0))
    swap = info.get("SwapTotal", 0)
    return max(0, total - avail), total, swap - info.get("SwapFree", 0), swap


def _temperature():
    for zone in Path("/sys/class/thermal").glob("thermal_zone*"):
        try:
            if (zone / "type").read_text().strip() in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal"}:
                return int((zone / "temp").read_text()) / 1000
        except (OSError, ValueError):
            continue
    return None


def _network():
    try:
        rows = [line.split(":")[1].split() for line in Path("/proc/net/dev").read_text().splitlines()[2:]
                if line.split(":")[0].strip() != "lo"]
        return {"scope": "dashboard network namespace", "received_bytes": sum(int(r[0]) for r in rows),
                "sent_bytes": sum(int(r[8]) for r in rows)}
    except (OSError, ValueError, IndexError):
        return None


def _uptime_seconds() -> float:
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as fh:
            return float(fh.readline().split()[0])
    except Exception:
        return 0.0


def _snapshot(cpu_pct: float) -> dict[str, Any]:
    mem_used, mem_total, swap_used, swap_total = _mem()
    mem_pct = round(mem_used / mem_total * 100, 1) if mem_total else 0.0
    try:
        load1, load5, load15 = os.getloadavg()
    except (OSError, AttributeError):
        load1 = load5 = load15 = 0.0
    disk = shutil.disk_usage(DISK_PATH)
    volumes = {"System SSD": {"total": disk.total, "used": disk.used, "free": disk.free}}
    media_path = os.getenv("MEDIA_DISK_PATH")
    if media_path:
        try:
            media = shutil.disk_usage(media_path)
            volumes["Media hard drive"] = {"total": media.total, "used": media.used, "free": media.free}
        except OSError:
            volumes["Media hard drive"] = None
    return {
        "cpu_pct": cpu_pct,
        "cpu_temperature_c": _temperature(),
        "network": _network(),
        "disk_free": disk.free,
        "storage_volumes": volumes,
        "swap_used": swap_used,
        "swap_total": swap_total,
        "pressure": {"cpu": cpu_pct >= 90, "memory": mem_pct >= 90,
                     "storage": disk.free < disk.total * 0.1},
        "cpu_cores": os.cpu_count() or 1,
        "load": [round(load1, 2), round(load5, 2), round(load15, 2)],
        "mem_used": mem_used,
        "mem_total": mem_total,
        "mem_pct": mem_pct,
        "disk_used": disk.used,
        "disk_total": disk.total,
        "disk_pct": round(disk.used / disk.total * 100, 1) if disk.total else 0.0,
        "uptime_seconds": _uptime_seconds(),
        "cpu_history": list(_cpu_history),
        "mem_history": list(_mem_history),
        "updated_at": time.time(),
    }


async def _sample_loop() -> None:
    _prev_cpu["total"], _prev_cpu["idle"] = _read_cpu_times()
    await asyncio.sleep(1.0)
    while True:
        try:
            cpu_pct = _cpu_percent()
            _cpu_history.append(cpu_pct)
            mem_used, mem_total, swap_used, swap_total = _mem()
            _mem_history.append(
                round(mem_used / mem_total * 100, 1) if mem_total else 0.0
            )
            _latest.clear()
            _latest.update(_snapshot(cpu_pct))
        except Exception:
            pass
        await asyncio.sleep(_SAMPLE_SECONDS)


def start_sampler() -> None:
    global _sampler_task
    if _sampler_task is None or _sampler_task.done():
        _sampler_task = asyncio.ensure_future(_sample_loop())


def get_stats() -> dict[str, Any]:
    if _latest:
        return _latest
    try:
        _prev_cpu["total"], _prev_cpu["idle"] = _read_cpu_times()
    except Exception:
        pass
    return _snapshot(0.0)
