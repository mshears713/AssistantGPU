# GPU Debug Sidecar — Handoff

_Last updated: 2026-05-06 — Implementation complete_

## What This Machine Is Doing

GPU Debug Sidecar V1 implementation is complete. The repo is ready for deployment
on a remote Ubuntu GPU VM.

## What Was Last Attempted

Full implementation per PRD.md — all 8 phases complete:
- Phase 0: RESEARCH_NOTES.md written
- Phase 1: Repo scaffold (config, state, logs, requirements)
- Phase 2: bootstrap.sh (idempotent, OS check, Python, venv, Ollama install, model pull, diagnostics)
- Phase 3: All diagnostic tools (system_status, ollama_status, summarize_logs, check_process, inspect_outputs, repo_status, startup_diagnostics)
- Phase 4: State manager (system_state.json, handoff.md)
- Phase 5: Helper CLI (helper.py — slash commands + optional natural language via Ollama)
- Phase 6: Repair packet generator (timestamped .md, Claude Code prompt section)
- Phase 7: Fake workload (4 scenarios: success, missing_dep, crash, empty_outputs)
- Phase 8: Test suite (56 tests, all passing)

## What Failed

Nothing. 56/56 tests pass. All tools run correctly.

Startup diagnostics on this dev machine show:
- ollama not installed (expected — not on dev machine)
- No GPU (expected — dev environment)
These will pass on the actual GPU VM after bootstrap.sh runs.

## What Succeeded

- All tool imports and execution work
- All 4 fake workload scenarios produce expected output/logs
- Repair packet generation tested and verified
- Bootstrap script passes bash syntax check
- README has complete deployment guide and manual test checklist

## What Claude Code Should Know

- Entry point: `bash bootstrap.sh` then `python helper.py`
- Default model: `qwen2.5:1.5b` (configurable in `config/settings.json`)
- All slash commands work even when Ollama is not available (`--no-llm` flag)
- No GPU required for the sidecar to function
- Tests: `python -m pytest tests/ -v`

## Next Recommended Test

```bash
# On the GPU VM after cloning:
bash bootstrap.sh
source .venv/bin/activate
python helper.py
# Then: /system, /ollama, /repair
```
