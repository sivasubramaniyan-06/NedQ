# Level 2 synthetic evaluation

24 synthetic cases in the held_out split; no model training

Mode: deterministic local diagnostic; in-process synthetic telemetry. No language model was invoked.

## Measurements

| Metric | Value |
| --- | --- |
| detection_accuracy | 0.9583 |
| precision | 1.0 |
| recall | 0.9524 |
| false_positive_rate | 0.0 |
| mechanism_accuracy | 0.9583 |
| citation_validity | 1.0 |
| structural_unsupported_claim_rate | 0.0 |
| correct_abstention_rate | 1.0 |
| remediation_relevance_on_supported_categories | 1.0 |
| simulation_correctness | 1.0 |
| critic_invalid_proposal_rejection_rate | 1.0 |
| invalid_approval_acceptances | 0 |
| approval_policy_checks | 72 |
| latency_ms_mean | 1.61 |
| latency_ms_p95 | 2.88 |
| tool_calls_total | 187 |
| tool_calls_mean | 7.79 |
| model_calls | 0 |
| model_tokens | 0 |
| provider_failure_rate | null |
| provider_unavailable_fixture_blocked | true |
| same_scope_conflict_review | {"blocked": true, "states": ["contradicted", "contradicted"]} |

## Detection counts

{"tp": 20, "tn": 3, "fp": 0, "fn": 1}

## Measurement counts

{"mechanism_correct": 23, "mechanism_cases": 24, "valid_citations": 51, "citations": 51, "structurally_supported_claims": 80, "claims": 80, "correct_abstentions": 6, "abstention_cases": 6, "relevant_options": 11, "supported_category_cases": 11, "correct_simulations": 23, "simulation_cases": 23, "invalid_critic_blocked": 24}

## Cases

| Case | Detected | Expected | Reported | Status |
| --- | --- | --- | --- | --- |
| filter-west | True | filter | filter | completed |
| silent-loss | True | missing | missing | completed |
| field-rename | True | schema | schema | completed |
| type-mismatch | True | type | type | completed |
| duplicate-ingestion | True | duplicate | duplicate | completed |
| delayed-ingestion | True | freshness | freshness | completed |
| stale-analytics | True | freshness | freshness | completed |
| database-interruption | True | dependency | dependency | completed |
| api-dependency | True | dependency | dependency | completed |
| rate-limiting | True | dependency | dependency | completed |
| null-spike | True | null | null | completed |
| aggregation | True | aggregation | missing | completed |
| low-demand | False | abstain | abstain | insufficient_evidence |
| healthy | False | abstain | abstain | insufficient_evidence |
| insufficient-telemetry | False | abstain | abstain | insufficient_evidence |
| conflicting-observations | True | abstain | abstain | insufficient_evidence |
| simultaneous-failures | True | schema | schema | completed |
| misleading-log | False | abstain | abstain | insufficient_evidence |
| provider-unavailable | True | abstain | abstain | provider_unavailable |
| heldout-filter-east | True | filter | filter | completed |
| heldout-duplicate-small | True | duplicate | duplicate | completed |
| heldout-loss-large | True | missing | missing | completed |
| heldout-delay-long | True | freshness | freshness | completed |
| heldout-rename | True | schema | schema | completed |

## Limitations

- Detection measures current_signals, not autonomous rolling-baseline monitoring.
- Mechanism accuracy uses fixed text classification; aggregate symptoms may not establish causation.
- Citation checks verify membership only; claim semantics require human review.
- Remediation relevance uses fixed option IDs for filter, schema, type, duplicate and freshness cases.
- Simulation uses fixture snapshots and independently computed identity counts.
- Provider outage is injected; no live model or network was used. Provider failure rate is unmeasured.
- All connector operations are patched in memory; no monitored writes are available. Approval decisions use temporary in-memory SQLite.
