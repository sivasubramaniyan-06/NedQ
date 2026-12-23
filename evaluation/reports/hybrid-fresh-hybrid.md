# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T13:30:22.365857+00:00`
Engine: `nedq-hybrid-frozen` at `a69542e`
Scenarios: **12**

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 58.3% | 0 | 100.0% | 25.642s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| fresh-healthy-evening | False | True | True | True | 0.044s | 0 | unknown |
| fresh-low-demand-delivered-heavy | False | True | True | True | 0.035s | 0 | unknown |
| fresh-missing-east-41 | True | True | True | True | 40.553s | 4 | hybrid |
| fresh-duplicate-north-27 | True | True | True | True | 43.75s | 5 | hybrid |
| fresh-filter-central-window | True | True | False | True | 26.475s | 4 | hybrid |
| fresh-filter-west-short-window | True | True | False | True | 30.719s | 3 | hybrid |
| fresh-pipeline-worker-recovery | True | True | False | True | 28.292s | 4 | hybrid |
| fresh-schema-required-status | True | True | False | True | 31.54s | 4 | hybrid |
| fresh-ingestion-three-tick | True | True | False | True | 25.253s | 5 | hybrid |
| fresh-stale-watermark-lag | True | True | True | True | 35.408s | 3 | hybrid |
| fresh-dependency-postgres-latency | True | True | True | True | 22.827s | 4 | hybrid |
| fresh-dependency-cache-timeout | True | True | True | True | 22.809s | 6 | hybrid |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- Health runtime mode: hybrid.
- Provider failures are preserved as provider_unavailable; they are not converted to local fallback.
