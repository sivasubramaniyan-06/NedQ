# Quickstart

## Start with Docker

From the repository root, with Docker Desktop or Docker Engine and the Compose plugin running:

```sh
# Create local configuration only when it does not already exist.
[ -f .env ] || cp .env.example .env

# Use local diagnostics and autonomous monitoring for a no-quota demo.
export NEDQ_LLM_PROVIDER=local_diagnostic
export NEDQ_MONITORING_MODE=autonomous
export NEDQ_MONITORING_INTERVAL_SECONDS=4
export NEDQ_MONITORING_MINIMUM_SAMPLES=1

# Optional alternate loopback ports if the defaults are already in use.
export NEDQ_FRONTEND_PORT=5180
export NEDQ_API_PORT=8001
export REFERENCE_API_PORT=8102
export REFERENCE_CONTROL_PORT=8103

docker compose up --build -d
docker compose ps
```

With the alternate ports above, open the dashboard at `http://localhost:5180`, the API at `http://localhost:8001` (`/api/v1/health` and `/docs`), reference telemetry at `http://localhost:8102`, and the separate demo controller at `http://localhost:8103`. If those ports are free, omit the four port exports to use 5173, 8000, 8100, and 8101.

Stop the stack without deleting its named volumes:

```sh
docker compose stop
# Or remove this project's containers and network while retaining volumes:
docker compose down
```

Do not add `--volumes`/`-v` when retaining local data. Compose publishes the UI, API, telemetry, and controller on loopback only. The reference platform recreates its synthetic fixture when its process starts; its named volume is not a guarantee that the in-memory demo state survives a restart.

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
