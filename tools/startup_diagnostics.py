"""Startup diagnostics — deterministic checks that run before the helper.

These do NOT depend on the local model. They run at bootstrap time and write
results to logs/diagnostics.log and update state/system_state.json.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add repo root to path so tools.* imports work
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools._base import run_cmd, load_state, save_state, now_iso


CHECK_PASS = "PASS"
CHECK_FAIL = "FAIL"
CHECK_WARN = "WARN"
CHECK_SKIP = "SKIP"


def check(name: str, passed: bool, detail: str = "", level_on_fail: str = CHECK_FAIL):
    status = CHECK_PASS if passed else level_on_fail
    icon = {"PASS": "✓", "FAIL": "✗", "WARN": "!", "SKIP": "-"}.get(status, "?")
    print(f"  [{icon}] {name:<40} {detail}")
    return {"check": name, "status": status, "detail": detail}


def _run_checks() -> list[dict]:
    results = []

    # OS
    system = platform.system()
    results.append(check("OS is Linux", system == "Linux", system))

    # Shell
    shell = os.environ.get("SHELL", "unknown")
    results.append(check("Shell detected", bool(shell), shell))

    # User
    user = os.environ.get("USER", os.environ.get("LOGNAME", "unknown"))
    results.append(check("User identity", bool(user), user))

    # Disk space
    try:
        disk = shutil.disk_usage(str(REPO_ROOT))
        free_gb = round(disk.free / 1e9, 1)
        ok = free_gb >= 5
        results.append(check("Disk space >= 5 GB free", ok, f"{free_gb} GB free", CHECK_WARN))
    except Exception as e:
        results.append(check("Disk space check", False, str(e), CHECK_WARN))

    # RAM
    ram_ok = False
    ram_detail = "unknown"
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    ram_mb = kb // 1024
                    ram_ok = ram_mb >= 512
                    ram_detail = f"{ram_mb} MB"
                    break
    except Exception:
        pass
    results.append(check("RAM >= 512 MB", ram_ok, ram_detail, CHECK_WARN))

    # Python version
    py_major = sys.version_info.major
    py_minor = sys.version_info.minor
    py_ok = py_major == 3 and py_minor >= 9
    results.append(check("Python >= 3.9", py_ok, f"{py_major}.{py_minor}"))

    # pip
    rc, out, _ = run_cmd([sys.executable, "-m", "pip", "--version"])
    results.append(check("pip available", rc == 0, out[:60] if rc == 0 else "not found"))

    # venv active
    in_venv = sys.prefix != sys.base_prefix
    results.append(check("Running in virtualenv", in_venv, sys.prefix if in_venv else "no venv active", CHECK_WARN))

    # required packages
    for pkg in ["psutil", "rich", "ollama"]:
        rc2, _, _ = run_cmd([sys.executable, "-c", f"import {pkg}"])
        results.append(check(f"Package: {pkg}", rc2 == 0, "installed" if rc2 == 0 else "MISSING"))

    # git
    rc, out, _ = run_cmd(["git", "--version"])
    results.append(check("git available", rc == 0, out[:40] if rc == 0 else "not found", CHECK_WARN))

    # repo directory
    results.append(check("Repo directory exists", REPO_ROOT.exists(), str(REPO_ROOT)))
    results.append(check("config/settings.json exists", (REPO_ROOT / "config" / "settings.json").exists(), ""))
    results.append(check("tools/ directory exists", (REPO_ROOT / "tools").exists(), ""))

    # Ollama binary
    ollama_bin = shutil.which("ollama")
    results.append(check("ollama binary in PATH", bool(ollama_bin), ollama_bin or "not found"))

    # Ollama server
    import urllib.request
    import urllib.error
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=4) as resp:
            ollama_running = resp.status == 200
    except Exception:
        ollama_running = False
    results.append(check("Ollama server responding", ollama_running,
                         "http://localhost:11434", CHECK_WARN))

    # Model
    model_available = False
    if ollama_running:
        try:
            with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=4) as resp:
                tags = json.loads(resp.read())
            models = [m.get("name", "") for m in tags.get("models", [])]
            model_available = bool(models)
            detail = f"{len(models)} model(s): {', '.join(models[:3])}"
        except Exception:
            detail = "could not list models"
        results.append(check("At least one model pulled", model_available, detail, CHECK_WARN))
    else:
        results.append(check("At least one model pulled", False, "skipped (Ollama not running)", CHECK_SKIP))

    # GPU
    rc_nv, _, _ = run_cmd(["nvidia-smi"], timeout=5)
    amd_present = Path("/dev/kfd").exists()
    gpu_ok = rc_nv == 0 or amd_present
    detail = "nvidia" if rc_nv == 0 else ("amd/rocm" if amd_present else "none")
    results.append(check("GPU detected", gpu_ok, detail, CHECK_WARN))

    return results


def main():
    print("\n" + "=" * 55)
    print("  GPU Debug Sidecar — Startup Diagnostics")
    print("=" * 55)
    print(f"  {now_iso()}\n")

    results = _run_checks()

    passes = sum(1 for r in results if r["status"] == CHECK_PASS)
    fails = sum(1 for r in results if r["status"] == CHECK_FAIL)
    warns = sum(1 for r in results if r["status"] == CHECK_WARN)
    total = len(results)

    print(f"\n  Results: {passes}/{total} passed, {warns} warnings, {fails} failures")

    overall = "ok" if fails == 0 else "degraded" if warns > 0 else "failed"
    if fails > 0:
        print(f"\n  FAILURES detected — check bootstrap.log for details")
    elif warns > 0:
        print(f"\n  Some checks are in warning state (non-fatal)")
    else:
        print(f"\n  All checks passed")

    print("=" * 55 + "\n")

    # Persist to state
    state = load_state()
    state["last_diagnostic_status"] = overall
    state["last_diagnostic_time"] = now_iso()
    if fails > 0:
        failed_names = [r["check"] for r in results if r["status"] == CHECK_FAIL]
        state["latest_known_issue"] = f"Startup diagnostic failures: {', '.join(failed_names)}"
    save_state(state)

    return fails == 0


if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok else 1)
