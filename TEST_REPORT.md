# Test Report

## Latest live verification

Run from repository root on 2026-12-23:

- `./scripts/test` — **passed**: 54 tests, Ruff, ESLint, TypeScript, and the frontend production build passed.
- `./scripts/evaluate` with the reference platform, isolated controller, and NEDQ backend running locally — **passed**: 15/15 HTTP scenarios executed and recorded.
- Training suite: 12 runs; incident-detection accuracy 100%; failure-domain match 87.5%; valid citations 100%; supporting-source shape 100%.
- Held-out suite: 3 runs; incident-detection accuracy 100%; failure-domain match 66.7%; valid citations 100%; supporting-source shape 100%.
- All investigations in the report used `local_diagnostic`; no live language-model provider was called.
- Independent frozen-engine suite: 8 scenarios; frozen baseline detection 100%, mechanism accuracy 50%, false positives 0, evidence validity 75%, mean latency 0.214s.
- Post-fix rerun: detection 100%, mechanism accuracy 62.5%, false positives 0, evidence validity 100%, mean latency 0.219s.
- Autonomous monitor: live `failed_pipeline` opened investigation `inv-cd512074`; reset cleared active state.
- Frontend: Chromium rendered `http://127.0.0.1:5173` successfully via Playwright screenshot.
- Gemini live provider validation: reached `gemini-3.5-flash-lite` with `reachable=true`.
- Final unseen local run: 100% detection, 60% root-cause accuracy, 0 false positives, 100% evidence validity, 0.221s mean latency.
- Final unseen Gemini run: 100% detection, 40% root-cause accuracy, 0 false positives, 30% evidence validity, 6.848s mean latency, 142,155 input / 6,286 output tokens observed.
- Gemini provider failures occurred during several investigations; these are recorded as `provider_unavailable`, not local fallback.
- Frozen hybrid architecture `a69542e`: 59 regression tests passed before freeze.
- Post-freeze regression rerun: 59 tests, lint, typecheck, and frontend build passed.
- Autonomous monitoring: hybrid mode started investigations for a live failed-pipeline fixture and cleared active state after reset.
- Enterprise frontend: 3 Playwright browser smoke tests passed across Overview, Evaluation, Demo mode, and Usage/provider inventory.
- End-to-end simulated release run: healthy reconciliation matched 128/128; missing-record fault produced 46 missing with 148 source / 102 analytics; autonomous hybrid investigation completed with 4 tool calls and evidence-linked missing-record diagnosis; reset returned reconciliation to 92/92 matched and cleared active monitor signals.
- Docker at checkpoint `8ffb4ea`: Compose syntax/configuration passed, but the daemon was unavailable; superseded by the live Compose run below.
- SwiftShip contract: OpenAPI 3.1.0 document parsed with 16 paths; all inventory routes checked against the local reference platform returned HTTP 200. No external SwiftShip URL or authorized endpoint was available, so external interoperability remains unverified.
- Fresh comparison report: `evaluation/reports/hybrid-fresh-comparison.md`.
- Fresh 12-case suite: local 100% detection / 50% root-cause / 100% evidence validity; Gemini 100% / 33.3% / 58.3% with five provider-unavailable incident cases; hybrid 100% / 58.3% / 100% with one persisted degraded fallback.

## Docker Compose verification (2026-12-23)

- `docker compose up --build -d` — **passed** for the reference platform, backend, and frontend images/containers. All three containers reached healthy status.
- The usual host ports were occupied by existing local processes. They and unrelated running containers were left untouched; Compose used loopback ports 5180 (frontend), 8001 (backend), 8102 (reference telemetry), and 8103 (fault controller).
- Frontend HTML and its `/api/v1/health` reverse proxy returned successfully. The backend reported the reference platform connected; Docker health checks passed. All services shared the project Compose network.
- Runtime mode was explicitly `local_diagnostic`; autonomous monitoring was enabled. No Gemini, OpenAI, or Ollama requests were made.
- Healthy baseline reconciliation matched. After injecting the simulated `missing_records` fault, the autonomous monitor opened investigation `inv-c213ffae`, which completed in local mode after 8 tool calls. Its diagnosis reported 2 missing records, returned 8 evidence records, and cited two IDs present in that returned evidence.
- Clearing only the fault (without resetting reference data) restored reconciliation to `match=true`; the monitor cleared active signals and reported `last_error=null`.
- Restarting the backend preserved the completed investigation in the `nedq-data` volume. The UI/API remained healthy and the backend reconnected to telemetry after the reference container restarted.
- The reference telemetry database health endpoint was healthy before and after restart, and its `reference-data` volume remained mounted. Its reported record count changed from 136 to 80: the simulator deliberately clears and seeds 80 synthetic source records on process initialization. Therefore its volume mount is present, but live synthetic fixture rows do **not** survive a reference-platform restart.
- All four endpoints and monitoring remained healthy after the persistence checks. The Compose stack is intentionally still running.

## Automated checks

Run from repository root on the detected Python 3.15.2 / Node 26.15.0 toolchain:

- `./scripts/test` — **passed**. Backend and reference-platform suites: **54 passed**; Ruff, ESLint, TypeScript check, and production build passed.
- `.venv/bin/ruff check backend/app backend/tests` — **passed**.
- `docker compose config --quiet` — **passed**.
- JSON schema/config parse and OpenAPI YAML parse — **passed** during docs validation (5 JSON files; 16 OpenAPI paths).

Pytest emitted two dependency/runtime deprecation warnings about Starlette's `httpx` test client integration and Python 3.15's deprecated asyncio event-loop policy API. No check failed.

## Manual integration verification

Started the reference platform on ports 8100/8101 and NEDQ on 8000. The frontend was already running on port 5173 and served the live application. Confirmed:

1. Healthy baseline: `/api/v1/overview` returned 4 healthy services and 0 signals.
2. `failed_pipeline` via the isolated controller: NEDQ detected pipeline and error-rate signals. An investigation completed with 8 GET tool calls and linked `Pipeline execution failure` to a retrieved pipeline evidence ID.
3. `duplicate_records`: NEDQ reported the nonzero duplicate count from reconciliation. The completed investigation's diagnosis cited a retrieved reconciliation evidence ID.
4. Browser preview at `http://127.0.0.1:5173/`: Overview rendered live data; starting an investigation navigated to the workspace and displayed its diagnosis, evidence reference, hypotheses, and event timeline.

## Not run / not verified

- Real OpenAI request — unverified; no API credential was available. The SDK adapter and structured evidence-reference validation are installed and covered at the validation boundary, but no paid/live provider call was made.
- SwiftShip interoperability — not run; only the local reference platform was available.
- Playwright test suite in the repository — not implemented. Chromium rendering was manually verified with the Playwright CLI.
