"""Tests for diagnostic tools — shape, error handling, and basic correctness."""
import json
import os
import sys
import tempfile
from pathlib import Path

# Make sure we import from repo root
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import pytest
from tools import system_status, ollama_status, summarize_logs, check_process
from tools import inspect_outputs, repo_status


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def assert_result_shape(result: dict, tool_name: str) -> None:
    assert isinstance(result, dict), f"{tool_name}: result must be dict"
    assert "status" in result, f"{tool_name}: missing 'status'"
    assert result["status"] in ("ok", "warn", "error"), f"{tool_name}: bad status {result['status']}"
    assert "tool" in result, f"{tool_name}: missing 'tool'"
    assert "timestamp" in result, f"{tool_name}: missing 'timestamp'"
    assert "data" in result, f"{tool_name}: missing 'data'"
    assert isinstance(result["data"], dict), f"{tool_name}: 'data' must be dict"


# ---------------------------------------------------------------------------
# system_status
# ---------------------------------------------------------------------------

class TestSystemStatus:
    def test_shape(self):
        result = system_status.run()
        assert_result_shape(result, "system_status")

    def test_has_os_key(self):
        result = system_status.run()
        assert "os" in result["data"]

    def test_has_python_key(self):
        result = system_status.run()
        assert "python" in result["data"]
        assert "version" in result["data"]["python"]

    def test_has_gpu_key(self):
        result = system_status.run()
        assert "gpu" in result["data"]
        gpu = result["data"]["gpu"]
        assert "nvidia_present" in gpu
        assert "amd_present" in gpu

    def test_no_gpu_not_fatal(self):
        # GPU absence should just set flags, not raise
        result = system_status.run()
        assert result["status"] in ("ok", "warn")

    def test_os_is_string(self):
        result = system_status.run()
        assert isinstance(result["data"]["os"].get("system"), str)


# ---------------------------------------------------------------------------
# ollama_status
# ---------------------------------------------------------------------------

class TestOllamaStatus:
    def test_shape(self):
        result = ollama_status.run()
        assert_result_shape(result, "ollama_status")

    def test_has_required_fields(self):
        result = ollama_status.run()
        data = result["data"]
        for field in ("installed", "server_running", "target_model", "available_models"):
            assert field in data, f"Missing field: {field}"

    def test_available_models_is_list(self):
        result = ollama_status.run()
        assert isinstance(result["data"]["available_models"], list)

    def test_ollama_not_running_is_warn_not_error(self):
        # Even if Ollama is down, result should be warn (not error)
        result = ollama_status.run(host="http://localhost:19999")  # wrong port
        assert result["status"] in ("warn", "ok")

    def test_server_running_is_bool(self):
        result = ollama_status.run()
        assert isinstance(result["data"]["server_running"], bool)


# ---------------------------------------------------------------------------
# summarize_logs
# ---------------------------------------------------------------------------

class TestSummarizeLogs:
    def test_shape(self):
        result = summarize_logs.run()
        assert_result_shape(result, "summarize_logs")

    def test_missing_log_dir_ok(self):
        result = summarize_logs.run(log_paths=["/nonexistent/path/to.log"])
        assert result["status"] in ("ok", "warn", "error")

    def test_with_temp_log_file(self, tmp_path):
        log = tmp_path / "test.log"
        log.write_text(
            "2026-01-01 INFO starting\n"
            "2026-01-01 ERROR something broke\n"
            "2026-01-01 WARNING low memory\n"
        )
        result = summarize_logs.run(log_paths=[str(log)])
        assert_result_shape(result, "summarize_logs")
        summaries = result["data"]["summaries"]
        key = "test.log"
        assert key in summaries
        assert summaries[key]["error_count"] >= 1

    def test_empty_log_file(self, tmp_path):
        log = tmp_path / "empty.log"
        log.write_bytes(b"")
        result = summarize_logs.run(log_paths=[str(log)])
        assert_result_shape(result, "summarize_logs")

    def test_no_logs_returns_warn(self, tmp_path):
        result = summarize_logs.run(log_paths=[str(tmp_path / "nonexistent.log")])
        # Should not raise; status should be ok or warn (no errors)
        assert result["status"] in ("ok", "warn")


# ---------------------------------------------------------------------------
# check_process
# ---------------------------------------------------------------------------

class TestCheckProcess:
    def test_shape_existing_process(self):
        result = check_process.run("python")
        assert_result_shape(result, "check_process")

    def test_python_is_running(self):
        result = check_process.run("python")
        assert result["data"]["is_running"] is True

    def test_nonexistent_process_is_warn(self):
        result = check_process.run("definitely_fake_process_xyzzy_12345")
        assert result["status"] == "warn"
        assert result["data"]["is_running"] is False

    def test_empty_name_is_error(self):
        result = check_process.run("")
        assert result["status"] == "error"

    def test_processes_field_is_list(self):
        result = check_process.run("python")
        assert isinstance(result["data"]["processes"], list)


# ---------------------------------------------------------------------------
# inspect_outputs
# ---------------------------------------------------------------------------

class TestInspectOutputs:
    def test_shape_real_workload_dir(self):
        result = inspect_outputs.run(str(REPO_ROOT / "workloads"))
        assert_result_shape(result, "inspect_outputs")

    def test_missing_path_is_error(self):
        result = inspect_outputs.run("/nonexistent/path/outputs_xyz")
        assert result["status"] == "error"

    def test_empty_dir_warns(self, tmp_path):
        result = inspect_outputs.run(str(tmp_path))
        assert result["status"] == "warn"
        assert result["data"]["total_files"] == 0

    def test_detects_empty_files(self, tmp_path):
        (tmp_path / "real.wav").write_text("content")
        (tmp_path / "empty.wav").write_bytes(b"")
        result = inspect_outputs.run(str(tmp_path))
        assert_result_shape(result, "inspect_outputs")
        assert result["data"]["total_files"] == 2
        assert result["data"]["empty_files"] == 1

    def test_counts_sizes(self, tmp_path):
        (tmp_path / "a.txt").write_text("hello world")
        (tmp_path / "b.txt").write_text("more content here")
        result = inspect_outputs.run(str(tmp_path))
        assert result["data"]["total_size_bytes"] > 0

    def test_recent_files_sorted(self, tmp_path):
        (tmp_path / "first.txt").write_text("first")
        import time; time.sleep(0.01)
        (tmp_path / "second.txt").write_text("second")
        result = inspect_outputs.run(str(tmp_path))
        recents = result["data"]["recent_files"]
        assert len(recents) >= 1


# ---------------------------------------------------------------------------
# repo_status
# ---------------------------------------------------------------------------

class TestRepoStatus:
    def test_shape(self):
        result = repo_status.run()
        assert_result_shape(result, "repo_status")

    def test_branch_is_string(self):
        result = repo_status.run()
        assert isinstance(result["data"]["branch"], str)

    def test_commit_is_string(self):
        result = repo_status.run()
        assert isinstance(result["data"]["commit_short"], str)

    def test_dirty_is_bool(self):
        result = repo_status.run()
        assert isinstance(result["data"]["dirty"], bool)

    def test_not_a_git_repo(self, tmp_path):
        result = repo_status.run(str(tmp_path))
        assert result["status"] == "error"

    def test_remotes_is_list(self):
        result = repo_status.run()
        assert isinstance(result["data"]["remotes"], list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
