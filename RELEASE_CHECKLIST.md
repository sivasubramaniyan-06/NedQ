# NEDQ Hackathon Release Checklist

## Verified in this release

- [x] NEDQ backend responds on `127.0.0.1:8000`.
- [x] Reference platform responds on `127.0.0.1:8100`.
- [x] Demo controller responds on `127.0.0.1:8101`.
- [x] Frontend responds on `127.0.0.1:5173`.
- [x] Docker Compose syntax/configuration passes.
- [x] 61 backend/reference tests pass.
- [x] Frontend lint, TypeScript, production build, and 3 Playwright smoke tests pass.
- [x] Healthy reconciliation, missing-record fault, autonomous investigation, live hybrid diagnosis, reset, and recovery were executed locally.
- [x] Saved evaluation reports remain preserved.
- [x] The hybrid architecture local and provider fallback behavior is covered by unit tests.
- [x] Secret pattern and gitignore checks found no committed credentials.

## Environment limitations

- [ ] Docker daemon unavailable for live Compose startup in this environment.
- [ ] No authorized external SwiftShip endpoint was configured or connected.
- [ ] OpenAI live integration is unverified.
- [ ] Gemini is live-capable, but provider 429/503/outage behavior is reported; hybrid fallback is expected to degrade rather than silently fall back.
- [ ] Ollama is implemented as an optional provider and is unverified until a local server/model is available.

## Before demo

1. Start the four local services.
2. Reset the reference fixture.
3. Confirm `/api/v1/health`, `/api/v1/provider`, and `/api/v1/monitor`.
4. Use local or hybrid mode according to the audience and configured provider.
5. Apply only an isolated controller fault.
6. Reveal ground truth only after the investigation report is complete.
7. Reset the fixture and verify reconciliation returns `match=true`.

## Before external integration

1. Authorize a read-only bearer credential for SwiftShip telemetry routes.
2. Set `NEDQ_REFERENCE_URL` to the approved base URL.
3. Set `NEDQ_REFERENCE_READ_ONLY_TOKEN` on the backend only.
4. Confirm health and capability discovery.
5. Run read-only route checks.
6. Run `POST /api/v1/provider/validate` separately if a live model is configured.
7. Never configure the fault controller as a monitored target.
