"""State and handoff file management."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools._base import REPO_ROOT, now_iso, load_state, save_state


HANDOFF_PATH = REPO_ROOT / "state" / "handoff.md"


def update_state(updates: dict[str, Any]) -> dict[str, Any]:
    state = load_state()
    state.update(updates)
    save_state(state)
    return state


def update_handoff(
    what_machine_does: str = "",
    last_attempted: str = "",
    failed: str = "",
    succeeded: str = "",
    claude_notes: str = "",
    next_step: str = "",
) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    state = load_state()

    content_lines = [
        "# GPU Debug Sidecar — Handoff",
        "",
        f"_Last updated: {ts}_",
        "",
        "## What This Machine Is Doing",
        "",
        what_machine_does or "GPU Debug Sidecar running.",
        "",
        "## What Was Last Attempted",
        "",
        last_attempted or "See bootstrap.log for details.",
        "",
        "## What Failed",
        "",
        failed or state.get("latest_known_issue") or "Nothing known.",
        "",
        "## What Succeeded",
        "",
        succeeded or f"Bootstrap at {state.get('last_bootstrap_time', 'unknown')}.",
        "",
        "## What Claude Code Should Know",
        "",
        claude_notes or (
            f"- Repo: {REPO_ROOT}\n"
            f"- Bootstrap log: {REPO_ROOT}/logs/bootstrap.log\n"
            f"- Settings: {REPO_ROOT}/config/settings.json\n"
            f"- Ollama model: {state.get('ollama_model', 'qwen2.5:1.5b')}\n"
            f"- GPU detected: {state.get('gpu_detected', False)}\n"
            f"- Last diagnostic: {state.get('last_diagnostic_status', 'unknown')}"
        ),
        "",
        "## Next Recommended Test",
        "",
        "```bash",
        next_step or "python helper.py  # then try /system, /ollama, /repair",
        "```",
    ]

    HANDOFF_PATH.parent.mkdir(parents=True, exist_ok=True)
    HANDOFF_PATH.write_text("\n".join(content_lines), encoding="utf-8")


def read_handoff() -> str:
    if not HANDOFF_PATH.exists():
        return "(No handoff file found. Run bootstrap.sh first.)"
    return HANDOFF_PATH.read_text(encoding="utf-8")


def get_context_summary() -> str:
    """Return a short context string for LLM prompts."""
    state = load_state()
    lines = [
        "Current machine state:",
        f"- OS: {state.get('os_info', {}).get('distro', 'Linux')}",
        f"- Python: {state.get('python_version', 'unknown')}",
        f"- Ollama installed: {state.get('ollama_installed', False)}",
        f"- Ollama running: {state.get('ollama_running', False)}",
        f"- Ollama model: {state.get('ollama_model', 'qwen2.5:1.5b')}",
        f"- GPU detected: {state.get('gpu_detected', False)}",
        f"- Last diagnostic: {state.get('last_diagnostic_status', 'not_run')}",
        f"- Last issue: {state.get('latest_known_issue', 'none')}",
        f"- Workload status: {state.get('current_workload_status', 'unknown')}",
    ]
    return "\n".join(lines)
