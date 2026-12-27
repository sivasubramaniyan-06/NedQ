# Level 2 synthetic evaluation

4 synthetic cases in the development split; no model training

Mode: deterministic local diagnostic; in-process synthetic telemetry. No language model was invoked.

## Measurements

| Metric | Value |
| --- | --- |
| detection_accuracy | 1.0 |
| precision | 1.0 |
| recall | 1.0 |
| false_positive_rate | 0.0 |
| mechanism_accuracy | 0.75 |
| citation_validity | 1.0 |
| structural_unsupported_claim_rate | 0.0 |
| correct_abstention_rate | 1.0 |
| remediation_relevance_on_supported_categories | 0.6667 |
| simulation_correctness | 1.0 |
| critic_invalid_proposal_rejection_rate | 1.0 |
| invalid_approval_acceptances | 0 |
| approval_policy_checks | 12 |
| latency_ms_mean | 1.19 |
| latency_ms_p95 | 1.49 |
| tool_calls_total | 30 |
| tool_calls_mean | 7.5 |
| model_calls | 0 |
| model_tokens | 0 |
| provider_failure_rate | null |
| provider_unavailable_fixture_blocked | null |
| same_scope_conflict_review | {"blocked": true, "states": ["contradicted", "contradicted"]} |

## Detection counts

{"tp": 3, "tn": 1, "fp": 0, "fn": 0}

## Measurement counts

{"mechanism_correct": 3, "mechanism_cases": 4, "valid_citations": 8, "citations": 8, "structurally_supported_claims": 11, "claims": 11, "correct_abstentions": 1, "abstention_cases": 1, "relevant_options": 2, "supported_category_cases": 3, "correct_simulations": 4, "simulation_cases": 4, "invalid_critic_blocked": 4}

## Cases

| Case | Detected | Expected | Reported | Status |
| --- | --- | --- | --- | --- |
| dev-filter | True | filter | filter | completed |
| dev-duplicate | True | duplicate | abstain | insufficient_evidence |
| dev-schema | True | schema | schema | completed |
| dev-healthy | False | abstain | abstain | insufficient_evidence |

## Limitations

- Detection measures current_signals, not autonomous rolling-baseline monitoring.
- Mechanism accuracy uses fixed text classification; aggregate symptoms may not establish causation.
- Citation checks verify membership only; claim semantics require human review.
- Remediation relevance uses fixed option IDs for filter, schema, type, duplicate and freshness cases.
- Simulation uses fixture snapshots and independently computed identity counts.
- Provider outage is injected; no live model or network was used. Provider failure rate is unmeasured.
- All connector operations are patched in memory; no monitored writes are available. Approval decisions use temporary in-memory SQLite.
