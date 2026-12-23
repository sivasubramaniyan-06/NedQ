# NEDQ

**From abnormal signal to evidence-backed diagnosis.**

NEDQ is an advisory incident investigation demo for data platforms. It reads approved telemetry, records the observations it retrieves, and reports a diagnosis with evidence references and uncertainty. The local logistics reference platform is isolated from NEDQ's investigation surface; its fault controller is used only to create demo conditions.

## Current mode and scope

The application defaults to `local_diagnostic`, a deterministic evidence-based workflow. A structured OpenAI provider adapter is implemented, but live execution has not been verified with real credentials. To configure it, set `NEDQ_LLM_PROVIDER=openai`, `NEDQ_OPENAI_API_KEY`, and `NEDQ_OPENAI_MODEL` on the backend server. Without credentials, the backend uses deterministic rules. Do not interpret confidence as a calibrated probability. Check [`docs/limitations.md`](docs/limitations.md) and [`TEST_REPORT.md`](TEST_REPORT.md) for current verification status.

## Quick start

With Docker and Docker Compose installed, start the stack from the repository root:

```sh
docker compose up --build
```

The local services are expected on these host ports:

- Frontend: `http://localhost:5173`
- NEDQ API and interactive OpenAPI docs: `http://localhost:8000` and `http://localhost:8000/docs`
- Reference telemetry API: `http://localhost:8100`
- Separate reference test controller: `http://localhost:8101`

The host ports can be changed through `.env` if a port is already in use. Keep the reference controller on localhost and never add its token to NEDQ.

Verify readiness through the backend health endpoint and the frontend before starting an investigation. The test controller is for the isolated reference platform only; it is not an NEDQ investigation tool.

For local development, use Python 3.11+ and Node.js. In separate terminals:

```sh
cd reference-platform
python -m pip install -e .
python -m reference_platform.main
```

```sh
cd backend
python -m pip install -e '.[dev]'
uvicorn app.main:app --reload --port 8000
```

```sh
cd frontend
npm install
npm run dev
```

The bundled setup helper installs both Python packages and the locked frontend dependencies with `./scripts/setup`.

When the backend runs outside Compose, set `NEDQ_REFERENCE_URL=http://127.0.0.1:8100`. If the telemetry service requires authentication, set `NEDQ_REFERENCE_READ_ONLY_TOKEN` on the backend. Keep provider credentials in server-side environment variables only. See `.env.example` and the package manifests for current settings.

## Using the demo

1. Open Overview and confirm the reference platform is connected.
2. Check service, pipeline, and data-quality telemetry.
3. Use the reference platform's separate test controller to introduce an isolated failure. In local demo mode, it listens at `http://localhost:8101` and expects `X-Control-Token`; configure `REFERENCE_CONTROL_TOKEN` for that controller only. Never configure or pass this controller token to NEDQ.
4. Start an investigation from the observed signal.
5. Review the actual read-only tool results, evidence references, diagnosis, and missing information.
6. Compare with reference ground truth only after the investigation has completed, then reset the reference platform independently.

Do not direct the NEDQ investigation tools to the test controller or provide scenario expected answers as input.

Example isolated fault request (use the `.env.example` default or export your override in the shell):

```sh
curl -X POST http://localhost:8101/control/fault \
  -H "X-Control-Token: ${REFERENCE_CONTROL_TOKEN:-local-demo-control-token}" \
  -H 'Content-Type: application/json' \
  -d '{"name":"failed_pipeline","options":{}}'
```

Reset the separate reference fixture through `POST /control/reset` with `{"confirm":true}` and the same header.

## SwiftShip integration

Implement the read-only routes in [`contracts/swiftship-integration.md`](contracts/swiftship-integration.md). The OpenAPI contract is [`contracts/openapi.yaml`](contracts/openapi.yaml); a sample connection mapping is [`contracts/connection.example.json`](contracts/connection.example.json). Use a server-side, least-privilege read-only token and an explicit approved base URL. The connector accepts an optional token through `NEDQ_REFERENCE_READ_ONLY_TOKEN`, but no live SwiftShip connection has been tested. Never put secrets in source control or browser state.

## Project map

- `backend/` — API, connector, investigation workflow, persistence, and backend checks.
- `frontend/` — React and TypeScript dashboard.
- `reference-platform/` — isolated logistics telemetry service and demo fault controller.
- `contracts/` — common data schemas and SwiftShip-compatible API contract.
- `evaluation/` — blind evaluation harness and reports, when implemented.
- `docs/` — architecture, integration, demo, and usage documentation.

## Development checks

The root task requested backend tests, frontend typecheck/lint/build, integration and Compose checks. Run only checks that are present in this checkout and record exact results in [`TEST_REPORT.md`](TEST_REPORT.md). Do not claim success for skipped or unavailable checks. Useful commands from project directories include `pytest`, `npm run typecheck`, `npm run lint`, and `npm run build`.

## Security boundary

NEDQ is read-only and does not remediate monitored systems. It must not execute model-generated SQL, shell, arbitrary URLs, or write operations. Logs and source text are untrusted evidence. Mask secrets and personal information before persistence or display.

## Hackathon materials

- [Design summary](docs/design-document.md)
- [Three-minute demo](docs/demo-script.md)
- [Integration guide](docs/integration-guide.md)
- [AI usage declaration](docs/usage-declaration.md)
- [Limitations](docs/limitations.md)
- [Evaluation](docs/evaluation.md)
- [Presentation outline](docs/presentation-outline.md)
