# NEDQ Test Report

## Latest verification

**Regression and browser checks (2026-12-23):**

- `./scripts/test`: **61 passed**; Ruff, ESLint, TypeScript, and frontend production build passed.
- Playwright: **3/3** browser smoke tests passed for Overview, Evaluation, Demo, and provider/usage views.
- Docker Compose configuration validated; frontend, backend, and reference-platform containers were built and reached healthy status.

**Docker end-to-end (2026-12-23):** Default host ports were already in use. The test used loopback ports 5180 (frontend), 8001 (API), 8102 (reference telemetry), and 8103 (isolated controller), without interrupting existing processes or unrelated containers. The frontend API proxy returned healthy API data and the backend connected to the reference platform. The provider was explicitly `local_diagnostic`; no hosted model was called.

The synthetic platform started healthy with matching reconciliation. Autonomous monitoring detected a `missing_records` fault and opened `inv-c213ffae`. The investigation completed after 8 registered-tool calls, reported two missing records, returned 8 evidence records, and cited two IDs present in that evidence. Clearing the fault restored matching reconciliation and cleared active signals. Backend investigation data persisted across a backend-container restart. The reference database volume remained mounted, but the simulator clears and reseeds its fixture at startup; reported source-record count changed from 136 to 80 after restart, so fixture rows are not durable.

**Trace-accessibility spot-check (2026-12-24):** With Compose started in local diagnostic mode and Gemini/OpenAI keys explicitly blanked for the check, the investigation, events, evidence, and diagnosis routes each returned HTTP 200 for `inv-c213ffae`. The trace contained 29 events and 8 evidence records; both supporting citation IDs resolved. Common provider-key, GitHub-token, and private-key patterns had no matches in the returned trace. No model requests were made.

## Frozen-engine comparison

The latest independent 12-scenario comparison is `evaluation/reports/hybrid-fresh-comparison.md` and its JSON reports. It used unchanged engine `a69542e` and preserved scoring.

| Mode | Detection | Root-cause* | False positives | Evidence validity | Mean latency | Input / output tokens | Tool calls | Provider requests |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Local diagnostic | 100.0% | 50.0% | 0 | 100.0% | 0.231s | 0 / 0 | 65 | 0 |
| Gemini | 100.0% | 33.3% | 0 | 58.3% | 18.953s | 381,859 / 18,858 | 40 | 59 |
| Hybrid | 100.0% | 58.3% | 0 | 100.0% | 25.642s | 415,659 / 26,028 | 42 | 67 |

Gemini recorded five provider-unavailable incident cases; hybrid recorded one persisted degraded fallback. Tool-call totals sum the scenario `tool_calls` fields; provider requests and token totals are those recorded in report usage metadata. They are distinct counters. Local mode made no model calls. `gemini-3.5-flash-lite` was live-validated and used for the Gemini and hybrid evaluations.

Earlier reports remain preserved: the 15-scenario training/held-out local run, 8-scenario local frozen-engine run, and individual Gemini/hybrid scenario outputs are in `evaluation/reports/`. Do not combine their scores with the 12-scenario comparison.

*\*Root-cause correctness uses mechanism-term heuristics, not independent expert adjudication. All data is synthetic and the sample is small; these figures are not production performance estimates.*

## Other integration checks and limits

- The local OpenAPI contract parses as 3.1.0 with 16 paths; checks against the reference simulator verify local route shape only.
- No authorised external SwiftShip/FedEx system was available or connected. External interoperability is unverified.
- OpenAI and Ollama live calls were not verified. Gemini can fail; unavailable cases remain separately reported rather than relabelled as successful local or live-AI results.
- The reference fixture reseeds on restart. Docker validation demonstrates local Compose behavior, not production deployment readiness.
- Pytest emitted dependency/runtime deprecation warnings for Starlette/httpx integration and Python 3.15 asyncio event-loop policy APIs; no check failed.

See [the usage declaration](docs/usage-declaration.md), [design summary](docs/design-document.md), and [limitations](docs/limitations.md) for submission context.
