# Progress

Repository started empty. Tooling detected: Python 3.15.2, Node 26.15.0, npm 11.21.3, Docker 29.10.1, Docker Compose v5.8.1. The working slice now contains a FastAPI backend, SQLite-backed isolated synthetic platform, separate control process, dashboard, contracts, and run/docs artifacts.

## Latest Docker verification (2026-12-23)

Docker Desktop was available. Built and started the reference platform, backend, and frontend with Compose on loopback ports 8102, 8001, and 5180; the separate fault controller is exposed on 8103. Existing host listeners and unrelated containers were not stopped. All three containers reached healthy status, the frontend API proxy worked, and the backend connected to reference telemetry.

Ran the synthetic `missing_records` fault with `local_diagnostic` and autonomous monitoring. NEDQ opened investigation `inv-c213ffae`, completed an 8-tool investigation, and cited two IDs from its returned evidence; after clearing the fault, reconciliation matched and active signals cleared. No hosted LLM was invoked.

The backend's named volume retained the completed investigation across a backend-container restart. The reference database volume remained mounted and healthy, but the simulator resets/reseeds its synthetic fixture at process startup (reported record count 136 before restart, 80 after); this is documented and is not described as durable fixture persistence. Both services reconnected and passed health checks after restart.

`./scripts/test` passes 61 tests, Ruff, ESLint, TypeScript, and the production build. Compose configuration validation passed. The Compose stack remains running. See `TEST_REPORT.md` for observed results and `QUICKSTART.md` for startup/shutdown commands.

Earlier local-process verification on 2026-12-23 covered the reference platform, NEDQ backend, and frontend. Automated checks at that point passed: 54 tests, Ruff, ESLint, TypeScript, and the production frontend build.

A real HTTP blind evaluation executed 15 scenarios: 12 training and 3 held-out, all in deterministic `local_diagnostic` mode. Training incident-detection accuracy was 100% (11/11 scoreable cases), failure-domain match was 87.5%, citation validity was 100%, and source shape was 100%. Held-out incident-detection accuracy was 100% (3/3), failure-domain match was 66.7%, citation validity was 100%, and source shape was 100%. Text phrase coverage and tool coverage are heuristics, not evidence of semantic root-cause truth; see `evaluation/reports/latest.json`.

Gemini `gemini-3.5-flash-lite` was live-validated and used in the saved Gemini/hybrid evaluation runs. OpenAI and Ollama live execution remain unverified. SwiftShip interoperability remains unverified because no authorised external SwiftShip endpoint was connected.

An independent 8-scenario frozen-engine suite was executed on 2026-12-23. The frozen baseline at `484e226` measured 100% detection accuracy, 50% mechanism accuracy, zero false positives, 75% evidence validity, and 0.214-second mean latency. Targeted fixes discovered by that run improved the rerun to 100% detection, 62.5% mechanism accuracy, zero false positives, 100% evidence validity, and 0.219-second mean latency. These are finite local synthetic results, not production generalization estimates.

The live autonomous monitor opened multiple investigations for a live `failed_pipeline` signal and cleared active state after reset. Chromium frontend rendering passed. Gemini `gemini-3.5-flash-lite` was live-validated and used in the final unseen suite; it was not fully reliable across provider calls. SwiftShip interoperability remains unverified.

The frozen hybrid architecture (`a69542e`) was evaluated against one fresh 12-case suite. Local mode: 100% detection, 50% root-cause accuracy, 100% evidence validity, 0.231s mean latency. Gemini mode: 100% detection, 33.3% root-cause accuracy, 58.3% evidence validity, 18.953s mean latency, 381,859 input and 18,858 output tokens. Five incident investigations were provider-unavailable. Hybrid mode: 100% detection, 58.3% root-cause accuracy, 100% evidence validity, 25.642s mean latency, 415,659 input and 26,028 output tokens. One investigation persisted explicit degraded fallback. These values are finite synthetic observations, not production generalization estimates.

The frontend now exposes saved evaluation reports and real reference-platform data quality through backend APIs. The local SwiftShip contract parses as OpenAPI 3.1.0 with 16 paths, and 13 core inventory/telemetry routes were live-checked against the local reference platform. External SwiftShip interoperability remains unverified because no authorized external endpoint is configured.

## Level 1 submission documentation audit (2026-12-24)

Updated README, design summary, test report, limitations, release audit, and usage declaration from the saved 12-scenario comparison and verified Docker results. Added a Level 1 checklist. Design summary is 631 words and targets the four-page limit; final pagination still needs confirmation in the official template.

Restarted the existing Compose services explicitly in local diagnostic mode to verify persisted investigation `inv-c213ffae`: investigation/events/evidence/diagnosis routes all returned HTTP 200; 29 events and 8 evidence records were accessible, and both supporting citations resolved. Common credential-pattern scan found no matches. No model calls were made. Services remain available on loopback ports 5180, 8001, 8102, and 8103.

## Submission trace and advisory sample (2026-12-24)

Exported actual sanitized API responses for `inv-c213ffae` to `docs/submission/investigation-trace-inv-c213ffae.json` and a human-readable trace. The export contains 8 tool actions, 3 hypotheses, 29 events, 8 evidence records, and the diagnosis (medium confidence band; numeric score unavailable). Its evidence snapshots include both 2-missing windowed results and a 31-missing unwindowed observation, which are disclosed as non-comparable rather than collapsed into a fabricated count.

Added a static sample advisory approval package in JSON and Markdown, cited to returned evidence. It labels approval pending, identifies unresolved mechanism/count uncertainty, and has no execution path; no remediation was performed. README links these artifacts. No Gemini/API quota was used for export or documentation.
## Level 2 development

The Level 2 branch extends the read-only investigation engine with shared specialist state, deterministic evidence review, an isolated DuckDB digital twin, impact analysis, a critic and versioned human advisory decisions. The new workspace pages display recorded state and allow advisory export. The controller remains separate from the investigation registry.

Baseline, 2.1 feature, synthetic evaluation and live native audits are complete. The integrated suite passed 158 tests plus Ruff, lint, typecheck and build; Playwright passed 18 browser tests. Five blind judge workflows, two abstention workflows, incident memory evaluation and the isolated DuckDB twin passed. Held-out detection and mechanism classification each reached 95.83%, with 100% citation validity and all 6 abstention cases correct. Gemini reached the provider but returned HTTP 403 on 3 live smoke attempts, so live model inference remains unverified. See [TEST_RESULTS.md](TEST_RESULTS.md), [EVALUATION_REPORT.md](EVALUATION_REPORT.md) and [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for details.

## AI Provider & Usage Control Center completion (2026-12-29)

Completed and verified the AI Provider & Usage Control Center, hardcoding audit, and test integration:
- Fixed `test_model_budget_reserves_provider_retry_attempts` case-insensitive regex match in `backend/tests/test_intelligence.py`.
- Added `"PUT"` to CORS `allow_methods` in `backend/app/main.py` for `/api/v1/provider-control/policies`, and forwarded `NEDQ_ADMIN_PASSWORD`, `NEDQ_MAX_PROVIDER_REQUESTS`, and `NEDQ_CLOUD_INFERENCE_ENABLED` in `docker-compose.yml`.
- Updated Playwright usage-page assertions in `frontend/e2e/app.spec.ts` and `frontend/e2e/dashboard.spec.ts` for the new `UsageControlCenter` heading and read-only overview.
- Rebuilt and started the Docker Compose stack (`nedq-frontend-1` on `5173`, `nedq-backend-1` on `8000`, `nedq-reference-platform-1` on `8100`/`8101`), preserving the existing Ollama configuration (`host.docker.internal:11434`).
- Verified `./scripts/test` (168 passed, Ruff, ESLint, TypeScript, Vite build) and `npm --prefix frontend run test:e2e` (18/18 Playwright tests passed).
