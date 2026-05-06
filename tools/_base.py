"""Shared utilities for diagnostic tools."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent


def repo_root() -> Path:
    return REPO_ROOT


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_cmd(args: list[str], timeout: int = 10) -> tuple[int, str, str]:
    """Run a subprocess safely. Returns (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except FileNotFoundError:
        return -1, "", f"command not found: {args[0]}"
    except subprocess.TimeoutExpired:
        return -2, "", f"timed out after {timeout}s"
    except Exception as e:
        return -3, "", str(e)


def load_settings() -> dict[str, Any]:
    settings_path = REPO_ROOT / "config" / "settings.json"
    try:
        with open(settings_path) as f:
            return json.load(f)
    except Exception:
        return {}


def load_state() -> dict[str, Any]:
    state_path = REPO_ROOT / "state" / "system_state.json"
    try:
        with open(state_path) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state: dict[str, Any]) -> None:
    state_path = REPO_ROOT / "state" / "system_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with open(state_path, "w") as f:
        json.dump(state, f, indent=2)


def result_ok(data: dict[str, Any], tool: str) -> dict[str, Any]:
    return {"tool": tool, "status": "ok", "timestamp": now_iso(), "data": data}


def result_error(message: str, tool: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "tool": tool,
        "status": "error",
        "timestamp": now_iso(),
        "error": message,
        "data": data or {},
    }


def result_warn(data: dict[str, Any], tool: str, warnings: list[str]) -> dict[str, Any]:
    return {
        "tool": tool,
        "status": "warn",
        "timestamp": now_iso(),
        "warnings": warnings,
        "data": data,
    }


def print_result(result: dict[str, Any]) -> None:
    """Print tool result as JSON to stdout."""
    print(json.dumps(result, indent=2))
