# Quickstart

## Docker Compose

From the repository root with Docker Engine or Desktop and Compose running:

~~~sh
[ -f .env ] || cp .env.example .env
export NEDQ_LLM_PROVIDER=local_diagnostic
export NEDQ_MONITORING_MODE=autonomous
export NEDQ_MONITORING_INTERVAL_SECONDS=4
export NEDQ_MONITORING_MINIMUM_SAMPLES=1
docker compose up --build -d
docker compose ps
~~~

Open http://localhost:5173. The API is at http://localhost:8000 (interactive schema at /docs), reference telemetry at http://localhost:8100, and the separate local controller at http://localhost:8101.

If the ports are occupied, set these before starting Compose:

~~~sh
export NEDQ_FRONTEND_PORT=5180
export NEDQ_API_PORT=8001
export REFERENCE_API_PORT=8102
export REFERENCE_CONTROL_PORT=8103
~~~

Use the corresponding alternate URLs throughout the demo. To stop without deleting persisted volumes:

~~~sh
docker compose stop
~~~

`docker compose down` removes the containers and network while retaining named volumes. The reference fixture reseeds on process restart; NEDQ history is stored separately in its SQLite volume.

## Native development

Use Python 3.11 or newer (Python 3.12 is recommended for DuckDB wheels) and Node.js. Run the setup helper from the repository root:

~~~sh
./scripts/setup
~~~

In separate terminals, activate the virtual environment in each Python terminal:

~~~sh
. .venv/bin/activate
python -m reference_platform.main
~~~

~~~sh
. .venv/bin/activate
NEDQ_LLM_PROVIDER=local_diagnostic NEDQ_REFERENCE_URL=http://127.0.0.1:8100 uvicorn app.main:app --app-dir backend --port 8000
~~~

~~~sh
npm --prefix frontend run dev -- --port 5173
~~~

For regression checks run `./scripts/test`. Browser checks can be run from `frontend/` using the Playwright configuration in that directory.

## Provider configuration

Local diagnostics makes no model calls. To use a live provider, set the provider and its model and credentials on the backend host in the ignored local `.env`. For example:

~~~dotenv
NEDQ_LLM_PROVIDER=gemini
NEDQ_GEMINI_API_KEY=your-key
NEDQ_GEMINI_MODEL=your-approved-model
~~~

OpenAI uses `NEDQ_OPENAI_API_KEY` and `NEDQ_OPENAI_MODEL`; Ollama uses `NEDQ_OLLAMA_URL` and `NEDQ_OLLAMA_MODEL`. Hybrid mode uses the configured Gemini adapter after local evidence collection. Restart the backend after changing configuration. `GET /api/v1/provider` reports configuration; `POST /api/v1/provider/validate` makes an actual provider request and should only be used with an authorized service.

See [DEMO_GUIDE.md](DEMO_GUIDE.md) for the separate controller and review workflow.
