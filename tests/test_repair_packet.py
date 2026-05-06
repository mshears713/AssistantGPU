"""Tests for repair packet generation."""
import json
import sys
from pathlib import Path
from datetime import datetime, timezone

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import pytest
from tools import generate_repair_packet
from tools._base import load_state


class TestRepairPacket:
    def test_run_returns_ok_result(self):
        result = generate_repair_packet.run("Test issue for unit test")
        assert isinstance(result, dict)
        assert result["status"] in ("ok", "warn", "error")
        assert result["tool"] == "generate_repair_packet"

    def test_packet_file_created(self):
        result = generate_repair_packet.run("Unit test packet")
        assert "data" in result
        packet_path = result["data"].get("packet_path")
        assert packet_path is not None
        assert Path(packet_path).exists()

    def test_packet_is_markdown(self):
        result = generate_repair_packet.run("Markdown check")
        packet_path = result["data"]["packet_path"]
        content = Path(packet_path).read_text()
        assert "# GPU Debug Sidecar" in content
        assert "## Issue Description" in content

    def test_packet_contains_issue(self):
        issue = "UNIQUE_TEST_ISSUE_STRING_12345"
        result = generate_repair_packet.run(issue)
        packet_path = result["data"]["packet_path"]
        content = Path(packet_path).read_text()
        assert issue in content

    def test_packet_contains_environment(self):
        result = generate_repair_packet.run("env check")
        packet_path = result["data"]["packet_path"]
        content = Path(packet_path).read_text()
        assert "## Environment Summary" in content
        assert "## Ollama Status" in content

    def test_packet_contains_claude_code_prompt(self):
        result = generate_repair_packet.run("claude prompt check")
        packet_path = result["data"]["packet_path"]
        content = Path(packet_path).read_text()
        assert "Recommended Prompt for Claude Code" in content

    def test_packet_path_is_timestamped(self):
        result = generate_repair_packet.run("timestamp check")
        packet_path = Path(result["data"]["packet_path"])
        assert packet_path.name.startswith("repair_")
        assert packet_path.suffix == ".md"

    def test_state_updated_with_packet_path(self):
        result = generate_repair_packet.run("state update check")
        packet_path = result["data"]["packet_path"]
        state = load_state()
        assert state.get("last_repair_packet_path") == packet_path

    def test_empty_description_still_works(self):
        result = generate_repair_packet.run("")
        assert result["status"] in ("ok", "warn", "error")
        if result["status"] != "error":
            assert Path(result["data"]["packet_path"]).exists()

    def test_multiple_packets_dont_overwrite(self):
        import time
        result1 = generate_repair_packet.run("first packet")
        time.sleep(1.1)  # ensure different timestamp
        result2 = generate_repair_packet.run("second packet")
        path1 = result1["data"]["packet_path"]
        path2 = result2["data"]["packet_path"]
        assert path1 != path2
        assert Path(path1).exists()
        assert Path(path2).exists()

    def test_packets_dir_exists(self):
        packets_dir = REPO_ROOT / "state" / "repair_packets"
        assert packets_dir.exists()
        assert packets_dir.is_dir()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
