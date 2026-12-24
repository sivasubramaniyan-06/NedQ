# AI and Third-Party Usage Declaration

This declaration covers the saved evaluation artifacts and the verified local Docker demonstration. Credentials and account-tier details are intentionally omitted.

## Model and configuration

| Run | Configuration | Model/provider | Provider requests | Input / output tokens | Registered telemetry-tool calls |
|---|---|---|---:|---:|---:|
| 12-case local evaluation | `NEDQ_LLM_PROVIDER=local_diagnostic` | Deterministic NEDQ rules; no LLM | 0 | 0 / 0 | 65 |
| 12-case Gemini evaluation | `NEDQ_LLM_PROVIDER=gemini`; `NEDQ_GEMINI_MODEL=gemini-3.5-flash-lite`; key supplied server-side in ignored local environment | Google Gemini API, `gemini-3.5-flash-lite` | 59 | 381,859 / 18,858 | 40 |
| 12-case hybrid evaluation | `NEDQ_LLM_PROVIDER=hybrid`; `NEDQ_GEMINI_MODEL=gemini-3.5-flash-lite`; key supplied server-side in ignored local environment | Local evidence assessment plus Google Gemini API, `gemini-3.5-flash-lite` | 67 | 415,659 / 26,028 | 42 |
| Earlier single hybrid demo | Hybrid with the same Gemini model | Google Gemini API | 7 model/provider calls | 43,913 / 3,056 | 4 |
| Docker autonomous-fault test | `NEDQ_LLM_PROVIDER=local_diagnostic`; autonomous monitor, 4-second interval and one-sample threshold | Deterministic NEDQ rules; no hosted model | 0 | 0 / 0 | 8 |

The comparison runs each used 12 synthetic scenarios and the same saved scoring criteria. Tool-call totals sum the registered telemetry-tool executions in each JSON report. Provider request counts and token totals come from provider usage metadata and are separate counters. The Gemini comparison recorded five provider-unavailable incident cases; hybrid recorded one persisted degraded fallback. Report artifacts: [`hybrid-fresh-comparison.md`](../evaluation/reports/hybrid-fresh-comparison.md), [`hybrid-fresh-local.json`](../evaluation/reports/hybrid-fresh-local.json), [`hybrid-fresh-gemini.json`](../evaluation/reports/hybrid-fresh-gemini.json), and [`hybrid-fresh-hybrid.json`](../evaluation/reports/hybrid-fresh-hybrid.json).

The provider SDK used by the repository is `google-genai==3.12.0` (see `backend/requirements.lock`). A prompt revision identifier, provider temperature, and provider account/billing tier were not recorded in the evaluation metadata. No credential values are included here; the local `.env` is git-ignored.

## Services and data

- **External model service used:** Google Gemini API for the saved Gemini and hybrid evaluations and the earlier hybrid demo. Provider failures are present in the reports.
- **Local services used:** Docker Desktop/Compose, NEDQ containers, and the isolated synthetic reference platform/controller. The Docker E2E and trace-accessibility checks explicitly used local diagnostic mode and made no model requests.
- **External enterprise systems:** none. No SwiftShip, FedEx, or IITM production endpoint was connected. API contract checks used only the local simulator.
- **Data:** synthetic logistics records and injected test faults; no authorised enterprise data or personal records were used.
- **Other providers:** live OpenAI and Ollama calls were not made.

The figures describe only the cited finite runs. Root-cause scoring is a mechanism-term heuristic, not expert adjudication. Do not interpret it as a general accuracy guarantee or infer that a provider was free or billed at a particular tier.
