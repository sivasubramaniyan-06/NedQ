# NEDQ Level 1 Gap Analysis

Audit baseline: repository at commit `0e3ce3b` (`main`), checked before this development pass. Baseline `./scripts/test` passes 9 Python tests, Ruff, ESLint, TypeScript, and frontend build. Docker Compose config validates, but the local daemon is unavailable. No code changes have been made in this pass yet.

## Verified current state

| Requirement | Current implementation | Gap / impact |
| --- | --- | --- |
| Stateful investigation | `backend/app/investigation.py` is a single async task that reads a fixed list of eight routes in sequence and then evaluates five fixed predicates. | No explicit graph/state machine, iterative planning, or adaptive paths. |
| LLM use | `backend/app/providers/openai.py` can produce one strict structured diagnosis after all evidence is collected. | No hypotheses/action/evidence tool calling, no Gemini adapter, no live request verification, and failures silently fall back to local mode rather than a visible unavailable state. |
| Tool registry | Fixed `(name, path)` list in the investigation function. | No typed per-tool schema/permission/capability registry, dynamic advertisement, validation, or duplicate-call guard. |
| Hypotheses | Five fixed checks are always generated after collection. | No evolving competing explanations, expected observations, service/time-range selection, contradiction handling, or symptom/root-cause separation. |
| Evidence | Retrieved JSON is sanitised, hashed into an ID, and evidence references are checked against the investigation's evidence list in the OpenAI adapter. | Claim-to-evidence support is not verified; local diagnosis links only by evidence kind; no source reliability/temporal consistency model or causal chain. |
| Confidence | Fixed values (`0.2`, `0.75`) and `0.62 + 0.08 * finding_count`. | Not based on relevance, independence, reliability, contradiction, or alternatives; cannot be treated as calibrated. |
| Monitoring | Signals are recomputed when API endpoints are requested; UI refreshes periodically. | No backend polling worker, rolling baseline, incident deduplication, recovery tracking, or autonomous investigation mode. |
| Data correctness | Reference API exposes reconciliation counts, and duplicate-record detection is exercised. | No successful-but-incorrect transformation scenario, equivalent eligibility/time-window comparison, source/processed identifier analysis, or schema/deployment causal investigation. |
| Evaluation | Three scenarios (healthy, failed pipeline, duplicate records) with root-cause substring checks. | No held-out set, varied/combined failures, semantic mechanism assessment, false-alarm diversity, causal-chain scoring, or separately recorded mode cohorts. |
| Connectors | One configured HTTP base URL with a bearer token and fixed route paths. | No capability discovery, configurable target store/endpoint mapping, provider health validation, database/commit connector, or partial-capability UI. |
| Persistence | SQLite snapshots investigation dictionaries. | Running jobs live only in memory; restart recovery/migrations and PostgreSQL adapter are absent. Hypothesis/evidence/events are embedded rather than independently queryable. |
| Frontend | Responsive dashboard with polling, investigation/evidence pages, custom dependency display. | No SSE consumption, model/provider unavailable state, evaluation page, configured-system validation workflow, or evidence-linked causal chain. No Playwright suite. |
| Safety | GET-only fixed connector, no redirect following, evidence redaction for bearer/token/password/email patterns, separate reference controller process. | No model-call tool executor to permission-check yet; endpoint allowlist is route-prefix based, personal-data masking is narrow, no automated write-attempt/destination security suite. |
| SwiftShip | Integration contract and OpenAPI document exist. | No live SwiftShip implementation or contract conformance run. |
| Startup | Compose files and health checks are present and configuration validates. | Full `docker compose up --build` was not run because Docker daemon is unavailable in this environment. |

## Implementation order

1. Define a typed investigation state, capability-aware read-only tool registry, evidence records, provider protocol, and lifecycle interface.
2. Add an adaptive bounded workflow with competing hypotheses, evidence verification, explicit provider-unavailable state, and causal/uncertainty reporting.
3. Expand safe telemetry and reference scenarios for silent data failure and unavailable/conflicting evidence.
4. Add autonomous backend monitoring and deduplication without removing manual investigation.
5. Add a held-out evaluation harness and provider/connector safety tests.
6. Upgrade the existing UI to consume real workflow events and provider state; keep local diagnostic and live AI distinctly labelled.
7. Re-run tests and document only verified results. Full Docker and real-provider checks remain environment-dependent.
