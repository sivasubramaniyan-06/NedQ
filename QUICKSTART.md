# Quickstart

## Start with Docker

From the repository root, with Docker Desktop or Docker Engine and the Compose plugin running:

```sh
cp .env.example .env
docker compose up --build
```

Open the dashboard at `http://localhost:5173`. The API is at `http://localhost:8000`; its health route is `/api/v1/health` and API docs are at `/docs`. The isolated reference telemetry API is on port 8100 and its separate demo controller is on port 8101.

Default mode is `local_diagnostic`. To use a live provider, edit `.env` on the backend host, choose exactly one provider, supply its key and model, then restart the backend:

```dotenv
NEDQ_LLM_PROVIDER=openai
NEDQ_OPENAI_API_KEY=your-key
NEDQ_OPENAI_MODEL=your-approved-model
```

For Gemini, use `NEDQ_LLM_PROVIDER=gemini`, `NEDQ_GEMINI_API_KEY`, and `NEDQ_GEMINI_MODEL`. The UI and `/api/v1/provider` report whether the selected provider is local, configured for live AI, or unavailable. A configured key is not proof of a successful live investigation; use the connection validation action and run an investigation.

## Start without Docker

Use Python 3.11 or newer and Node.js. In separate terminals from the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e './backend[dev]' -e './reference-platform[test]'
```

Terminal 1:

```sh
python -m reference_platform.main
```

Terminal 2:

```sh
NEDQ_REFERENCE_URL=http://127.0.0.1:8100 uvicorn app.main:app --app-dir backend --reload --port 8000
```

Terminal 3:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev -- --port 5173
```

Use `./scripts/setup` for the project setup helper. To run the checks present in the repository, use `./scripts/test`.

## First investigation

1. Confirm `/api/v1/health` reports the reference platform connected.
2. Open **Incidents** and select an observed signal, or use the manual signal button.
3. Open the investigation workspace and review tool events, evidence IDs, hypothesis updates, and uncertainty.
4. For a controlled demonstration, follow [DEMO_GUIDE.md](DEMO_GUIDE.md). Do not point NEDQ at the fault controller.

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for startup and provider issues.
