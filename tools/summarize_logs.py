"""Tool: summarize_logs — extract recent errors/warnings from log files."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tools._base import REPO_ROOT, result_ok, result_warn, result_error, load_settings


ERROR_PATTERNS = [
    re.compile(r"\b(ERROR|CRITICAL|FATAL|Exception|Traceback|Error:)\b", re.IGNORECASE),
]
WARN_PATTERNS = [
    re.compile(r"\b(WARN|WARNING|DEPRECATED|FAILED|fail)\b", re.IGNORECASE),
]


def _classify_line(line: str) -> str:
    for p in ERROR_PATTERNS:
        if p.search(line):
            return "error"
    for p in WARN_PATTERNS:
        if p.search(line):
            return "warn"
    return "info"


def _tail(path: Path, n: int) -> list[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            # Read last ~32KB to avoid huge reads
            read_size = min(size, 32768)
            f.seek(-read_size, 2)
            content = f.read().decode("utf-8", errors="replace")
        lines = content.splitlines()
        return lines[-n:]
    except Exception:
        return []


def _summarize_file(path: Path, max_lines: int) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "path": str(path)}

    size = path.stat().st_size
    lines = _tail(path, max_lines)

    errors: list[str] = []
    warnings: list[str] = []
    for line in lines:
        kind = _classify_line(line)
        if kind == "error":
            errors.append(line.strip())
        elif kind == "warn":
            warnings.append(line.strip())

    return {
        "exists": True,
        "path": str(path),
        "size_bytes": size,
        "lines_read": len(lines),
        "error_count": len(errors),
        "warn_count": len(warnings),
        "recent_errors": errors[-10:],   # at most 10 most recent errors
        "recent_warnings": warnings[-5:],
        "last_lines": lines[-20:],
    }


def run(log_paths: list[str] | None = None, max_lines: int | None = None) -> dict:
    settings = load_settings()
    max_lines = max_lines or settings.get("diagnostics", {}).get("max_log_lines", 100)
    logs_dir = REPO_ROOT / "logs"

    if log_paths:
        paths = [Path(p) for p in log_paths]
    else:
        paths = sorted(logs_dir.glob("*.log")) if logs_dir.exists() else []

    summaries: dict[str, Any] = {}
    total_errors = 0
    total_warnings = 0

    for p in paths:
        key = p.name
        summary = _summarize_file(p, max_lines)
        summaries[key] = summary
        total_errors += summary.get("error_count", 0)
        total_warnings += summary.get("warn_count", 0)

    data = {
        "logs_dir": str(logs_dir),
        "files_checked": len(paths),
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "summaries": summaries,
    }

    alert_msgs: list[str] = []
    if total_errors > 0:
        alert_msgs.append(f"{total_errors} error(s) found across log files")

    if not paths:
        alert_msgs.append("No log files found")

    if alert_msgs:
        return result_warn(data, "summarize_logs", alert_msgs)
    return result_ok(data, "summarize_logs")


if __name__ == "__main__":
    import json
    import sys
    paths = sys.argv[1:] if len(sys.argv) > 1 else None
    print(json.dumps(run(paths), indent=2))
