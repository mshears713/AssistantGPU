#!/usr/bin/env python3
"""GPU Debug Sidecar — Helper CLI

Usage:
    python helper.py [--no-llm]

Slash commands:
    /system               System status (CPU/RAM/disk/GPU/Python)
    /ollama               Ollama install/server/model status
    /logs [path...]       Summarize recent log errors/warnings
    /process <name>       Check if a process is running
    /outputs [path]       Inspect output files
    /repo [path]          Git repo status
    /repair [description] Generate repair packet for Claude Code
    /handoff              Show current handoff.md
    /state                Show current system_state.json
    /help                 Show this help
    /exit                 Quit

Natural language is also accepted when Ollama is running.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import textwrap
import traceback
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))

# ---------------------------------------------------------------------------
# Optional rich import
# ---------------------------------------------------------------------------
try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.markdown import Markdown
    from rich import print as rprint
    HAS_RICH = True
    console = Console()
except ImportError:
    HAS_RICH = False
    console = None  # type: ignore

# ---------------------------------------------------------------------------
# Local imports
# ---------------------------------------------------------------------------
from tools._base import load_settings, load_state
from tools import system_status, ollama_status, summarize_logs, check_process
from tools import inspect_outputs, repo_status, generate_repair_packet
from tools.state_manager import read_handoff, get_context_summary, update_state

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_PATH = REPO_ROOT / "logs" / "helper.log"
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

file_handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

logger = logging.getLogger("helper")
logger.setLevel(logging.DEBUG)
logger.addHandler(file_handler)

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _print(text: str, style: str = "") -> None:
    if HAS_RICH and style:
        console.print(text, style=style)
    else:
        print(text)


def _print_panel(title: str, content: str, border_style: str = "blue") -> None:
    if HAS_RICH:
        console.print(Panel(content, title=title, border_style=border_style))
    else:
        print(f"\n--- {title} ---")
        print(content)
        print("-" * 40)


def _print_header() -> None:
    if HAS_RICH:
        console.print(Panel(
            "[bold cyan]GPU Debug Sidecar[/bold cyan] — Helper CLI\n"
            "Type [yellow]/help[/yellow] for commands or describe your issue in plain text.\n"
            "Type [yellow]/exit[/yellow] to quit.",
            border_style="cyan",
        ))
    else:
        print("\n" + "=" * 50)
        print("  GPU Debug Sidecar — Helper CLI")
        print("  Type /help for commands. /exit to quit.")
        print("=" * 50)


def _format_result(result: dict[str, Any], verbose: bool = False) -> str:
    status = result.get("status", "unknown")
    tool = result.get("tool", "unknown")
    data = result.get("data", {})
    warnings = result.get("warnings", [])
    error = result.get("error", "")

    lines: list[str] = []

    if status == "error":
        lines.append(f"[ERROR] {tool}: {error}")
    elif status in ("ok", "warn"):
        if warnings:
            for w in warnings:
                lines.append(f"[WARN] {w}")

        # Tool-specific pretty formatting
        if tool == "system_status":
            lines += _format_system_status(data)
        elif tool == "ollama_status":
            lines += _format_ollama_status(data)
        elif tool == "summarize_logs":
            lines += _format_log_summary(data)
        elif tool == "check_process":
            lines += _format_process_check(data)
        elif tool == "inspect_outputs":
            lines += _format_outputs(data)
        elif tool == "repo_status":
            lines += _format_repo(data)
        else:
            lines.append(json.dumps(data, indent=2)[:1000])

    if verbose:
        lines.append(f"\n[tool={tool}, status={status}, ts={result.get('timestamp','')}]")

    return "\n".join(lines)


def _format_system_status(d: dict) -> list[str]:
    lines = []
    os_i = d.get("os", {})
    cpu = d.get("cpu", {})
    ram = d.get("ram", {})
    disk = d.get("disk", {})
    py = d.get("python", {})
    gpu = d.get("gpu", {})

    lines.append(f"OS:      {os_i.get('distro', os_i.get('system', 'unknown'))}")
    lines.append(f"Arch:    {os_i.get('machine', 'unknown')}  Host: {os_i.get('hostname', 'unknown')}")
    if cpu.get("available"):
        lines.append(f"CPU:     {cpu.get('count_logical','?')} logical cores  {cpu.get('percent','?')}% used")
    if ram.get("available"):
        lines.append(f"RAM:     {ram.get('total_gb','?')} GB total  {ram.get('used_percent','?')}% used  "
                     f"{ram.get('available_gb','?')} GB free")
    if disk.get("available"):
        lines.append(f"Disk:    {disk.get('total_gb','?')} GB total  {disk.get('used_percent','?')}% used  "
                     f"{disk.get('free_gb','?')} GB free")
    lines.append(f"Python:  {py.get('version','?')}  venv: {py.get('in_venv','?')}")

    if gpu.get("nvidia_present") or gpu.get("amd_present"):
        for det in gpu.get("details", []):
            if det.get("vendor") == "nvidia":
                lines.append(f"GPU:     NVIDIA {det.get('name','')} {det.get('memory_total','')} "
                             f"({det.get('utilization','')} util, {det.get('memory_free','')} free)")
            elif det.get("vendor") == "amd":
                lines.append(f"GPU:     AMD/ROCm present")
    else:
        lines.append("GPU:     none (CPU-only)")

    return lines


def _format_ollama_status(d: dict) -> list[str]:
    lines = []
    lines.append(f"Binary installed:  {_yn(d.get('installed'))}")
    lines.append(f"Version:           {d.get('version') or 'unknown'}")
    lines.append(f"Server running:    {_yn(d.get('server_running'))}  ({d.get('host','')})")
    lines.append(f"Systemd active:    {_yn(d.get('systemd_active'))}")
    lines.append(f"Target model:      {d.get('target_model','?')}")
    lines.append(f"Model available:   {_yn(d.get('target_model_available'))}")
    models = d.get("available_models", [])
    lines.append(f"All models:        {', '.join(models) if models else 'none pulled'}")
    return lines


def _format_log_summary(d: dict) -> list[str]:
    lines = []
    lines.append(f"Logs dir:  {d.get('logs_dir','?')}")
    lines.append(f"Files:     {d.get('files_checked',0)}")
    lines.append(f"Errors:    {d.get('total_errors',0)}")
    lines.append(f"Warnings:  {d.get('total_warnings',0)}")
    for fname, summary in d.get("summaries", {}).items():
        if not summary.get("exists"):
            lines.append(f"  {fname}: [not found]")
            continue
        errs = summary.get("recent_errors", [])
        lines.append(f"\n  [{fname}] {summary.get('size_bytes',0)} bytes  "
                     f"errors={summary.get('error_count',0)} warns={summary.get('warn_count',0)}")
        for e in errs[-3:]:
            lines.append(f"    ! {e[:120]}")
    return lines


def _format_process_check(d: dict) -> list[str]:
    lines = []
    name = d.get("name", "?")
    running = d.get("is_running", False)
    lines.append(f"Process '{name}': {'RUNNING' if running else 'NOT RUNNING'}")
    lines.append(f"Instances found:  {d.get('process_count',0)}")
    for proc in d.get("processes", [])[:3]:
        pid = proc.get("pid", "?")
        mem = proc.get("memory_mb")
        mem_str = f"  {mem} MB" if mem is not None else ""
        lines.append(f"  PID {pid}: {proc.get('cmdline','')[:80]}{mem_str}")
    svc = d.get("systemd")
    if svc:
        lines.append(f"  Systemd state: {svc.get('active_state','?')}")
    return lines


def _format_outputs(d: dict) -> list[str]:
    lines = []
    lines.append(f"Path:          {d.get('path','?')}")
    lines.append(f"Total files:   {d.get('total_files',0)}")
    lines.append(f"Empty files:   {d.get('empty_files',0)}")
    lines.append(f"Total size:    {d.get('total_size_mb',0)} MB")
    for f in d.get("recent_files", [])[:5]:
        name = Path(f.get("path","")).name
        sz = f.get("size_bytes",0)
        empty_flag = " [EMPTY]" if f.get("empty") else ""
        lines.append(f"  {name}: {sz} bytes{empty_flag}")
    return lines


def _format_repo(d: dict) -> list[str]:
    lines = []
    lines.append(f"Branch:   {d.get('branch','?')}")
    lines.append(f"Commit:   {d.get('commit_short','?')} — {d.get('commit_message','')[:60]}")
    lines.append(f"Date:     {d.get('commit_date','?')}")
    lines.append(f"Dirty:    {d.get('dirty','?')}  ({len(d.get('changed_files',[]))} changed)")
    remotes = d.get("remotes", [])
    if remotes:
        lines.append(f"Remote:   {remotes[0]}")
    for c in d.get("recent_commits", [])[:3]:
        lines.append(f"  {c}")
    return lines


def _yn(val: Any) -> str:
    if val is True:
        return "yes"
    if val is False:
        return "no"
    return str(val)


# ---------------------------------------------------------------------------
# Ollama LLM integration
# ---------------------------------------------------------------------------

def _ollama_available(host: str) -> bool:
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def _ask_ollama(
    prompt: str,
    model: str,
    host: str,
    context: str = "",
    timeout: int = 60,
) -> str:
    """Send a single chat message to Ollama and return the response text."""
    system_msg = (
        "You are a GPU Debug Sidecar assistant running on a remote Linux machine. "
        "You help diagnose issues with the local environment, Ollama, GPU, and workloads. "
        "Be concise. Always suggest a specific next diagnostic step. "
        "Never propose running arbitrary shell commands; instead suggest using the available "
        "slash commands: /system, /ollama, /logs, /process <name>, /outputs, /repo, /repair.\n\n"
        + context
    )

    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
    }).encode()

    req = urllib.request.Request(
        f"{host}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
            return data.get("message", {}).get("content", "").strip()
    except Exception as e:
        return f"(LLM unavailable: {e})"


# ---------------------------------------------------------------------------
# Command routing
# ---------------------------------------------------------------------------

def _run_tool_safe(fn, *args, **kwargs) -> dict:
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        logger.error(f"Tool error {fn.__module__}: {e}", exc_info=True)
        return {"tool": fn.__module__, "status": "error", "error": str(e), "data": {}}


def _handle_slash(cmd: str, args: str, settings: dict, use_llm: bool, model: str, host: str) -> str:
    cmd = cmd.lower()

    if cmd == "help":
        return __doc__ or "See helper.py --help"

    if cmd in ("exit", "quit", "q"):
        _print("Goodbye.", style="bold")
        sys.exit(0)

    if cmd == "system":
        result = _run_tool_safe(system_status.run)
        return _format_result(result)

    if cmd == "ollama":
        result = _run_tool_safe(ollama_status.run)
        # Update state with fresh ollama info
        data = result.get("data", {})
        update_state({
            "ollama_installed": data.get("installed", False),
            "ollama_running": data.get("server_running", False),
        })
        return _format_result(result)

    if cmd == "logs":
        paths = args.split() if args.strip() else None
        result = _run_tool_safe(summarize_logs.run, paths)
        return _format_result(result)

    if cmd == "process":
        name = args.strip()
        if not name:
            return "[WARN] Usage: /process <name>"
        result = _run_tool_safe(check_process.run, name)
        return _format_result(result)

    if cmd == "outputs":
        path = args.strip() or None
        result = _run_tool_safe(inspect_outputs.run, path)
        return _format_result(result)

    if cmd == "repo":
        path = args.strip() or None
        result = _run_tool_safe(repo_status.run, path)
        return _format_result(result)

    if cmd == "repair":
        description = args.strip()
        if not description and use_llm and _ollama_available(host):
            _print("Describe the issue (or press Enter to skip): ", style="yellow")
            try:
                description = input().strip()
            except (EOFError, KeyboardInterrupt):
                description = ""
        result = _run_tool_safe(generate_repair_packet.run, description)
        packet_path = result.get("data", {}).get("packet_path", "")
        output = _format_result(result)
        if packet_path:
            output += f"\n\nRepair packet saved: {packet_path}"
        return output

    if cmd == "handoff":
        return read_handoff()

    if cmd == "state":
        state = load_state()
        return json.dumps(state, indent=2)

    return f"[WARN] Unknown command: /{cmd}. Type /help for available commands."


def _route_natural_language(user_input: str, use_llm: bool, model: str, host: str) -> str:
    """Try to route natural language to a slash command, then optionally ask LLM."""
    lower = user_input.lower()

    # Simple keyword routing — reliable fallback even if LLM is down
    if any(k in lower for k in ["system", "cpu", "ram", "disk", "memory", "hardware", "os"]):
        return _handle_slash("system", "", {}, use_llm, model, host)
    if any(k in lower for k in ["ollama", "model", "llm", "ai server", "serve"]):
        return _handle_slash("ollama", "", {}, use_llm, model, host)
    if any(k in lower for k in ["log", "error", "warning", "crash", "exception"]):
        return _handle_slash("logs", "", {}, use_llm, model, host)
    if any(k in lower for k in ["process", "running", "service", "worker"]):
        # Try to extract process name
        words = user_input.split()
        name = words[-1] if len(words) > 1 else "ollama"
        return _handle_slash("process", name, {}, use_llm, model, host)
    if any(k in lower for k in ["output", "file", "result", "audio", "workload"]):
        return _handle_slash("outputs", "", {}, use_llm, model, host)
    if any(k in lower for k in ["git", "repo", "branch", "commit", "code"]):
        return _handle_slash("repo", "", {}, use_llm, model, host)
    if any(k in lower for k in ["repair", "packet", "claude", "help me", "broken", "fix", "debug"]):
        return _handle_slash("repair", user_input, {}, use_llm, model, host)
    if any(k in lower for k in ["handoff", "context", "summary", "status"]):
        return _handle_slash("handoff", "", {}, use_llm, model, host)

    # Fall back to LLM if available
    if use_llm and _ollama_available(host):
        ctx = get_context_summary()
        return _ask_ollama(user_input, model, host, context=ctx)

    # Last resort
    return (
        f"I didn't recognize that as a slash command and Ollama is not available for "
        f"natural language routing.\n\nTry: /system, /ollama, /logs, /repair, /help"
    )


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main() -> None:
    use_llm = "--no-llm" not in sys.argv

    settings = load_settings()
    model = settings.get("ollama", {}).get("model", "qwen2.5:1.5b")
    host = settings.get("ollama", {}).get("host", "http://localhost:11434")
    log_interactions = settings.get("helper", {}).get("log_interactions", True)

    _print_header()

    # Check LLM availability once at startup
    llm_ok = use_llm and _ollama_available(host)
    if llm_ok:
        _print(f"Ollama available: {model} at {host}", style="dim green" if HAS_RICH else "")
    else:
        _print(
            "Ollama not available — running in slash-command-only mode. "
            "Try /ollama to diagnose.",
            style="dim yellow" if HAS_RICH else "",
        )

    _print("", style="")

    while True:
        try:
            if HAS_RICH:
                console.print("[bold cyan]>[/bold cyan] ", end="")
                raw = input()
            else:
                raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            _print("\nGoodbye.")
            break

        raw = raw.strip()
        if not raw:
            continue

        logger.info(f"User input: {raw!r}")

        try:
            if raw.startswith("/"):
                parts = raw[1:].split(None, 1)
                cmd = parts[0] if parts else ""
                args = parts[1] if len(parts) > 1 else ""
                response = _handle_slash(cmd, args, settings, use_llm, model, host)
            else:
                response = _route_natural_language(raw, use_llm, model, host)

            _print_panel("Response", response)
            logger.info(f"Response (first 200): {response[:200]!r}")

        except SystemExit:
            break
        except Exception as e:
            err_msg = f"Unexpected error: {e}\n{traceback.format_exc()}"
            logger.error(err_msg)
            _print(f"[ERROR] {e}", style="bold red" if HAS_RICH else "")
            _print("Check logs/helper.log for details.")


if __name__ == "__main__":
    main()
