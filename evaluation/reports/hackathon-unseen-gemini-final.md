# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T12:47:49.867790+00:00`
Engine: `nedq-engine-frozen-gemini-ready` at `c2e34c7`
Scenarios: **10**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 30.0% | 0 | 40.0% | 10.385s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| unseen-healthy-evening-window | False | True | True | True | 0.033s | 0 | unknown |
| unseen-low-demand-mixed-status | False | True | True | True | 0.032s | 0 | unknown |
| unseen-missing-variable-window | True | True | False | False | 7.182s | 2 | provider_unavailable |
| unseen-duplicate-heavy-window | True | True | True | True | 22.415s | 4 | live_ai |
| unseen-filter-east-and-compact-window | True | True | False | True | 30.548s | 5 | live_ai |
| unseen-worker-error-and-recovery-window | True | True | False | False | 34.22s | 5 | provider_unavailable |
| unseen-slow-ingestion-region-window | True | True | False | False | 4.941s | 2 | provider_unavailable |
| unseen-schema-and-validation-window | True | True | False | False | 1.493s | 2 | provider_unavailable |
| unseen-dependency-and-telemetry-window | True | True | False | False | 1.494s | 2 | provider_unavailable |
| unseen-stale-green-pipeline-window | True | True | False | False | 1.495s | 2 | provider_unavailable |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- Health runtime mode: live_ai.
- Provider failures are preserved as provider_unavailable; they are not converted to local fallback.
