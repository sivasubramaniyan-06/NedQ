# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T12:53:36.378018+00:00`
Engine: `nedq-engine-frozen-gemini-ready` at `1c76508`
Scenarios: **10**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 40.0% | 0 | 30.0% | 6.848s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| unseen-healthy-evening-window | False | True | True | True | 0.037s | 0 | unknown |
| unseen-low-demand-mixed-status | False | True | True | True | 0.043s | 0 | unknown |
| unseen-missing-variable-window | True | True | True | True | 20.612s | 4 | live_ai |
| unseen-duplicate-heavy-window | True | True | True | False | 26.684s | 6 | live_ai |
| unseen-filter-east-and-compact-window | True | True | False | False | 14.294s | 4 | provider_unavailable |
| unseen-worker-error-and-recovery-window | True | True | False | False | 1.287s | 2 | provider_unavailable |
| unseen-slow-ingestion-region-window | True | True | False | False | 1.268s | 2 | provider_unavailable |
| unseen-schema-and-validation-window | True | True | False | False | 1.284s | 2 | provider_unavailable |
| unseen-dependency-and-telemetry-window | True | True | False | False | 1.276s | 2 | provider_unavailable |
| unseen-stale-green-pipeline-window | True | True | False | False | 1.693s | 2 | provider_unavailable |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- Health runtime mode: live_ai.
- Provider failures are preserved as provider_unavailable; they are not converted to local fallback.
