# Evaluation

Run the isolated reference platform and NEDQ, then execute:

```sh
./scripts/evaluate
```

The runner reads expected outcomes from `evaluation/scenarios/level1-smoke.json`, which is available only to the harness. It sends faults through the separate reference controller, observes ordinary NEDQ signals, starts investigations, validates that cited evidence IDs were retrieved, and resets the reference data in a `finally` block. NEDQ is not configured with controller access or ground truth.

The most recent executed run is stored as machine-readable JSON in `evaluation/reports/latest.json`. Its current result is three scenarios in local diagnostic mode: healthy baseline, pipeline failure, and duplicate-record reconciliation. Read the sample count and limitations in the report. This small smoke run is not a held-out benchmark, and its confidence values are not calibrated.

The runner supports `NEDQ_API_URL`, `REFERENCE_CONTROL_URL`, and `REFERENCE_CONTROL_TOKEN` environment variables. Keep the controller token private and separate from NEDQ's read-only source token.
