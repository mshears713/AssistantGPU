"""Tests for state file and handoff management."""
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import pytest
from tools._base import load_settings, load_state, save_state
from tools.state_manager import update_state, update_handoff, read_handoff, get_context_summary


class TestSettings:
    def test_load_settings_returns_dict(self):
        s = load_settings()
        assert isinstance(s, dict)

    def test_settings_has_ollama(self):
        s = load_settings()
        assert "ollama" in s

    def test_settings_has_model(self):
        s = load_settings()
        assert "model" in s["ollama"]

    def test_settings_model_is_string(self):
        s = load_settings()
        assert isinstance(s["ollama"]["model"], str)

    def test_settings_has_paths(self):
        s = load_settings()
        assert "paths" in s


class TestStateFile:
    def test_load_state_returns_dict(self):
        state = load_state()
        assert isinstance(state, dict)

    def test_state_has_required_keys(self):
        state = load_state()
        for key in ("ollama_installed", "ollama_running", "gpu_detected"):
            assert key in state, f"Missing key: {key}"

    def test_save_and_reload(self, tmp_path, monkeypatch):
        # Monkeypatch the state path
        state_file = tmp_path / "state" / "system_state.json"
        state_file.parent.mkdir(parents=True)

        import tools._base as base_module
        original = base_module.REPO_ROOT
        monkeypatch.setattr(base_module, "REPO_ROOT", tmp_path)

        test_state = {"test_key": "test_value", "gpu_detected": True}
        save_state(test_state)
        loaded = load_state()
        assert loaded["test_key"] == "test_value"
        assert loaded["gpu_detected"] is True

        monkeypatch.setattr(base_module, "REPO_ROOT", original)


class TestHandoff:
    def test_read_handoff_returns_string(self):
        result = read_handoff()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_update_handoff_creates_file(self, tmp_path, monkeypatch):
        import tools.state_manager as sm
        original_path = sm.HANDOFF_PATH
        sm.HANDOFF_PATH = tmp_path / "handoff.md"

        update_handoff(
            what_machine_does="Testing",
            last_attempted="unit test",
            failed="nothing",
            succeeded="handoff write",
        )

        assert sm.HANDOFF_PATH.exists()
        content = sm.HANDOFF_PATH.read_text()
        assert "Testing" in content
        assert "unit test" in content

        sm.HANDOFF_PATH = original_path

    def test_handoff_contains_sections(self):
        content = read_handoff()
        # Should have at least the main headings
        assert "##" in content or "# " in content

    def test_context_summary_returns_string(self):
        summary = get_context_summary()
        assert isinstance(summary, str)
        assert len(summary) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
