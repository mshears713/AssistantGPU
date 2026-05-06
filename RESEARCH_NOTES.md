# Research Notes — GPU Debug Sidecar V1

_Written before implementation. Decisions locked in here so code matches intent._

---

## Ollama

**Install (Linux):**
```bash
curl -fsSL https://ollama.com/install.sh | sh
```
- Binary lands at `/usr/local/bin/ollama` (or `/usr/bin/ollama`)
- Installer registers a systemd service: `ollama.service`

**Running the server:**
```bash
ollama serve          # foreground
systemctl start ollama  # via systemd (if installed as service)
```

**Check if running:**
```bash
systemctl is-active ollama   # preferred
pgrep -x ollama              # fallback process check
curl -s http://localhost:11434/api/tags  # HTTP health check
```

**Logs:**
```bash
journalctl -u ollama -n 50 --no-pager   # systemd logs
# Also: ~/.ollama/logs/ on some installs
```

**Model operations:**
```bash
ollama pull qwen2.5:1.5b    # pull
ollama list                  # list installed models
ollama run qwen2.5:1.5b     # interactive run
```

**Python SDK:**
- Package: `ollama` (PyPI)
- Chat: `ollama.chat(model=..., messages=[...])`
- Tool calling: pass `tools=[...]` list with JSON-schema function definitions
- Structured output: pass `format=MyModel.model_json_schema()` (Pydantic)

---

## Selected Default Model

**`qwen2.5:1.5b`**

Rationale:
- ~1 GB download — pulls fast on any connection
- Supports instruction-following well enough for log/shell explanations
- Tool calling is workable at this size (Qwen2.5 family was fine-tuned for it)
- Runs on CPU (no GPU required for diagnostics sidecar)
- If GPU is present, it benefits but doesn't require it

Fallback model (configurable): `phi3:mini` (~2.2 GB, strong reasoning for its size)

Model name stored in `config/settings.json` — not hardcoded elsewhere.

---

## Hugging Face / ROCm

**Decision: Defer HF tooling entirely from V1.**

Reasons:
- V1 deliverable is the sidecar helper, not a model training or HF inference setup
- Ollama handles model management and inference locally
- Adding `huggingface_hub` now adds complexity with no V1 payoff
- Can be added in V2 when TTS workload needs it

**AMD/ROCm:**
- Detection only: check `rocm-smi` presence + `/dev/kfd` existence
- No deep integration — report detected/not-detected in system_status
- NVIDIA: `nvidia-smi` for detection and info

---

## Python Dependencies

Minimal set — all standard, well-maintained:

```
ollama          # Ollama Python SDK
psutil          # CPU/RAM/disk/process info
gitpython       # Git repo status
rich            # Terminal formatting (colors, panels, tables)
pydantic        # Schema validation (pairs with Ollama structured output)
```

No LangChain, no LlamaIndex, no database, no web framework.

Python minimum: 3.9+ (f-strings, dataclasses, match-statement not needed yet)

---

## GPU Detection Strategy

```python
# NVIDIA
subprocess.run(["nvidia-smi"], capture_output=True)  # returncode 0 = present

# AMD
os.path.exists("/dev/kfd")  # kernel fusion driver = ROCm GPU present
subprocess.run(["rocm-smi"], capture_output=True)  # returncode 0 = ROCm stack present
```

No GPU is not fatal — sidecar runs fine on CPU.

---

## OS Assumption

**Ubuntu 22.04+ or Debian-like Linux.**

Bootstrap checks `uname -s` for Linux. macOS is not supported (Ollama installer path differs).
`/etc/os-release` read for distro info.

---

## Safety Constraint

The local model must never execute arbitrary shell commands.

Tools are Python functions with hardcoded subprocess calls — the model can only _select_ a tool from the approved list, not compose new shell commands. This is enforced by the CLI routing layer.

---

## Decisions Summary

| Decision | Choice |
|---|---|
| Default model | `qwen2.5:1.5b` |
| Ollama install | official install.sh curl |
| Python min version | 3.9 |
| HF tooling | deferred to V2 |
| Web UI | none |
| Database | none |
| Autonomous repair | none |
| Tool calling safety | whitelist-only, no freeform shell |
| GPU requirement | optional diagnostic only |
| Supported OS | Ubuntu 22.04+ / Debian-like |
