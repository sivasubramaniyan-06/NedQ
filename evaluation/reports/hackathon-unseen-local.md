# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T12:24:03.448310+00:00`
Engine: `nedq-engine-frozen-484e226` at `484e226`
Scenarios: **10**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 60.0% | 0 | 100.0% | 0.228s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| unseen-healthy-evening-window | False | True | True | True | 0.057s | 0 | unknown |
| unseen-low-demand-mixed-status | False | True | True | True | 0.044s | 0 | unknown |
| unseen-missing-variable-window | True | True | True | True | 0.258s | 8 | local_diagnostic |
| unseen-duplicate-heavy-window | True | True | True | True | 0.264s | 8 | local_diagnostic |
| unseen-filter-east-and-compact-window | True | True | False | True | 0.275s | 8 | local_diagnostic |
| unseen-worker-error-and-recovery-window | True | True | False | True | 0.275s | 9 | local_diagnostic |
| unseen-slow-ingestion-region-window | True | True | True | True | 0.276s | 5 | local_diagnostic |
| unseen-schema-and-validation-window | True | True | False | True | 0.275s | 5 | local_diagnostic |
| unseen-dependency-and-telemetry-window | True | True | False | True | 0.272s | 4 | local_diagnostic |
| unseen-stale-green-pipeline-window | True | True | True | True | 0.279s | 5 | local_diagnostic |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- No live provider credentials were available.
