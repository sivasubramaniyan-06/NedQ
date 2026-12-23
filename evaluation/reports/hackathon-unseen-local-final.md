# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T12:44:13.035278+00:00`
Engine: `nedq-engine-frozen-gemini-ready` at `c2e34c7`
Scenarios: **10**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 60.0% | 0 | 100.0% | 0.217s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| unseen-healthy-evening-window | False | True | True | True | 0.033s | 0 | unknown |
| unseen-low-demand-mixed-status | False | True | True | True | 0.039s | 0 | unknown |
| unseen-missing-variable-window | True | True | True | True | 0.261s | 8 | local_diagnostic |
| unseen-duplicate-heavy-window | True | True | True | True | 0.27s | 5 | local_diagnostic |
| unseen-filter-east-and-compact-window | True | True | False | True | 0.261s | 8 | local_diagnostic |
| unseen-worker-error-and-recovery-window | True | True | False | True | 0.26s | 9 | local_diagnostic |
| unseen-slow-ingestion-region-window | True | True | True | True | 0.256s | 5 | local_diagnostic |
| unseen-schema-and-validation-window | True | True | False | True | 0.258s | 5 | local_diagnostic |
| unseen-dependency-and-telemetry-window | True | True | False | True | 0.259s | 4 | local_diagnostic |
| unseen-stale-green-pipeline-window | True | True | True | True | 0.275s | 5 | local_diagnostic |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- Health runtime mode: local_diagnostic.
