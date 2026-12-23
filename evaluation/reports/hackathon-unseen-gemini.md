# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T12:26:22.720453+00:00`
Engine: `nedq-engine-frozen-484e226` at `484e226`
Scenarios: **10**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 20.0% | 0 | 20.0% | 0.224s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| unseen-healthy-evening-window | False | True | True | True | 0.044s | 0 | unknown |
| unseen-low-demand-mixed-status | False | True | True | True | 0.038s | 0 | unknown |
| unseen-missing-variable-window | True | True | False | False | 0.273s | 2 | provider_unavailable |
| unseen-duplicate-heavy-window | True | True | False | False | 0.262s | 2 | provider_unavailable |
| unseen-filter-east-and-compact-window | True | True | False | False | 0.272s | 2 | provider_unavailable |
| unseen-worker-error-and-recovery-window | True | True | False | False | 0.26s | 2 | provider_unavailable |
| unseen-slow-ingestion-region-window | True | True | False | False | 0.271s | 2 | provider_unavailable |
| unseen-schema-and-validation-window | True | True | False | False | 0.275s | 2 | provider_unavailable |
| unseen-dependency-and-telemetry-window | True | True | False | False | 0.273s | 2 | provider_unavailable |
| unseen-stale-green-pipeline-window | True | True | False | False | 0.276s | 2 | provider_unavailable |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- No live provider credentials were available.
