# NEDQ

NEDQ is a read-only incident investigation workspace for data platforms. It accepts an observed signal, retrieves a small amount of service context, forms competing hypotheses, chooses approved telemetry tools, checks returned evidence, and reports a diagnosis with citations and explicit uncertainty.

## Runtime modes

- **LOCAL DIAGNOSTIC** uses an evidence-conditioned deterministic policy. It makes zero model calls and may return insufficient evidence when the observations do not establish a cause.
- **LIVE AI** uses the configured OpenAI or Google Gemini adapter for structured hypotheses, registered function selection, evidence evaluation, and diagnosis.
- **HYBRID** uses local evidence collection and deterministic hypotheses first, then Gemini to propose alternatives and missing evidence. AI conclusions and citations are verified against retrieved evidence.
- **DEGRADED HYBRID** remains explicitly labeled when Gemini fails; it continues with the local evidence assessment instead of misrepresenting fallback results as live AI.
- **OLLAMA** is an optional separate offline LLM adapter. It is not the deterministic local engine.

## Enterprise dashboard

The React workspace presents live service health, reconciliation/data quality, incident triage,
investigation evidence and timelines, provider availability, token accounting, saved evaluation
reports, dependency topology, and a clearly labelled simulated demo workflow. The UI reads
backend APIs and does not expose provider credentials or execute writes against the monitored
platform.
- **PROVIDER UNAVAILABLE** is reported when the selected live provider is unconfigured or returns an unusable response. NEDQ does not relabel that result as live AI or silently fall back to local mode.

Gemini `gemini-3.5-flash-lite` was live-validated and exercised in the saved Gemini and hybrid evaluations. Those runs also recorded provider failures; see `evaluation/reports/hybrid-fresh-comparison.md` and `docs/usage-declaration.md`. OpenAI and Ollama live integrations are unverified. Use `/api/v1/provider` for configuration state and `POST /api/v1/provider/validate` for an authorised provider connection check.

## Start

With Docker Compose:

```sh
[ -f .env ] || cp .env.example .env
docker compose up --build
```

By default, the dashboard is at `http://localhost:5173`, backend API at `http://localhost:8000`, reference telemetry at `http://localhost:8100`, and separate local demo controller at `http://localhost:8101`. The final Docker verification used alternate loopback ports because those defaults were occupied; port selection and shutdown commands are in [QUICKSTART.md](QUICKSTART.md). See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for common issues.

## Investigation architecture

```mermaid
flowchart LR
  S[Observed signal] --> C[Validate and classify]
  C --> I[Read health and dependencies]
  I --> H[Generate competing hypotheses]
  H --> P[Provider or local policy selects a registered tool]
  P --> R[Read-only connector]
  R --> V[Sanitize and validate evidence]
  V --> U[Update hypotheses and contradictions]
  U --> P
  U --> D[Evidence-linked diagnosis or uncertainty]
```

Tool calls are limited by typed input schemas, connector capabilities, read permissions, timeouts, output limits, duplicate-call guards, and investigation budgets. The registry includes health, dependencies, metrics, logs, error rates, pipeline status/runs/errors, schema/current history, record counts/reconciliation, freshness/quality, deployments, time-window comparison, and current-investigation evidence consistency. Commit, code-diff, historical-incident, unrestricted SQL, shell, and remediation tools are not exposed because this repository has no safe approved connector for them.

Backend monitoring is independent of page refreshes. It polls configured telemetry, tracks repeated signals and a rolling shipment-count baseline, suppresses repeats until recovery, and supports `manual` and `autonomous` modes through the Settings page and `/api/v1/monitor/mode`.

## Demo and blind evaluation

The reference logistics service generates synthetic data and publishes ordinary telemetry. Its fault controller is a separate local process; NEDQ only receives the read-only telemetry API. Follow [DEMO_GUIDE.md](DEMO_GUIDE.md) for silent incorrect-filter, low-demand, blind random, and insufficient-telemetry workflows.

`evaluation/runner/evaluate.py` keeps expected fault labels in the test harness and separates training from held-out parameter variations. The latest independent 12-scenario comparison, run against frozen engine `a69542e`, is saved under `evaluation/reports/hybrid-fresh-*`. Detection was 100% in all three modes; heuristic root-cause accuracy was 50.0% local, 33.3% Gemini, and 58.3% hybrid. Evidence validity was 100%, 58.3%, and 100%, respectively. Gemini had five provider-unavailable incident cases; hybrid recorded one degraded fallback. These are small synthetic results, not production estimates or expert semantic grading. The local run used zero model tokens. See the report for latency, token totals, and scoring caveats.

Sanitized investigation traces are available from `/api/v1/investigations/{id}`, `/events`, `/evidence`, and `/diagnosis`, and through the dashboard's Investigation and Evidence Explorer views. Trace responses are redacted and citations refer to evidence returned for that investigation.

## Level 1 submission artifacts

- [Sanitized trace: investigation `inv-c213ffae`](docs/submission/investigation-trace-inv-c213ffae.md) — actual local Docker audit events, tool actions, hypotheses, retrieved evidence, diagnosis, and citation validation.
- [Sample advisory approval package](docs/submission/sample-approval-package.md) — evidence-linked proposed validation/remediation, risks, impact, validation, rollback, and pending human approval. This is a static sample, **not** a completed Level 2 approval or automation feature; no remediation was run.
- [Level 1 submission checklist](docs/level-1-submission-checklist.md).

## Integrations and persistence

SwiftShip's read-only contract is in [contracts/openapi.yaml](contracts/openapi.yaml), with implementation details in [SWIFTSHIP_HANDOFF.md](SWIFTSHIP_HANDOFF.md). No independently developed SwiftShip service has been connected or verified. SQLite is supported for local development; PostgreSQL and durable interrupted-job recovery are not implemented.

## Verification

Run the project checks from the repository root:

```sh
./scripts/test
```

The latest regression run passed 61 tests, Ruff, ESLint, TypeScript checks, and the production frontend build. Three Playwright browser smoke tests passed in the enterprise UI validation. Docker Compose was also built and started; all three containers passed health checks, and autonomous local-mode detection, investigation, evidence citations, recovery, and backend persistence were verified. See [TEST_REPORT.md](TEST_REPORT.md) for exact run details and limitations.

## Project map

- `backend/` — FastAPI API, typed providers, investigation state machine, read-only connector and tool registry, SQLite persistence.
- `frontend/` — React and TypeScript incident investigation workspace.
- `reference-platform/` — synthetic logistics telemetry service and isolated test controller.
- `evaluation/` — blind scenario runner, training and held-out suites, and honest run reports.
- `contracts/` — SwiftShip read-only API contract and schemas.
- `docs/` — architecture, evaluation, design and hackathon materials.

## Security

Keep provider keys, target credentials, and the reference-controller token in local server-side environment variables. Never configure NEDQ with the test controller. NEDQ does not write to monitored systems or execute remediation. See [SECURITY.md](SECURITY.md).
