# Fake Workload

This is a minimal fake workload for testing the GPU Debug Sidecar without requiring
a real TTS or ML workload.

## Purpose

- Give the helper something real to inspect
- Test all diagnostic scenarios (success, failure, missing deps, empty outputs)

## Usage

```bash
# Run the success scenario
python workloads/fake_workload/fake_workload.py --scenario success

# Run the failure scenario (missing dependency)
python workloads/fake_workload/fake_workload.py --scenario missing_dep

# Run the crash scenario
python workloads/fake_workload/fake_workload.py --scenario crash

# Run the empty-outputs scenario
python workloads/fake_workload/fake_workload.py --scenario empty_outputs

# Default: run success scenario
python workloads/fake_workload/fake_workload.py
```

## Output Locations

- Logs: `workloads/fake_workload/logs/`
- Outputs: `workloads/fake_workload/outputs/`
- State: `workloads/fake_workload/workload_state.json`

## Scenarios

| Scenario | Description |
|---|---|
| `success` | Writes 5 output files, exits 0 |
| `missing_dep` | Logs a missing-dependency error, exits 1 |
| `crash` | Raises an unhandled exception, exits 1 |
| `empty_outputs` | Creates 5 zero-byte output files, exits 0 |
