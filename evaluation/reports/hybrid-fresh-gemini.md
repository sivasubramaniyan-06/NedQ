# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T13:19:18.188034+00:00`
Engine: `nedq-hybrid-frozen` at `a69542e`
Scenarios: **12**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 33.3% | 0 | 58.3% | 18.953s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| fresh-healthy-evening | False | True | True | True | 0.049s | 0 | unknown |
| fresh-low-demand-delivered-heavy | False | True | True | True | 0.045s | 0 | unknown |
| fresh-missing-east-41 | True | True | True | True | 36.224s | 5 | live_ai |
| fresh-duplicate-north-27 | True | True | True | True | 29.525s | 5 | live_ai |
| fresh-filter-central-window | True | True | False | True | 25.865s | 4 | live_ai |
| fresh-filter-west-short-window | True | True | False | False | 18.771s | 4 | provider_unavailable |
| fresh-pipeline-worker-recovery | True | True | False | True | 30.809s | 5 | live_ai |
| fresh-schema-required-status | True | True | False | True | 16.368s | 4 | live_ai |
| fresh-ingestion-three-tick | True | True | False | False | 7.396s | 2 | provider_unavailable |
| fresh-stale-watermark-lag | True | True | False | False | 5.161s | 2 | provider_unavailable |
| fresh-dependency-postgres-latency | True | True | False | False | 39.622s | 6 | live_ai |
| fresh-dependency-cache-timeout | True | True | False | False | 17.599s | 3 | provider_unavailable |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- Health runtime mode: live_ai.
- Provider failures are preserved as provider_unavailable; they are not converted to local fallback.
