#!/usr/bin/env bash
# GPU Debug Sidecar — Bootstrap Script
# Run on a fresh Ubuntu-like remote machine after cloning the repo.
# Usage: bash bootstrap.sh [--skip-ollama] [--skip-model-pull] [--model <name>]

set -euo pipefail

###############################################################################
# CONFIG
###############################################################################
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_FILE="$REPO_ROOT/logs/bootstrap.log"
SETTINGS_FILE="$REPO_ROOT/config/settings.json"
STATE_FILE="$REPO_ROOT/state/system_state.json"
HANDOFF_FILE="$REPO_ROOT/state/handoff.md"
VENV_DIR="$REPO_ROOT/.venv"
PYTHON_MIN="3.9"
OLLAMA_HOST="http://localhost:11434"

# Parse optional flags
SKIP_OLLAMA=false
SKIP_MODEL_PULL=false
CUSTOM_MODEL=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-ollama) SKIP_OLLAMA=true; shift ;;
    --skip-model-pull) SKIP_MODEL_PULL=true; shift ;;
    --model) CUSTOM_MODEL="$2"; shift 2 ;;
    *) echo "Unknown flag: $1"; exit 1 ;;
  esac
done

###############################################################################
# LOGGING HELPERS
###############################################################################
mkdir -p "$REPO_ROOT/logs" "$REPO_ROOT/state/repair_packets"

log() {
  local level="$1"; shift
  local msg="$*"
  local ts
  ts="$(date '+%Y-%m-%d %H:%M:%S')"
  echo "[$ts] [$level] $msg" | tee -a "$LOG_FILE"
}

log_info()  { log "INFO " "$@"; }
log_warn()  { log "WARN " "$@"; }
log_error() { log "ERROR" "$@"; }
log_ok()    { log "OK   " "$@"; }

section() {
  echo "" | tee -a "$LOG_FILE"
  echo "═══════════════════════════════════════════" | tee -a "$LOG_FILE"
  echo "  $*" | tee -a "$LOG_FILE"
  echo "═══════════════════════════════════════════" | tee -a "$LOG_FILE"
}

###############################################################################
# ERROR HANDLER
###############################################################################
FAILED_STEP=""
on_error() {
  local exit_code=$?
  local line_no="$1"
  log_error "Bootstrap FAILED at line $line_no (exit code $exit_code)"
  if [[ -n "$FAILED_STEP" ]]; then
    log_error "Failed step: $FAILED_STEP"
  fi
  log_error "See full log: $LOG_FILE"
  echo ""
  echo "Bootstrap failed. To debug:"
  echo "  cat $LOG_FILE"
  echo "  python helper.py  (if Python deps are installed)"
  exit $exit_code
}
trap 'on_error $LINENO' ERR

###############################################################################
# STEP TRACKER (sets FAILED_STEP so on_error knows where we were)
###############################################################################
step() { FAILED_STEP="$*"; log_info "Step: $*"; }

###############################################################################
# START
###############################################################################
section "GPU Debug Sidecar — Bootstrap"
log_info "Repo root: $REPO_ROOT"
log_info "Log file: $LOG_FILE"
log_info "Bootstrap started at $(date)"

###############################################################################
# 1. OS CHECK
###############################################################################
section "1. OS and Environment"
step "Check OS"

OS_NAME="$(uname -s)"
if [[ "$OS_NAME" != "Linux" ]]; then
  log_error "Unsupported OS: $OS_NAME. This sidecar targets Linux (Ubuntu 22.04+)."
  exit 1
fi
log_ok "OS: Linux"

DISTRO=""
if [[ -f /etc/os-release ]]; then
  DISTRO="$(grep '^PRETTY_NAME' /etc/os-release | cut -d= -f2 | tr -d '"')"
  log_info "Distro: $DISTRO"
fi

ARCH="$(uname -m)"
log_info "Architecture: $ARCH"

HOSTNAME_VAL="$(hostname 2>/dev/null || echo unknown)"
log_info "Hostname: $HOSTNAME_VAL"

CURRENT_USER="$(whoami)"
log_info "User: $CURRENT_USER"

###############################################################################
# 2. DISK AND RAM
###############################################################################
step "Check disk and RAM"

DISK_AVAIL_GB="$(df -BG "$REPO_ROOT" | awk 'NR==2 {gsub("G","",$4); print $4}')"
log_info "Disk available at repo: ${DISK_AVAIL_GB}GB"
if [[ "$DISK_AVAIL_GB" -lt 5 ]]; then
  log_warn "Low disk space (< 5 GB). Model pulls may fail."
fi

RAM_TOTAL_MB="$(awk '/MemTotal/ {printf "%d", $2/1024}' /proc/meminfo)"
log_info "Total RAM: ${RAM_TOTAL_MB}MB"
if [[ "$RAM_TOTAL_MB" -lt 1024 ]]; then
  log_warn "Low RAM (< 1 GB). Helper may be slow."
fi

###############################################################################
# 3. PYTHON CHECK
###############################################################################
section "2. Python"
step "Detect Python"

PYTHON_BIN=""
for candidate in python3 python; do
  if command -v "$candidate" &>/dev/null; then
    PY_VERSION="$("$candidate" --version 2>&1 | grep -oP '\d+\.\d+' | head -1)"
    PY_MAJOR="${PY_VERSION%%.*}"
    PY_MINOR="${PY_VERSION##*.}"
    if [[ "$PY_MAJOR" -ge 3 && "$PY_MINOR" -ge 9 ]]; then
      PYTHON_BIN="$candidate"
      log_ok "Found Python $PY_VERSION at $(command -v "$candidate")"
      break
    else
      log_warn "Found Python $PY_VERSION — too old (need >= $PYTHON_MIN)"
    fi
  fi
done

if [[ -z "$PYTHON_BIN" ]]; then
  log_info "Attempting to install python3 via apt..."
  sudo apt-get update -qq && sudo apt-get install -y -qq python3 python3-pip python3-venv
  PYTHON_BIN="python3"
  log_ok "Python installed"
fi

step "Check pip"
if ! "$PYTHON_BIN" -m pip --version &>/dev/null; then
  log_info "pip not found; attempting install..."
  sudo apt-get install -y -qq python3-pip || "$PYTHON_BIN" -m ensurepip --upgrade
fi
log_ok "pip available"

###############################################################################
# 4. VIRTUAL ENVIRONMENT
###############################################################################
section "3. Virtual Environment"
step "Create/verify venv"

if [[ ! -d "$VENV_DIR" ]]; then
  log_info "Creating virtual environment at $VENV_DIR ..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
  log_ok "venv created"
else
  log_ok "venv already exists"
fi

VENV_PYTHON="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"

step "Install Python dependencies"
log_info "Installing from requirements.txt ..."
"$VENV_PIP" install --quiet --upgrade pip
"$VENV_PIP" install --quiet -r "$REPO_ROOT/requirements.txt"
log_ok "Python dependencies installed"

###############################################################################
# 5. GIT CHECK
###############################################################################
section "4. Git"
step "Check git"

if command -v git &>/dev/null; then
  GIT_VERSION="$(git --version)"
  log_ok "git: $GIT_VERSION"
  GIT_BRANCH="$(git -C "$REPO_ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || echo 'unknown')"
  GIT_COMMIT="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo 'unknown')"
  log_info "Branch: $GIT_BRANCH, Commit: $GIT_COMMIT"
else
  log_warn "git not found — repo_status tool will be limited"
fi

###############################################################################
# 6. OLLAMA INSTALL / VERIFY
###############################################################################
section "5. Ollama"

if [[ "$SKIP_OLLAMA" == "true" ]]; then
  log_info "Skipping Ollama install (--skip-ollama flag set)"
else
  step "Check Ollama install"
  if command -v ollama &>/dev/null; then
    OLLAMA_VERSION="$(ollama --version 2>/dev/null | head -1 || echo 'unknown')"
    log_ok "Ollama already installed: $OLLAMA_VERSION"
  else
    log_info "Ollama not found — installing via official install script ..."
    if command -v curl &>/dev/null; then
      curl -fsSL https://ollama.com/install.sh | sh 2>&1 | tee -a "$LOG_FILE"
      log_ok "Ollama installed"
    else
      log_error "curl not found — cannot install Ollama automatically."
      log_error "Install curl first: sudo apt-get install curl"
      exit 1
    fi
  fi
fi

###############################################################################
# 7. OLLAMA SERVICE
###############################################################################
step "Start/verify Ollama service"

ollama_is_running() {
  curl -sf "$OLLAMA_HOST/api/tags" >/dev/null 2>&1
}

if ollama_is_running; then
  log_ok "Ollama server is already running at $OLLAMA_HOST"
else
  log_info "Ollama not responding — attempting to start ..."

  # Try systemd first
  if systemctl is-active --quiet ollama 2>/dev/null; then
    log_ok "Ollama systemd service is active"
  elif systemctl list-units --type=service 2>/dev/null | grep -q ollama; then
    log_info "Starting ollama via systemctl ..."
    systemctl start ollama 2>&1 | tee -a "$LOG_FILE" || true
    sleep 3
  else
    # Start in background
    log_info "Starting ollama serve in background ..."
    nohup ollama serve >>"$REPO_ROOT/logs/ollama.log" 2>&1 &
    OLLAMA_PID=$!
    log_info "ollama serve started (PID $OLLAMA_PID)"
    sleep 5
  fi

  # Verify
  WAIT=0
  until ollama_is_running || [[ $WAIT -ge 30 ]]; do
    sleep 2
    WAIT=$((WAIT + 2))
    log_info "Waiting for Ollama to be ready... (${WAIT}s)"
  done

  if ollama_is_running; then
    log_ok "Ollama server is ready"
  else
    log_warn "Ollama server did not respond within 30s — continuing anyway"
    log_warn "You may need to run: ollama serve"
  fi
fi

###############################################################################
# 8. MODEL PULL
###############################################################################
section "6. Model"
step "Pull/verify model"

# Read model from settings.json or override via flag
if [[ -n "$CUSTOM_MODEL" ]]; then
  MODEL="$CUSTOM_MODEL"
elif command -v python3 &>/dev/null || [[ -x "$VENV_PYTHON" ]]; then
  MODEL="$(${VENV_PYTHON:-python3} -c "
import json, sys
try:
    with open('$SETTINGS_FILE') as f:
        print(json.load(f)['ollama']['model'])
except Exception as e:
    print('qwen2.5:1.5b')
" 2>/dev/null || echo 'qwen2.5:1.5b')"
else
  MODEL="qwen2.5:1.5b"
fi

log_info "Target model: $MODEL"

if [[ "$SKIP_MODEL_PULL" == "true" ]]; then
  log_info "Skipping model pull (--skip-model-pull flag set)"
elif ollama_is_running; then
  # Check if already pulled
  if ollama list 2>/dev/null | grep -q "^${MODEL%:*}"; then
    log_ok "Model $MODEL already available"
  else
    log_info "Pulling model $MODEL (this may take a few minutes) ..."
    ollama pull "$MODEL" 2>&1 | tee -a "$LOG_FILE"
    log_ok "Model $MODEL pulled successfully"
  fi
else
  log_warn "Ollama not running — skipping model pull. Run: ollama pull $MODEL"
fi

###############################################################################
# 9. GPU DETECTION
###############################################################################
section "7. GPU Detection"
step "Detect GPU"

GPU_DETECTED=false
GPU_INFO="{}"

if command -v nvidia-smi &>/dev/null; then
  NVIDIA_OUT="$(nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader 2>/dev/null | head -3 || true)"
  if [[ -n "$NVIDIA_OUT" ]]; then
    GPU_DETECTED=true
    log_ok "NVIDIA GPU detected:"
    while IFS= read -r line; do log_info "  $line"; done <<< "$NVIDIA_OUT"
    NVIDIA_FIRST="$(echo "$NVIDIA_OUT" | head -1 | sed 's/"/'"'"'/g')"
    GPU_INFO="{\"vendor\": \"nvidia\", \"info\": \"$NVIDIA_FIRST\"}"
  fi
fi

if [[ "$GPU_DETECTED" == "false" ]] && [[ -e /dev/kfd ]]; then
  log_ok "AMD GPU detected (ROCm kernel driver found at /dev/kfd)"
  GPU_DETECTED=true
  GPU_INFO="{\"vendor\": \"amd\", \"info\": \"ROCm kernel driver present\"}"
  if command -v rocm-smi &>/dev/null; then
    log_info "rocm-smi available"
  fi
fi

if [[ "$GPU_DETECTED" == "false" ]]; then
  log_info "No GPU detected (CPU-only mode — this is fine)"
fi

###############################################################################
# 10. STARTUP DIAGNOSTICS
###############################################################################
section "8. Startup Diagnostics"
step "Run startup diagnostics"

DIAG_SCRIPT="$REPO_ROOT/tools/startup_diagnostics.py"
if [[ -f "$DIAG_SCRIPT" ]]; then
  log_info "Running startup_diagnostics.py ..."
  "$VENV_PYTHON" "$DIAG_SCRIPT" 2>&1 | tee -a "$LOG_FILE" "$REPO_ROOT/logs/diagnostics.log"
  log_ok "Startup diagnostics complete"
else
  log_warn "startup_diagnostics.py not found — skipping"
fi

###############################################################################
# 11. WRITE STATE FILE
###############################################################################
section "9. State"
step "Write system_state.json"

BOOTSTRAP_TIME="$(date -Iseconds)"
PY_VER="$("$VENV_PYTHON" --version 2>&1 | awk '{print $2}')"
OS_INFO="{\"os\": \"Linux\", \"distro\": \"$(echo "$DISTRO" | tr '"' "'")\", \"arch\": \"$ARCH\", \"hostname\": \"$HOSTNAME_VAL\"}"

cat > "$STATE_FILE" <<STATE_EOF
{
  "last_bootstrap_time": "$BOOTSTRAP_TIME",
  "os_info": $OS_INFO,
  "python_version": "$PY_VER",
  "ollama_installed": $(command -v ollama &>/dev/null && echo true || echo false),
  "ollama_running": $(ollama_is_running && echo true || echo false),
  "ollama_model": "$MODEL",
  "gpu_detected": $GPU_DETECTED,
  "gpu_info": $GPU_INFO,
  "last_diagnostic_status": "bootstrap_complete",
  "last_diagnostic_time": "$BOOTSTRAP_TIME",
  "latest_known_issue": null,
  "current_workload_status": "unknown",
  "last_repair_packet_path": null
}
STATE_EOF

log_ok "State file written: $STATE_FILE"

###############################################################################
# 12. UPDATE HANDOFF
###############################################################################
step "Update handoff.md"

cat > "$HANDOFF_FILE" <<HANDOFF_EOF
# GPU Debug Sidecar — Handoff

_Last updated: $BOOTSTRAP_TIME_

## What This Machine Is Doing

GPU Debug Sidecar bootstrapped. Ollama is configured to use model \`$MODEL\`.

## What Was Last Attempted

Bootstrap script completed on $BOOTSTRAP_TIME.

## What Succeeded

- OS check: Linux / $DISTRO
- Python: $PY_VER
- Ollama: $(command -v ollama &>/dev/null && echo "installed" || echo "not installed")
- Model: $MODEL
- GPU detected: $GPU_DETECTED

## What Failed

Run \`python helper.py\` then \`/system\` or \`/ollama\` to check for issues.

## What Claude Code Should Know

- Repo is at: $REPO_ROOT
- Bootstrap log: $LOG_FILE
- Settings: $SETTINGS_FILE
- Venv: $VENV_DIR

## Next Recommended Test

\`\`\`bash
source .venv/bin/activate
python helper.py
\`\`\`

Then try: \`/system\`, \`/ollama\`, \`/logs\`, \`/repair\`
HANDOFF_EOF

log_ok "Handoff file updated: $HANDOFF_FILE"

###############################################################################
# DONE
###############################################################################
section "Bootstrap Complete"
echo ""
echo "  GPU Debug Sidecar bootstrap complete."
echo ""
echo "  Next:"
echo "  1. Activate venv:    source .venv/bin/activate"
echo "  2. Run helper:       python helper.py"
echo "  3. Try:              /system"
echo "  4. Try:              /ollama"
echo "  5. Try fake workload test"
echo "  6. If anything fails, run:  /repair"
echo ""
echo "  Logs:   $LOG_FILE"
echo "  State:  $STATE_FILE"
echo "  Handoff: $HANDOFF_FILE"
echo ""
