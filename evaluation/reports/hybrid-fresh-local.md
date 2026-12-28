# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T13:15:08.347014+00:00`
Engine: `nedq-hybrid-frozen` at `a69542e`
Scenarios: **12**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 50.0% | 0 | 100.0% | 0.231s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| fresh-healthy-evening | False | True | True | True | 0.055s | 0 | unknown |
| fresh-low-demand-delivered-heavy | False | True | True | True | 0.04s | 0 | unknown |
| fresh-missing-east-41 | True | True | True | True | 0.27s | 8 | local_diagnostic |
| fresh-duplicate-north-27 | True | True | True | True | 0.264s | 5 | local_diagnostic |
| fresh-filter-central-window | True | True | False | True | 0.264s | 8 | local_diagnostic |
| fresh-filter-west-short-window | True | True | False | True | 0.277s | 8 | local_diagnostic |
| fresh-pipeline-worker-recovery | True | True | False | True | 0.27s | 9 | local_diagnostic |
| fresh-schema-required-status | True | True | False | True | 0.277s | 9 | local_diagnostic |
| fresh-ingestion-three-tick | True | True | True | True | 0.254s | 5 | local_diagnostic |
| fresh-stale-watermark-lag | True | True | True | True | 0.276s | 5 | local_diagnostic |
| fresh-dependency-postgres-latency | True | True | False | True | 0.258s | 4 | local_diagnostic |
| fresh-dependency-cache-timeout | True | True | False | True | 0.268s | 4 | local_diagnostic |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- Health runtime mode: local_diagnostic.
- Provider failures are preserved as provider_unavailable; they are not converted to local fallback.
