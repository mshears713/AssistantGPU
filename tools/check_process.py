"""Tool: check_process — check whether a named process/service is running."""
from __future__ import annotations

import sys

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

from tools._base import result_ok, result_warn, result_error, run_cmd


def _find_by_psutil(name: str) -> list[dict]:
    matches: list[dict] = []
    if not HAS_PSUTIL:
        return matches
    name_lower = name.lower()
    for proc in psutil.process_iter(["pid", "name", "status", "cmdline", "cpu_percent", "memory_info"]):
        try:
            pname = proc.info["name"] or ""
            cmdline = " ".join(proc.info["cmdline"] or [])
            if name_lower in pname.lower() or name_lower in cmdline.lower():
                mem_mb = (
                    round(proc.info["memory_info"].rss / 1e6, 1)
                    if proc.info["memory_info"]
                    else None
                )
                matches.append({
                    "pid": proc.info["pid"],
                    "name": pname,
                    "status": proc.info["status"],
                    "cmdline": cmdline[:200],
                    "cpu_percent": proc.info["cpu_percent"],
                    "memory_mb": mem_mb,
                })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return matches


def _find_by_pgrep(name: str) -> list[dict]:
    rc, out, _ = run_cmd(["pgrep", "-a", "-f", name])
    if rc != 0 or not out:
        return []
    matches: list[dict] = []
    for line in out.splitlines():
        parts = line.split(None, 1)
        if parts:
            matches.append({
                "pid": int(parts[0]),
                "cmdline": parts[1] if len(parts) > 1 else "",
            })
    return matches


def _systemd_status(name: str) -> dict | None:
    rc, out, _ = run_cmd(["systemctl", "is-active", name])
    if rc == 0 or out:
        rc2, out2, _ = run_cmd(["systemctl", "status", name, "--no-pager", "-n", "5"])
        return {
            "active_state": out.strip(),
            "status_excerpt": out2[:500],
        }
    return None


def run(name: str) -> dict:
    if not name:
        return result_error("Process name required", "check_process")

    processes = _find_by_psutil(name) if HAS_PSUTIL else _find_by_pgrep(name)
    if not processes and not HAS_PSUTIL:
        processes = _find_by_pgrep(name)

    systemd = _systemd_status(name)

    is_running = len(processes) > 0 or (
        systemd is not None and systemd.get("active_state") == "active"
    )

    data = {
        "name": name,
        "is_running": is_running,
        "process_count": len(processes),
        "processes": processes[:5],  # cap at 5 entries
        "systemd": systemd,
    }

    if not is_running:
        return result_warn(data, "check_process", [f"Process '{name}' is NOT running"])
    return result_ok(data, "check_process")


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "ollama"
    import json
    print(json.dumps(run(name), indent=2))
