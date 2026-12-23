# Test Report

# Test Report

## Automated checks

Run from repository root on the detected Python 3.15.2 / Node 26.15.0 toolchain:

- `./scripts/test` — **passed**. Backend and reference-platform suites: **9 passed** (7 backend, 2 reference-platform); Ruff, ESLint, TypeScript check, and production build passed. Build output: app chunk 59.24 KB, React vendor 143.06 KB, charts 407.21 KB (minified).
- `.venv/bin/ruff check backend/app backend/tests` — **passed**.
- `docker compose config --quiet` — **passed**.
- JSON schema/config parse and OpenAPI YAML parse — **passed** during docs validation (5 JSON files; 16 OpenAPI paths).
- `NEDQ_API_URL=http://127.0.0.1:18000 REFERENCE_CONTROL_URL=http://127.0.0.1:18101 REFERENCE_CONTROL_TOKEN=local-demo-control-token .venv/bin/python evaluation/runner/evaluate.py` — **passed**, 3 local scenarios. Detection 3/3; root-cause keyword match 2/2 incident cases; valid supporting evidence references 2/2 incident cases. Results are in `evaluation/reports/latest.json`.

Pytest emitted two dependency/runtime deprecation warnings about Starlette's `httpx` test client integration and Python 3.15's deprecated asyncio event-loop policy API. No check failed.

## Manual integration verification

Started the reference platform on ports 18100/18101 and NEDQ on 18000 because the default 8100 port was occupied by an unreachable process in the test environment. Confirmed:

1. Healthy baseline: `/api/v1/overview` returned 4 healthy services and 0 signals.
2. `failed_pipeline` via the isolated controller: NEDQ detected pipeline and error-rate signals. An investigation completed with 8 GET tool calls and linked `Pipeline execution failure` to a retrieved pipeline evidence ID.
3. `duplicate_records`: NEDQ reported the nonzero duplicate count from reconciliation. The completed investigation's diagnosis cited a retrieved reconciliation evidence ID.
4. Browser preview at `http://127.0.0.1:5173/`: Overview rendered live data; starting an investigation navigated to the workspace and displayed its diagnosis, evidence reference, hypotheses, and event timeline.

## Not run / not verified

- `docker compose up --build` — not run; Docker CLI reported no connection to the local Docker daemon.
- Real OpenAI request — unverified; no API credential was available. The SDK adapter and structured evidence-reference validation are installed and covered at the validation boundary, but no paid/live provider call was made.
- SwiftShip interoperability — not run; only the local reference platform was available.
- Held-out evaluation and broader multi-scenario blind suite — not implemented. Manual browser verification is not a Playwright test.
