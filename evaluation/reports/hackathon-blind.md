# NEDQ hackathon independent blind evaluation

Generated: `2026-12-23T11:50:37.809109+00:00`
Engine: `nedq-engine-frozen-484e226` at `484e226`
Scenarios: **8**

| Run | Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---|---:|---:|---:|---:|---:|
| Frozen baseline | 100.0% | 50.0% | 0 | 75.0% | 0.214s |
| After targeted fixes | 100.0% | 62.5% | 0 | 100.0% | 0.219s |

| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |
|---:|---:|---:|---:|---:|
| 100.0% | 62.5% | 0 | 100.0% | 0.219s |

## Scenario results

| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |
|---|---|---|---|---|---:|---:|---|
| hb-healthy-south-east | False | True | True | True | 0.054s | 0 | unknown |
| hb-low-demand-window | False | True | True | True | 0.042s | 0 | unknown |
| hb-missing-31-percent | True | True | True | True | 0.276s | 8 | local_diagnostic |
| hb-duplicate-23-percent | True | True | True | True | 0.273s | 8 | local_diagnostic |
| hb-filter-south-region | True | True | False | True | 0.276s | 8 | local_diagnostic |
| hb-failed-pipeline-check | True | True | False | True | 0.274s | 9 | local_diagnostic |
| hb-slow-ingestion-one-tick | True | True | True | True | 0.277s | 5 | local_diagnostic |
| hb-schema-status-fields | True | True | False | True | 0.279s | 5 | local_diagnostic |

## Limitations

- Finite local synthetic scenarios; no production generalization claim.
- Root-cause correctness uses mechanism terms, not expert semantic grading.
- No live provider credentials were available.
