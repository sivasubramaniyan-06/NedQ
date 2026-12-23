# Troubleshooting

## Dashboard cannot reach the API

- Confirm the backend is running and `http://localhost:8000/api/v1/health` responds.
- Confirm the reference telemetry health endpoint responds at `http://localhost:8100/health`.
- Check that the host ports in `.env` are not already in use. Compose binds the demo ports to loopback.
- For native development, set `NEDQ_REFERENCE_URL=http://127.0.0.1:8100` for the backend process.

## Docker reports a connection error

Start Docker Desktop or Docker Engine, then retry `docker compose up --build`. A Compose syntax validation does not start containers. To inspect service logs, run `docker compose logs --tail=100 backend reference-platform frontend`.

## Provider is unavailable

Check `/api/v1/provider` for the selected state and reason. Live OpenAI requires `NEDQ_LLM_PROVIDER=openai`, `NEDQ_OPENAI_API_KEY`, and `NEDQ_OPENAI_MODEL`; Gemini requires `NEDQ_LLM_PROVIDER=gemini`, `NEDQ_GEMINI_API_KEY`, and `NEDQ_GEMINI_MODEL`. Set these only on the backend. Restart the backend after changing environment variables. If credentials are absent or invalid, NEDQ reports `provider_unavailable`; it does not label deterministic results as live AI.

## An investigation has no diagnosis

Open the timeline and inspect tool status. An endpoint returning 404/405/501 is recorded as unavailable; a failed call is not treated as evidence. Check the missing-information list and provider status. Local diagnostic mode can only make claims supported by its deterministic evidence assessment.

## The controller does not change telemetry

The controller writes a local command file that the reference service reads. Confirm both reference processes are running and use the configured `REFERENCE_CONTROL_TOKEN`. NEDQ should connect only to port 8100, never 8101. Allow one pipeline tick for the changed fixture to appear.

## Reset the local fixture

Send `POST /control/reset` to port 8101 with `{"confirm":true}` and the controller token. This resets the local reference fixture, not any connected external system.

## Run checks

Use `./scripts/test` from the repository root. Run `docker compose config` for Compose parsing. Run the blind evaluation harness only when its configured local platform and controller are available; a dry or unexecuted evaluation is not a passing evaluation.
