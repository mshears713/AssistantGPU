# PRD: GPU Debug Sidecar V1

## Project Name

**GPU Debug Sidecar**

## One-Sentence Goal

Build a bootstrapable remote AI workstation helper that installs and runs a small local Ollama model, exposes constrained diagnostic tools, captures startup/runtime logs, and generates clean repair packets for a frontier coding agent.

## Core Principle

This is **not** a self-fixing autonomous server.

This is:

> A lightweight AI-assisted debugging sidecar for remote Linux/GPU environments.

The helper observes, summarizes, diagnoses, and packages context. It does **not** rewrite the application code, self-heal infrastructure, or run uncontrolled shell commands.

---

# 1. Context

The user wants to learn remote server/GPU workflows while building a reusable debugging helper that can live temporarily beside a workload on a rented GPU machine.

The initial workload will eventually be a text-to-speech batch generator that consumes JSONL and emits audio files. However, tonight’s primary deliverable is the **helper sidecar**, not the TTS system.

The expected usage tomorrow:

1. User spins up a GPU VM.
2. User SSHs into the VM.
3. User clones this repo.
4. User runs one bootstrap command.
5. The machine installs/setup-checks Ollama and helper tools.
6. The helper can inspect the environment, logs, processes, output folders, and repo state.
7. If something fails, the helper generates a concise “repair packet” for Claude Code/Codex.

Ollama is appropriate for this V1 because it has official Linux install support, can be started locally with `ollama serve`, and supports structured outputs and tool calling in current documentation.

---

# 2. Non-Goals

Do **not** build these tonight:

- Full deployment platform
- Local desktop UI
- Autonomous repair loop
- Recursive agent workflow
- Self-modifying infrastructure
- Kubernetes, Docker Swarm, or complex orchestration
- Multi-model routing
- Production deployment manager
- Full TTS product
- GPU optimization layer
- AMD/NVIDIA-specific deep integration beyond detection/reporting

The sidecar must remain detachable. If removed, the target workload should still be able to run normally.

---

# 3. V1 Deliverables

## Deliverable A — Single Bootstrap Command

The repo must include one primary script:

```bash
bootstrap.sh
```

The user should be able to run it after cloning the repo on a fresh Ubuntu-like remote machine.

Expected responsibilities:

- Detect OS and shell environment
- Create required folders
- Install/verify Python
- Install/verify Ollama
- Start/verify Ollama service
- Pull one configured local model
- Initialize state files
- Run startup diagnostics
- Write logs
- Launch helper CLI or print clear next command

Startup debugging and helper debugging are different:

- **Startup debugging**: deterministic checks that run before the helper is ready.
- **Helper debugging**: interactive AI-assisted diagnostics after the helper is running.

This distinction must be clear in the repo and logs.

---

## Deliverable B — Helper CLI

The repo must include a CLI entrypoint:

```bash
helper.py
```

The helper should allow the user to type natural language requests such as:

- “Check system status”
- “Summarize the latest errors”
- “Is the workload running?”
- “Inspect outputs”
- “Generate a repair packet”

The helper should:

- Load project context from state files
- Use the local Ollama model
- Call constrained tools
- Return concise explanations
- Suggest a next diagnostic step
- Never execute arbitrary freeform shell commands from the model

---

## Deliverable C — Deterministic Diagnostic Tools

Create a `tools/` directory with small, focused utilities.

Minimum tools:

| Tool | Purpose |
|---|---|
| `system_status` | CPU/RAM/disk/GPU/Python/OS summary |
| `ollama_status` | Ollama installed/running/model available |
| `summarize_logs` | Extract recent errors/warnings from logs |
| `check_process` | Check whether a named process/service is running |
| `inspect_outputs` | Count files, sizes, empty files, recent outputs |
| `repo_status` | Git branch, commit, dirty state, remotes |
| `generate_repair_packet` | Produce clean handoff for Claude Code |

Each tool should return structured JSON internally.

The helper can translate the JSON into human-readable output, but the tool layer should remain deterministic.

---

## Deliverable D — State and Handoff Files

Create persistent files:

```text
state/system_state.json
state/handoff.md
state/repair_packets/
logs/
```

### `system_state.json`

Machine-readable state.

Should track:

- last bootstrap time
- OS info
- Python version
- Ollama status
- selected model
- GPU detected true/false
- last diagnostic status
- latest known issue
- current workload status
- last repair packet path

### `handoff.md`

Human-readable continuity.

Should include:

- what this machine is doing
- what was last attempted
- what failed
- what succeeded
- what Claude Code should know
- next recommended test

### `repair_packets/`

Each generated packet should be timestamped and include:

- issue summary
- relevant logs
- environment summary
- suspected failure area
- files/tool outputs inspected
- recommended prompt to give Claude Code

---

# 4. Research Task Before Coding

Claude Code should perform a short research pass before implementation. Do not overdo this. Spend enough time to avoid wrong assumptions.

Research questions:

## Ollama

Confirm:

- Current Linux install method
- How to run/start Ollama
- How to check if it is running
- Where logs are stored
- Current model pull/run syntax
- Current support for structured outputs
- Current support for tool calling

## Hugging Face / AMD / ROCm

Confirm:

- Whether Hugging Face tooling is needed in V1
- Whether `huggingface_hub` should be installed now or deferred
- Recommended virtual environment practice
- AMD/ROCm caveats if GPU detection is added

## Model Choice

Pick one small default Ollama model for V1.

Requirements:

- Small enough to pull quickly
- Good enough for logs and shell explanations
- Supports structured/tool-style interaction if possible
- Must not require a giant GPU

Recommended default: a small Qwen/Gemma/Phi coder or instruct model available through Ollama.

Add model name to config, not hardcoded everywhere.

---

# 5. Proposed Repo Structure

```text
gpu-debug-sidecar/
├── README.md
├── PRD.md
├── bootstrap.sh
├── helper.py
├── requirements.txt
├── config/
│   └── settings.json
├── tools/
│   ├── __init__.py
│   ├── system_status.py
│   ├── ollama_status.py
│   ├── summarize_logs.py
│   ├── check_process.py
│   ├── inspect_outputs.py
│   ├── repo_status.py
│   └── generate_repair_packet.py
├── state/
│   ├── system_state.json
│   ├── handoff.md
│   └── repair_packets/
├── logs/
│   ├── bootstrap.log
│   ├── helper.log
│   └── diagnostics.log
├── workloads/
│   └── fake_workload/
│       ├── README.md
│       └── fake_workload_config.json
└── tests/
    ├── test_tools.py
    ├── test_state_files.py
    └── test_repair_packet.py
```

---

# 6. Functional Requirements

## FR1 — Bootstrap Script

The bootstrap script must:

- Be idempotent where reasonable
- Log every major step
- Fail gracefully with useful messages
- Create missing folders
- Detect whether Ollama exists
- Install Ollama if absent
- Start Ollama if not running
- Pull configured model if absent
- Run startup diagnostics
- Write `state/system_state.json`
- Update `state/handoff.md`
- Print next command clearly

Success criteria:

- On a clean Ubuntu-like VM, the user can run one command and end with a usable helper CLI.
- If setup fails, `logs/bootstrap.log` contains enough context to give Claude Code.

---

## FR2 — Startup Diagnostics

Startup diagnostics must run before helper CLI.

They should check:

- OS
- shell
- user permissions
- disk space
- RAM
- Python version
- pip availability
- virtual environment status
- Ollama install
- Ollama server status
- model availability
- GPU presence if available
- Git availability
- repo directory status

Important:

Startup diagnostics are deterministic checks. They should not depend on the local model.

---

## FR3 — Helper CLI

The helper CLI must:

- Read `config/settings.json`
- Read `state/system_state.json`
- Read `state/handoff.md`
- Allow user prompts
- Route to one diagnostic tool at a time
- Ask for clarification if needed
- Produce concise responses
- Offer a next step
- Log interactions to `logs/helper.log`

V1 can use simple routing rules plus optional Ollama interpretation. Do not require perfect LLM tool routing tonight.

---

## FR4 — Tool Calling / Tool Routing

The helper should expose a constrained tool list.

Recommended command-style inputs:

```text
/system
/ollama
/logs
/process <name>
/outputs <path>
/repo <path>
/repair
/help
/exit
```

Natural language can be supported, but slash commands should exist as a reliable fallback.

This prevents the project from depending entirely on local model quality.

---

## FR5 — Repair Packet Generation

The repair packet generator must combine:

- User’s issue description
- Latest system status
- Latest Ollama status
- Latest relevant logs
- Repo status if available
- Output inspection if relevant
- Recommended Claude Code prompt

The repair packet should be saved to:

```text
state/repair_packets/repair_YYYYMMDD_HHMMSS.md
```

It should also print the path.

The output should be optimized for copy/paste into Claude Code.

---

## FR6 — Logging

Required logs:

| Log | Purpose |
|---|---|
| `bootstrap.log` | setup/install/startup process |
| `diagnostics.log` | deterministic tool outputs |
| `helper.log` | helper CLI interactions |
| optional workload logs | fake/TTS workload later |

Logs should avoid dumping endless noise. Prefer recent relevant excerpts.

---

## FR7 — Fake Workload

Add a fake workload so tomorrow’s test does not depend on TTS.

It should simulate:

- successful run
- missing dependency
- failed process
- output folder with files
- output folder with zero-byte files

This gives the helper something real to inspect.

Do not overbuild.

---

# 7. Non-Functional Requirements

## Simplicity

Prefer boring Python and shell scripts.

No LangChain unless strongly justified.

No database.

No web server.

No local UI.

## Safety

The helper must not allow the local model to run arbitrary shell commands.

Tools may run predefined commands internally, but only within constrained logic.

## Portability

Should work on a generic Ubuntu-like CPU or GPU VM.

GPU checks are optional diagnostics, not hard requirements.

## Debuggability

Every major step should leave a breadcrumb in logs.

If it fails tomorrow, the user should know:

- which step failed
- why it probably failed
- what log to paste into Claude Code

## Detachability

The sidecar must be removable without breaking the target workload.

---

# 8. Testing Requirements

## Unit-ish Tests

Create lightweight tests for:

- tool JSON output shape
- missing log file handling
- empty output folder handling
- repair packet creation
- state file creation
- config loading

## Manual Test Checklist

Add a `README` section with this checklist:

1. Clone repo.
2. Run bootstrap.
3. Confirm Ollama installed.
4. Confirm model pulled.
5. Start helper CLI.
6. Run `/system`.
7. Run `/ollama`.
8. Run fake workload success scenario.
9. Run `/outputs`.
10. Run fake workload failure scenario.
11. Run `/logs`.
12. Generate repair packet.
13. Confirm repair packet is useful for Claude Code.

## Failure Tests

Intentionally test:

- Ollama unavailable
- model missing
- log file missing
- output folder missing
- fake workload failure
- no GPU detected

No GPU should not be fatal.

---

# 9. Implementation Phases For Claude Code

## Phase 0 — Research and Decisions

Deliverables:

- Short `RESEARCH_NOTES.md`
- Confirm Ollama install approach
- Confirm selected default model
- Confirm whether Hugging Face is needed in V1
- Confirm minimal Python dependencies
- Confirm supported OS assumption

Acceptance criteria:

- Research is concise.
- No huge rabbit hole.
- Decisions are written down before coding.

---

## Phase 1 — Repo Scaffold

Deliverables:

- Repo structure
- README stub
- config file
- state folder
- logs folder
- requirements
- PRD copied into repo as `PRD.md`

Acceptance criteria:

- Repo is understandable before any logic is added.

---

## Phase 2 — Bootstrap Script

Deliverables:

- `bootstrap.sh`
- Creates folders
- Checks OS
- Checks Python
- Installs dependencies
- Installs/verifies Ollama
- Pulls model
- Runs startup diagnostics
- Writes logs
- Gives next command

Acceptance criteria:

- Running bootstrap twice should not completely break the environment.
- If a step fails, the log clearly says where.

---

## Phase 3 — Diagnostic Tools

Deliverables:

- system status tool
- Ollama status tool
- log summary tool
- process check tool
- output inspector
- repo status tool

Acceptance criteria:

- Each can be run directly.
- Each returns structured JSON or clearly structured output.
- Each handles missing files/folders gracefully.

---

## Phase 4 — State + Handoff

Deliverables:

- `system_state.json` management
- `handoff.md` update logic
- consistent timestamps
- latest diagnostic summary

Acceptance criteria:

- State updates after bootstrap.
- Handoff contains human-readable next steps.

---

## Phase 5 — Helper CLI

Deliverables:

- interactive CLI
- slash command support
- optional natural language routing
- reads state/handoff
- calls one tool at a time
- logs interactions

Acceptance criteria:

- User can run helper and use slash commands without the LLM being perfect.
- Natural language is nice-to-have, not mission-critical.

---

## Phase 6 — Repair Packet Generator

Deliverables:

- repair packet tool
- timestamped markdown output
- Claude Code-ready prompt section
- includes recent logs and status

Acceptance criteria:

- The packet is useful if pasted into Claude Code.
- It avoids giant log dumps.

---

## Phase 7 — Fake Workload

Deliverables:

- fake success scenario
- fake failure scenario
- fake output folder
- fake log outputs

Acceptance criteria:

- Helper can inspect fake workload and generate a repair packet.

---

## Phase 8 — Tests and Dry Run

Deliverables:

- lightweight tests
- manual checklist
- known limitations section
- tomorrow’s deployment guide

Acceptance criteria:

- Claude Code can run tests locally.
- README explains exactly how to test on remote VM tomorrow.

---

# 10. Recommended Default Behavior

When bootstrap completes, print something like:

```text
GPU Debug Sidecar bootstrap complete.

Next:
1. Run helper: python helper.py
2. Try: /system
3. Try: /ollama
4. Try fake workload test
5. If anything fails, run: /repair
```

Keep this human-friendly.

---

# 11. Claude Code Instruction

Use this as the opening instruction to Claude Code:

```text
You are building GPU Debug Sidecar V1.

Follow PRD.md closely. Prioritize reliability, simplicity, observability, deterministic diagnostics, and clear failure reporting.

Do not build autonomous repair. Do not add a web UI. Do not add Docker/Kubernetes unless absolutely necessary. Do not overbuild the TTS workload. The primary deliverable is a bootstrapable remote helper sidecar that installs/verifies Ollama, runs constrained diagnostic tools, maintains state/handoff files, and generates repair packets for a frontier coding agent.

Begin with a short research pass and write RESEARCH_NOTES.md before implementation. Then implement phase by phase. After each phase, run whatever tests/checks are practical and update handoff.md with progress, known issues, and next steps.
```

---

# 12. Definition of Done For Tonight

Tonight is successful if Claude produces a repo where:

- `bootstrap.sh` exists and is documented
- helper CLI exists
- Ollama install/verification path is implemented
- model pull is configurable
- startup diagnostics run before helper
- tools exist and return structured outputs
- state/handoff files are created
- repair packets can be generated
- fake workload exists
- README tells you exactly what to do tomorrow

Tomorrow’s success is not “everything works first try.”

Tomorrow’s success is:

> If it fails, the failure is understandable and packageable for Claude Code.
