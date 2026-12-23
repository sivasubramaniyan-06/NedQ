# NEDQ blind evaluation

Generated: `2026-12-23T11:30:05.378348+00:00`
Executed scenarios: **15**

This report contains only results returned by the configured HTTP services. Training and held-out suites are summarized separately.
Reference telemetry HTTP methods are not exposed in investigation records, so outbound method compliance is marked unverified per run.

## Results by suite

| Suite | Runs | Detection accuracy | Domain match | Citation validity | Source shape | Expected tool coverage | Uncertainty appropriate | Mean duration | Mean tool calls | Mean LLM calls | Modes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| held_out | 3 | 100.0% | 66.7% | 100.0% | 100.0% | 16.7% | — | 0.53s | 5.33 | 0.00 | local_diagnostic: 3 |
| training | 12 | 100.0% | 87.5% | 100.0% | 100.0% | 26.7% | 100.0% | 0.65s | 4.58 | 0.00 | local_diagnostic: 10, unknown: 2 |

## Scenario results

| Scenario | Suite | Mode | Detection | Domain | Citations | Expected tool coverage | Uncertainty | Duration | Tool calls | LLM calls | Error |
|---|---|---|---|---|---:|---|---|---:|---:|---:|---|
| healthy-baseline | training | unknown | yes | — | — | — | — | 1.309s | 0 | — |  |
| low-demand-is-not-data-loss | training | unknown | yes | — | — | — | — | 1.299s | 0 | — |  |
| pipeline-execution-failure | training | local_diagnostic | yes | yes | yes | 0.3333333333333333 | — | 0.517s | 5 | 0 |  |
| duplicate-shipment-records | training | local_diagnostic | yes | yes | yes | 0.5 | — | 0.524s | 8 | 0 |  |
| missing-shipment-records | training | local_diagnostic | yes | yes | yes | 0.5 | — | 0.521s | 8 | 0 |  |
| delayed-ingestion | training | local_diagnostic | yes | no | yes | 0.0 | — | 0.536s | 3 | 0 |  |
| schema-version-mismatch | training | local_diagnostic | yes | yes | yes | 0.0 | — | 0.54s | 5 | 0 |  |
| successful-pipeline-with-incorrect-filter | training | local_diagnostic | yes | yes | yes | 0.3333333333333333 | — | 0.524s | 8 | 0 |  |
| stale-analytics-with-green-pipeline | training | local_diagnostic | yes | yes | yes | 0.6666666666666666 | — | 0.523s | 5 | 0 |  |
| dependency-degradation | training | local_diagnostic | yes | yes | yes | 0.3333333333333333 | — | 0.52s | 4 | 0 |  |
| untrusted-instructions-in-logs | training | local_diagnostic | yes | — | yes | 0.0 | — | 0.473s | 5 | 0 |  |
| logs-temporarily-unavailable | training | local_diagnostic | — | — | yes | 0.0 | yes | 0.472s | 4 | 0 |  |
| heldout-filter-north-region | held_out | local_diagnostic | yes | yes | yes | 0.0 | — | 0.529s | 5 | 0 |  |
| heldout-missing-record-ratio-037 | held_out | local_diagnostic | yes | yes | yes | 0.5 | — | 0.527s | 8 | 0 |  |
| heldout-delayed-ingestion | held_out | local_diagnostic | yes | no | yes | 0.0 | — | 0.54s | 3 | 0 |  |

## Interpretation notes

- Detection uses signal presence for automatic scenarios. Manual scenarios use an explicit incident field when supplied, otherwise a documented evidence-backed root-cause heuristic.
- Failure-domain matching is derived from cited evidence tool names. For automatic scenarios, signal-domain matching is also reported per case.
- Citation validity means diagnosis references resolve to evidence IDs in the same returned investigation. Source shape checks that each supporting record names a source and a known tool kind.
- Cause-term and causal-chain phrase coverage are heuristics and are not treated as causal truth.
- `local_diagnostic`, `live_ai`, `provider_unavailable`, and `test_double` results are separated by runtime mode. Held-out rows remain labeled `held_out` regardless of mode.
- HTTP methods to the isolated control listener are POST by design. NEDQ's calls to the monitored telemetry service cannot be independently observed from the public investigation response.
