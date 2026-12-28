# NEDQ hybrid fresh evaluation comparison

Engine: `a69542e` (`nedq-hybrid-frozen`)

| Mode | Detection | Root-cause | False positives | Evidence validity | Mean latency | Input / output tokens | Provider failure |
|---|---:|---:|---:|---:|---:|---:|---:|
| Local | 100.0% | 50.0% | 0 | 100.0% | 0.231s | 0 / 0 | 0 unavailable |
| Gemini | 100.0% | 33.3% | 0 | 58.3% | 18.953s | 381,859 / 18,858 | 5 provider-unavailable incident cases |
| Hybrid | 100.0% | 58.3% | 0 | 100.0% | 25.642s | 415,659 / 26,028 | 1 persisted degraded fallback |

## Interpretation

- Local mode is fast and preserves 100% evidence validity.
- Direct Gemini mode was unreliable: provider-unavailable outcomes were not scored as live evidence.
- Hybrid mode retained the local evidence assessment and produced the best root-cause accuracy and evidence validity in this run.
- Provider fallback and live AI results are reported separately; no provider failure was relabeled as a successful Gemini diagnosis.

## Limitations

- Finite synthetic scenarios; no production generalization claim.
- Mechanism correctness uses preserved keyword heuristics.
- Provider-unavailable and provider-degraded runs are counted separately.
- No paid service or external SwiftShip integration was used.
