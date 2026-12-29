# Hardcoding and result-integrity audit

## Scope and conclusion

This review focused on diagnosis inputs, challenge truth separation, evaluation labels, simulation, advisory planning, dashboard progress, and the recorded 2.1 evaluation. It is a source-and-test audit, not a security certification or an external clinical/operational validation.

**Conclusion:** No path was found that selects the diagnosis directly from a challenge fault name, scenario ID, expected label, or hidden answer. The deterministic engine does contain fixed evidence-pattern rules and reusable diagnosis text. These are rule-based heuristics, not generated model reasoning, and their outputs must not be presented as independent AI conclusions.

## Evidence boundaries

- The blind judge retains the generated truth in its own `Session` object. Its challenge request sends NEDQ a neutral signal or a signal ID; it does not include the truth, seed, fault label, or expected score. The judge stores observations separately for the synthetic reference platform and validates that the new observation window loaded before it starts an investigation. See [`judge.py`](../../reference-platform/reference_platform/judge.py) and [`challenges.py`](../../reference-platform/reference_platform/challenges.py).
- The freeze route reads the completed NEDQ investigation and approval package, captures an immutable answer, and only then permits reveal/report. The separate controller reveal endpoint requires its controller credential and explicit confirmation. This is a local demo separation, not protection from a host administrator or a compromised reference process.
- The advanced evaluator keeps `expected` labels in its harness. It invokes the runtime with retrieved public telemetry and a neutral detected/manual signal; only after the runtime and safety probes complete does it compare the diagnosis to the expected category. Each case uses an isolated temporary SQLite database and memory is disabled. See [`advanced_evaluate.py`](../../evaluation/runner/advanced_evaluate.py) and [`advanced_cases.py`](../../evaluation/runner/advanced_cases.py).
- The reference challenge generator necessarily knows the selected fault while constructing synthetic telemetry. That generator/controller is outside the NEDQ investigation request boundary. The controller's truth-bearing status and reveal endpoints are not investigation tools.

## Deterministic mechanisms are not answer tables

- `local_diagnostic` applies fixed checks to returned reconciliation, logs, schema, freshness, data-quality and service-health evidence. It does not use evaluation labels. For example, a filter diagnosis requires a matching structured log and a sufficiently large reconciliation loss; count mismatch alone is not enough to establish the filter mechanism. Other fixed rules can classify a returned schema mismatch, duplicate/missing identities, stale analytics or service degradation. See [`engine.py`](../../backend/app/agent/engine.py).
- These rules can miss multiple concurrent causes: the held-out run missed the second issue in both simultaneous-service cases. A missing/duplicate count may describe an observed mechanism or symptom, but does not establish who changed code or why. `MEDIUM`/`HIGH` bands are heuristic labels, not calibrated probabilities.
- Semantic Integrity uses versioned business rules and compares values from complete, time-aligned retrieved snapshots. The logistics contract is a synthetic demonstration contract, not a universal rule set. It is legitimate for a deterministic checker to flag known field/value violations; it must not be described as model reasoning.
- The Digital Twin uses a fixed, typed operation registry and parameterized DuckDB queries in an ephemeral in-memory database. It accepts bounded snapshots and registered operations, not model-generated SQL, file paths or commands. Simulations do not modify the monitored platform. See [`twin.py`](../../backend/app/simulation/twin.py).
- The planner maps supported diagnosis/evidence patterns to fixed advisory options. It requires evidence IDs returned for the current investigation; it does not execute model instructions against a target. A generated recommendation is still an advisory, not an approved or performed repair. See [`planner.py`](../../backend/app/approval/planner.py).
- Dashboard execution indicators derive from persisted investigation state, events, evidence and usage fields. The running diagnosis view uses status-based progress text rather than a fabricated percent-complete estimate. `MODEL STEPS` is an internal workflow counter; provider HTTP requests are separate measurements. See [`App.tsx`](../../frontend/src/App.tsx).

## 95.83% result: exact meaning

The recorded [`advanced-held-out.json`](../../evaluation/reports/advanced-held-out.json) contains **68 cases**: 56 incident windows and 12 controls. The local deterministic evaluation made **0 model calls and used 0 model tokens**. Detection was 68/68; mechanism-set accuracy was 66/68 (97.06%) including correct abstentions, and **46/48 (95.83%)** on cases not expected to abstain. The 20 expected abstentions were correct. Both mechanism misses were simultaneous service problems where the engine identified the higher-priority issue but missed the concurrent HTTP 429 issue.

The score is produced by fixed evaluator rules comparing exact predicted/expected category sets, evidence-reference membership/scope checks, and separate simulation comparisons. It is not a human adjudication of causal correctness. Held-out seeds are checked for uniqueness across the recorded splits and cases use new parameter draws, but scenario families and synthetic assumptions are shared across splits; the same engine is evaluated, no external evaluator administers the test, and no claim of production generalization follows. See [`EVALUATION_RESULTS.md`](../upgrade-2.1/EVALUATION_RESULTS.md) for the fuller scoring and failure breakdown.

The focused 75-test run selects tests already contained in the backend/reference test directories used by the 158-test integrated suite. It overlaps the full suite and is not an additional independent set of 75 tests.

## Configuration and residual findings

- The provider-control changes add a loopback/origin-bound administrator session, server-side credentials, configuration-bound verification state, model discovery, explicit synthetic inference tests, filtered recorded usage, and bounded in-process policy changes. The browser receives no provider API key. No test establishes live inference merely by showing a provider as configured or connected.
- The local reference controller has a documented demo-only fallback credential in source/sample configuration. It is not a provider key, and NEDQ does not use it as an investigation credential. Keep the reference controller loopback-only and replace the sample value before exposing the controller beyond the local host.
- Provider activation and policy updates are process-memory-only. Cloud access and credentials remain controlled by backend environment configuration. The new API/UI routes were not live-verified against the already-running backend; restart that process before relying on the new control center.
- Existing historical data can lack token, failure, or embedding-call measurements. The usage API returns unavailable values rather than inventing zeros for missing measurements.

## Audit checks

The focused regressions cover counterfactual evidence changes, irrelevant signal labels, varying affected counts, abstention, actual provider request accounting, administrator origin/session controls, verification expiry/configuration binding, provider/model usage filtering, and unavailable legacy measurements. See [`test_audit_counterfactuals.py`](../../backend/tests/test_audit_counterfactuals.py), [`test_provider_control.py`](../../backend/tests/test_provider_control.py), and the budget tests in [`test_intelligence.py`](../../backend/tests/test_intelligence.py).
