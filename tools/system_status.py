"""Tool: system_status — CPU/RAM/disk/GPU/Python/OS summary."""
from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

from tools._base import (
    REPO_ROOT, now_iso, result_ok, result_warn, run_cmd, print_result
)


def get_os_info() -> dict:
    info = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "hostname": platform.node(),
    }
    if Path("/etc/os-release").exists():
        with open("/etc/os-release") as f:
            for line in f:
                line = line.strip()
                if line.startswith("PRETTY_NAME="):
                    info["distro"] = line.split("=", 1)[1].strip('"')
                    break
    return info


def get_cpu_info() -> dict:
    info: dict = {"available": HAS_PSUTIL}
    if not HAS_PSUTIL:
        return info
    info["count_logical"] = psutil.cpu_count(logical=True)
    info["count_physical"] = psutil.cpu_count(logical=False)
    info["percent"] = psutil.cpu_percent(interval=0.5)
    freq = psutil.cpu_freq()
    if freq:
        info["freq_mhz"] = round(freq.current, 1)
    return info


def get_ram_info() -> dict:
    info: dict = {"available": HAS_PSUTIL}
    if not HAS_PSUTIL:
        return info
    mem = psutil.virtual_memory()
    info["total_gb"] = round(mem.total / 1e9, 2)
    info["available_gb"] = round(mem.available / 1e9, 2)
    info["used_percent"] = mem.percent
    return info


def get_disk_info(path: str = str(REPO_ROOT)) -> dict:
    info: dict = {"path": path, "available": HAS_PSUTIL}
    if not HAS_PSUTIL:
        return info
    try:
        disk = psutil.disk_usage(path)
        info["total_gb"] = round(disk.total / 1e9, 2)
        info["used_gb"] = round(disk.used / 1e9, 2)
        info["free_gb"] = round(disk.free / 1e9, 2)
        info["used_percent"] = disk.percent
    except Exception as e:
        info["error"] = str(e)
    return info


def get_python_info() -> dict:
    return {
        "version": platform.python_version(),
        "executable": sys.executable,
        "in_venv": sys.prefix != sys.base_prefix,
        "venv_path": sys.prefix if sys.prefix != sys.base_prefix else None,
    }


def get_gpu_info() -> dict:
    info: dict = {"nvidia_present": False, "amd_present": False, "details": []}

    rc, out, err = run_cmd(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,utilization.gpu,driver_version",
         "--format=csv,noheader"],
        timeout=8,
    )
    if rc == 0 and out:
        info["nvidia_present"] = True
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 5:
                info["details"].append({
                    "vendor": "nvidia",
                    "name": parts[0],
                    "memory_total": parts[1],
                    "memory_free": parts[2],
                    "utilization": parts[3],
                    "driver": parts[4],
                })

    if Path("/dev/kfd").exists():
        info["amd_present"] = True
        rc2, out2, _ = run_cmd(["rocm-smi", "--showproductname"], timeout=8)
        if rc2 == 0:
            info["details"].append({"vendor": "amd", "raw": out2[:200]})

    if not info["nvidia_present"] and not info["amd_present"]:
        info["note"] = "No GPU detected (CPU-only mode)"

    return info


def run(path: str | None = None) -> dict:
    warnings = []

    ram = get_ram_info()
    disk = get_disk_info(path or str(REPO_ROOT))

    if HAS_PSUTIL:
        if ram.get("used_percent", 0) > 90:
            warnings.append(f"RAM usage high: {ram['used_percent']}%")
        if disk.get("used_percent", 0) > 85:
            warnings.append(f"Disk usage high: {disk['used_percent']}%")

    data = {
        "os": get_os_info(),
        "cpu": get_cpu_info(),
        "ram": ram,
        "disk": disk,
        "python": get_python_info(),
        "gpu": get_gpu_info(),
    }

    if warnings:
        return result_warn(data, "system_status", warnings)
    return result_ok(data, "system_status")


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
