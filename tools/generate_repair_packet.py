"""Tool: generate_repair_packet — produce clean handoff for Claude Code."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools._base import REPO_ROOT, now_iso, load_settings, load_state, save_state, result_ok, result_error
from tools import system_status, ollama_status, summarize_logs, repo_status, inspect_outputs


def _truncate(text: str, max_chars: int = 2000) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n... [truncated — {len(text) - max_chars} chars omitted]"


def _json_section(title: str, data: Any) -> str:
    return f"### {title}\n\n```json\n{json.dumps(data, indent=2)[:1500]}\n```\n"


def run(issue_description: str = "", include_outputs: bool = True) -> dict:
    settings = load_settings()
    state = load_state()

    ts = datetime.now(timezone.utc)
    ts_str = ts.strftime("%Y%m%d_%H%M%S")
    ts_human = ts.strftime("%Y-%m-%d %H:%M:%S UTC")

    packets_dir = REPO_ROOT / "state" / "repair_packets"
    packets_dir.mkdir(parents=True, exist_ok=True)
    packet_path = packets_dir / f"repair_{ts_str}.md"

    # Gather all diagnostics (best-effort — never let one failure stop others)
    def safe_run(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            return {"tool": fn.__module__, "status": "error", "error": str(e), "data": {}}

    sys_result = safe_run(system_status.run)
    oll_result = safe_run(ollama_status.run)
    log_result = safe_run(summarize_logs.run)
    repo_result = safe_run(repo_status.run)
    out_result = safe_run(inspect_outputs.run) if include_outputs else None

    issue_text = issue_description.strip() or "(No issue description provided by user)"

    # Build the markdown packet
    lines = [
        f"# GPU Debug Sidecar — Repair Packet",
        f"",
        f"**Generated:** {ts_human}",
        f"**Repo:** {REPO_ROOT}",
        f"",
        f"---",
        f"",
        f"## Issue Description",
        f"",
        issue_text,
        f"",
        f"---",
        f"",
        f"## Environment Summary",
        f"",
    ]

    # OS + Python from system_status
    sys_data = sys_result.get("data", {})
    os_info = sys_data.get("os", {})
    py_info = sys_data.get("python", {})
    ram_info = sys_data.get("ram", {})
    disk_info = sys_data.get("disk", {})
    gpu_info = sys_data.get("gpu", {})

    lines += [
        f"| Key | Value |",
        f"|---|---|",
        f"| OS | {os_info.get('distro', os_info.get('system', 'unknown'))} |",
        f"| Python | {py_info.get('version', 'unknown')} (in venv: {py_info.get('in_venv', '?')}) |",
        f"| RAM total | {ram_info.get('total_gb', '?')} GB |",
        f"| RAM used | {ram_info.get('used_percent', '?')}% |",
        f"| Disk free | {disk_info.get('free_gb', '?')} GB |",
        f"| GPU | {_gpu_summary(gpu_info)} |",
        f"| Ollama model | {state.get('ollama_model', settings.get('ollama', {}).get('model', 'unknown'))} |",
        f"",
    ]

    # Ollama status
    oll_data = oll_result.get("data", {})
    lines += [
        f"## Ollama Status",
        f"",
        f"| Key | Value |",
        f"|---|---|",
        f"| Installed | {oll_data.get('installed', '?')} |",
        f"| Server running | {oll_data.get('server_running', '?')} |",
        f"| Target model | {oll_data.get('target_model', '?')} |",
        f"| Model available | {oll_data.get('target_model_available', '?')} |",
        f"| Available models | {', '.join(oll_data.get('available_models', [])) or 'none'} |",
        f"",
    ]

    oll_warns = oll_result.get("warnings", [])
    if oll_warns:
        lines.append(f"**Ollama warnings:** {'; '.join(oll_warns)}\n")

    # Logs summary
    log_data = log_result.get("data", {})
    lines += [
        f"## Log Summary",
        f"",
        f"- Files checked: {log_data.get('files_checked', 0)}",
        f"- Total errors: {log_data.get('total_errors', 0)}",
        f"- Total warnings: {log_data.get('total_warnings', 0)}",
        f"",
    ]

    # Per-file recent errors
    for fname, summary in log_data.get("summaries", {}).items():
        errors = summary.get("recent_errors", [])
        if errors:
            lines.append(f"**{fname} errors:**")
            lines.append("```")
            for e in errors[-5:]:
                lines.append(e[:200])
            lines.append("```\n")

    # Repo status
    repo_data = repo_result.get("data", {})
    lines += [
        f"## Repo Status",
        f"",
        f"| Key | Value |",
        f"|---|---|",
        f"| Branch | {repo_data.get('branch', '?')} |",
        f"| Commit | {repo_data.get('commit_short', '?')} — {repo_data.get('commit_message', '')[:60]} |",
        f"| Dirty | {repo_data.get('dirty', '?')} |",
        f"| Changed files | {len(repo_data.get('changed_files', []))} |",
        f"",
    ]

    # Outputs
    if out_result:
        out_data = out_result.get("data", {})
        lines += [
            f"## Output Inspection",
            f"",
            f"- Path: {out_data.get('path', '?')}",
            f"- Total files: {out_data.get('total_files', 0)}",
            f"- Empty files: {out_data.get('empty_files', 0)}",
            f"- Total size: {out_data.get('total_size_mb', 0)} MB",
            f"",
        ]
        empty_paths = out_data.get("empty_file_paths", [])
        if empty_paths:
            lines.append("**Empty files:**")
            for ep in empty_paths[:10]:
                lines.append(f"- {ep}")
            lines.append("")

    # Suspected failure area
    lines += [
        f"## Suspected Failure Area",
        f"",
        _infer_failure_area(sys_result, oll_result, log_result),
        f"",
    ]

    # Recommended Claude Code prompt
    lines += [
        f"---",
        f"",
        f"## Recommended Prompt for Claude Code",
        f"",
        f"```",
        f"I'm debugging a GPU Debug Sidecar on a remote Linux machine.",
        f"",
        f"Issue: {issue_text}",
        f"",
        f"Environment:",
        f"- OS: {os_info.get('distro', 'Linux')}",
        f"- Python: {py_info.get('version', 'unknown')}",
        f"- Ollama installed: {oll_data.get('installed', '?')}",
        f"- Ollama running: {oll_data.get('server_running', '?')}",
        f"- Model available: {oll_data.get('target_model_available', '?')}",
        f"- GPU: {_gpu_summary(gpu_info)}",
        f"",
        f"Log errors found: {log_data.get('total_errors', 0)}",
        f"",
        f"Please help diagnose and suggest a fix. I can paste specific log",
        f"excerpts or run additional commands if needed.",
        f"```",
        f"",
        f"---",
        f"_Packet path: {packet_path}_",
    ]

    content = "\n".join(lines)
    packet_path.write_text(content, encoding="utf-8")

    # Update state
    state["last_repair_packet_path"] = str(packet_path)
    save_state(state)

    return result_ok(
        {
            "packet_path": str(packet_path),
            "issue": issue_text,
            "system_status": sys_result.get("status"),
            "ollama_status": oll_result.get("status"),
            "log_errors": log_data.get("total_errors", 0),
        },
        "generate_repair_packet",
    )


def _gpu_summary(gpu_info: dict) -> str:
    if gpu_info.get("nvidia_present"):
        details = gpu_info.get("details", [])
        if details:
            d = details[0]
            return f"NVIDIA {d.get('name', '')} {d.get('memory_total', '')}"
        return "NVIDIA (details unavailable)"
    if gpu_info.get("amd_present"):
        return "AMD (ROCm)"
    return "None (CPU-only)"


def _infer_failure_area(sys_r: dict, oll_r: dict, log_r: dict) -> str:
    areas: list[str] = []

    oll_data = oll_r.get("data", {})
    if not oll_data.get("installed"):
        areas.append("- Ollama is not installed. Run the bootstrap script.")
    elif not oll_data.get("server_running"):
        areas.append("- Ollama server is not running. Try: `ollama serve` or `systemctl start ollama`")
    elif not oll_data.get("target_model_available"):
        model = oll_data.get("target_model", "qwen2.5:1.5b")
        areas.append(f"- Target model not pulled. Run: `ollama pull {model}`")

    log_data = log_r.get("data", {})
    if log_data.get("total_errors", 0) > 0:
        areas.append("- Errors detected in log files (see Log Summary above)")

    sys_data = sys_r.get("data", {})
    ram = sys_data.get("ram", {})
    disk = sys_data.get("disk", {})
    if ram.get("used_percent", 0) > 90:
        areas.append(f"- High RAM usage: {ram['used_percent']}%")
    if disk.get("used_percent", 0) > 85:
        areas.append(f"- High disk usage: {disk['used_percent']}%")

    if not areas:
        return "No obvious failure area detected from automated checks. Review log excerpts above."

    return "\n".join(areas)


if __name__ == "__main__":
    desc = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""
    result = run(desc)
    packet_path = result.get("data", {}).get("packet_path", "")
    print(f"\nRepair packet generated: {packet_path}\n")
    if packet_path:
        print(Path(packet_path).read_text())
