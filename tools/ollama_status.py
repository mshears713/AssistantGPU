"""Tool: ollama_status — Ollama installed/running/model available."""
from __future__ import annotations

import json
import urllib.request
import urllib.error
from pathlib import Path

from tools._base import (
    REPO_ROOT, now_iso, result_ok, result_warn, result_error,
    run_cmd, load_settings, print_result
)


def _ollama_http_tags(host: str, timeout: int = 5) -> dict | None:
    """GET /api/tags from Ollama. Returns parsed JSON or None."""
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=timeout) as resp:
            return json.loads(resp.read())
    except Exception:
        return None


def run(host: str | None = None) -> dict:
    settings = load_settings()
    host = host or settings.get("ollama", {}).get("host", "http://localhost:11434")
    target_model = settings.get("ollama", {}).get("model", "qwen2.5:1.5b")

    warnings: list[str] = []
    data: dict = {
        "host": host,
        "target_model": target_model,
    }

    # 1. Is ollama binary installed?
    rc, out, err = run_cmd(["ollama", "--version"])
    data["installed"] = rc == 0
    data["version"] = out if rc == 0 else None
    if rc != 0:
        warnings.append("ollama binary not found in PATH")

    # 2. Is systemd service active?
    rc2, out2, _ = run_cmd(["systemctl", "is-active", "ollama"])
    data["systemd_active"] = out2.strip() == "active"

    # 3. Is the HTTP server responding?
    tags_response = _ollama_http_tags(host)
    data["server_running"] = tags_response is not None

    if not data["server_running"]:
        warnings.append(f"Ollama server not responding at {host}")

    # 4. Which models are available?
    available_models: list[str] = []
    if tags_response:
        models_raw = tags_response.get("models", [])
        available_models = [m.get("name", "") for m in models_raw]
    data["available_models"] = available_models

    # 5. Is the target model available?
    model_base = target_model.split(":")[0]
    data["target_model_available"] = any(
        m == target_model or m.startswith(model_base + ":")
        for m in available_models
    )

    if not data["target_model_available"] and data["server_running"]:
        warnings.append(
            f"Target model '{target_model}' not found. "
            f"Run: ollama pull {target_model}"
        )

    # 6. Ollama process info
    rc3, out3, _ = run_cmd(["pgrep", "-a", "ollama"])
    data["process_running"] = rc3 == 0
    if rc3 == 0:
        data["process_info"] = out3[:200]

    # 7. Log file location hint
    rc4, out4, _ = run_cmd(["journalctl", "-u", "ollama", "-n", "3", "--no-pager"])
    data["recent_log_lines"] = out4[:500] if rc4 == 0 else "journalctl not available"

    if not warnings:
        return result_ok(data, "ollama_status")
    return result_warn(data, "ollama_status", warnings)


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
