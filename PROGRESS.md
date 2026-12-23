# Progress

Repository started empty. Tooling detected: Python 3.15.2, Node 26.15.0, npm 11.21.3, Docker 29.10.1, Docker Compose v5.8.1. The working slice now contains a FastAPI backend, SQLite-backed isolated synthetic platform, separate control process, dashboard, contracts, and run/docs artifacts.

Verified locally on 2026-12-23: the reference platform, NEDQ backend, and frontend run as local processes; Docker is unavailable because no daemon is running. Automated checks pass: 54 tests, Ruff, ESLint, TypeScript, and the production frontend build.

A real HTTP blind evaluation executed 15 scenarios: 12 training and 3 held-out, all in deterministic `local_diagnostic` mode. Training incident-detection accuracy was 100% (11/11 scoreable cases), failure-domain match was 87.5%, citation validity was 100%, and source shape was 100%. Held-out incident-detection accuracy was 100% (3/3), failure-domain match was 66.7%, citation validity was 100%, and source shape was 100%. Text phrase coverage and tool coverage are heuristics, not evidence of semantic root-cause truth; see `evaluation/reports/latest.json`.

Live provider execution and SwiftShip interoperability remain unverified because credentials and an authorised external SwiftShip endpoint were unavailable. Full Docker Compose startup remains blocked by the Docker daemon.

An independent 8-scenario frozen-engine suite was executed on 2026-12-23. The frozen baseline at `484e226` measured 100% detection accuracy, 50% mechanism accuracy, zero false positives, 75% evidence validity, and 0.214-second mean latency. Targeted fixes discovered by that run improved the rerun to 100% detection, 62.5% mechanism accuracy, zero false positives, 100% evidence validity, and 0.219-second mean latency. These are finite local synthetic results, not production generalization estimates.

The live autonomous monitor opened multiple investigations for a live `failed_pipeline` signal and cleared active state after reset. Chromium frontend rendering passed. Gemini `gemini-3.5-flash-lite` was live-validated and used in the final unseen suite; it was not fully reliable across provider calls. SwiftShip interoperability remains unverified and Docker Compose remains blocked by the daemon.

The frozen hybrid architecture (`a69542e`) was evaluated against one fresh 12-case suite. Local mode: 100% detection, 50% root-cause accuracy, 100% evidence validity, 0.231s mean latency. Gemini mode: 100% detection, 33.3% root-cause accuracy, 58.3% evidence validity, 18.953s mean latency, 381,859 input and 18,858 output tokens. Five incident investigations were provider-unavailable. Hybrid mode: 100% detection, 58.3% root-cause accuracy, 100% evidence validity, 25.642s mean latency, 415,659 input and 26,028 output tokens. One investigation persisted explicit degraded fallback. These values are finite synthetic observations, not production generalization estimates.

The frontend now exposes saved evaluation reports and real reference-platform data quality through backend APIs. The local SwiftShip contract parses as OpenAPI 3.1.0 with 16 paths, and 13 core inventory/telemetry routes were live-checked against the local reference platform. External SwiftShip interoperability remains unverified because no authorized external endpoint is configured.
