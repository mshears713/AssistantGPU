#!/usr/bin/env python3
"""Fake workload — simulates TTS batch scenarios for sidecar testing.

Usage:
    python fake_workload.py [--scenario <name>]

Scenarios: success | missing_dep | crash | empty_outputs
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

WORKLOAD_DIR = Path(__file__).resolve().parent
REPO_ROOT = WORKLOAD_DIR.parent.parent
OUTPUT_DIR = WORKLOAD_DIR / "outputs"
LOG_DIR = WORKLOAD_DIR / "logs"
STATE_FILE = WORKLOAD_DIR / "workload_state.json"
CONFIG_FILE = WORKLOAD_DIR / "fake_workload_config.json"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
ts_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
LOG_FILE = LOG_DIR / f"run_{ts_str}.log"

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("fake_workload")


# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------
def write_state(scenario: str, status: str, outputs: list[str], error: str = "") -> None:
    state = {
        "scenario": scenario,
        "status": status,
        "run_time": datetime.now(timezone.utc).isoformat(),
        "output_files": outputs,
        "error": error,
        "log_file": str(LOG_FILE),
    }
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")

    # Also update the main sidecar state
    sidecar_state_path = REPO_ROOT / "state" / "system_state.json"
    if sidecar_state_path.exists():
        try:
            with open(sidecar_state_path) as f:
                sidecar_state = json.load(f)
            sidecar_state["current_workload_status"] = f"fake_workload/{scenario}/{status}"
            if error:
                sidecar_state["latest_known_issue"] = f"fake_workload error: {error[:200]}"
            with open(sidecar_state_path, "w") as f:
                json.dump(sidecar_state, f, indent=2)
        except Exception:
            pass  # Don't fail the workload if state update fails


# ---------------------------------------------------------------------------
# Scenario: success
# ---------------------------------------------------------------------------
def scenario_success(config: dict) -> None:
    logger.info("=== Starting scenario: success ===")
    logger.info(f"Workload: {config.get('workload_name', 'unknown')}")
    inputs = config.get("inputs", [])
    outputs = []

    for item in inputs:
        item_id = item["id"]
        text = item["text"]
        logger.info(f"Processing {item_id}: '{text}'")
        time.sleep(0.2)  # simulate work

        # Write a fake audio file (just text content, not real audio)
        out_path = OUTPUT_DIR / f"{item_id}.wav"
        out_path.write_text(
            f"FAKE_WAV_CONTENT item_id={item_id} text='{text}' ts={datetime.now().isoformat()}\n",
            encoding="utf-8",
        )
        outputs.append(str(out_path))
        logger.info(f"  -> Wrote {out_path.name} ({out_path.stat().st_size} bytes)")

    logger.info(f"=== Success: {len(outputs)}/{len(inputs)} items processed ===")
    write_state("success", "completed", outputs)


# ---------------------------------------------------------------------------
# Scenario: missing_dep
# ---------------------------------------------------------------------------
def scenario_missing_dep() -> None:
    logger.info("=== Starting scenario: missing_dep ===")
    logger.info("Checking required dependencies...")
    logger.info("Attempting to import 'tts_engine' ...")

    try:
        import tts_engine  # type: ignore  # noqa: F401 — intentionally missing
        logger.info("tts_engine imported OK")
    except ImportError as e:
        logger.error(f"ImportError: {e}")
        logger.error("CRITICAL: Required dependency 'tts_engine' is not installed.")
        logger.error("Fix: pip install tts_engine  (or check requirements.txt)")
        write_state("missing_dep", "failed", [], error=str(e))
        sys.exit(1)


# ---------------------------------------------------------------------------
# Scenario: crash
# ---------------------------------------------------------------------------
def scenario_crash() -> None:
    logger.info("=== Starting scenario: crash ===")
    logger.info("Initializing CUDA device...")
    time.sleep(0.3)
    logger.info("Loading model weights from /opt/models/tts_large.pt ...")
    time.sleep(0.2)
    logger.error("RuntimeError: CUDA out of memory. Tried to allocate 2.00 GiB")
    logger.error("Traceback (most recent call last):")
    logger.error("  File 'fake_workload.py', line 42, in load_model")
    logger.error("    model = Model.from_pretrained('/opt/models/tts_large.pt')")
    logger.error("RuntimeError: CUDA error: out of memory")

    error_msg = "RuntimeError: CUDA out of memory"
    write_state("crash", "failed", [], error=error_msg)

    raise RuntimeError("CUDA out of memory — simulated crash for sidecar testing")


# ---------------------------------------------------------------------------
# Scenario: empty_outputs
# ---------------------------------------------------------------------------
def scenario_empty_outputs(config: dict) -> None:
    logger.info("=== Starting scenario: empty_outputs ===")
    logger.info("Processing items (will produce zero-byte outputs) ...")
    inputs = config.get("inputs", [])
    outputs = []

    for item in inputs:
        item_id = item["id"]
        logger.info(f"Processing {item_id} ...")
        time.sleep(0.1)

        out_path = OUTPUT_DIR / f"{item_id}_empty.wav"
        out_path.write_bytes(b"")  # zero bytes intentionally
        outputs.append(str(out_path))
        logger.warning(f"  -> WARNING: output file is 0 bytes: {out_path.name}")

    logger.warning(f"=== Completed with empty outputs: {len(outputs)} zero-byte files ===")
    write_state("empty_outputs", "completed_with_warnings", outputs,
                error=f"{len(outputs)} empty output files")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="GPU Debug Sidecar — Fake Workload")
    parser.add_argument(
        "--scenario",
        choices=["success", "missing_dep", "crash", "empty_outputs"],
        default="success",
        help="Which scenario to simulate",
    )
    args = parser.parse_args()

    config: dict = {}
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            config = json.load(f)

    logger.info(f"Fake workload starting. Scenario: {args.scenario}")
    logger.info(f"Output dir: {OUTPUT_DIR}")
    logger.info(f"Log file:   {LOG_FILE}")

    try:
        if args.scenario == "success":
            scenario_success(config)
        elif args.scenario == "missing_dep":
            scenario_missing_dep()
        elif args.scenario == "crash":
            scenario_crash()
        elif args.scenario == "empty_outputs":
            scenario_empty_outputs(config)
    except SystemExit:
        raise
    except Exception as e:
        logger.error(f"Unhandled exception: {e}", exc_info=True)
        write_state(args.scenario, "failed", [], error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
