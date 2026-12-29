# Provider Verification and Usage

## Status meanings

| Status | Meaning |
| --- | --- |
| `unconfigured` | Required server-side configuration or local artifacts are unavailable. |
| `configured` | Configuration exists, but no current successful verification is recorded. |
| `connected` | The provider's connection/model-list check succeeded. This is not generation evidence. |
| `inference_verified` | A bounded structured model inference succeeded, or MiniLM successfully encoded the synthetic embedding probe. The provider type determines which. |
| `unavailable` / `degraded` | The most recent connection or inference check failed; sanitized error details may be shown. |
| `verification_expired` | The in-memory verification exceeded its 30-minute validity period. |

Verification is bound to a server-generated HMAC of the provider/model/endpoint/configuration and expires after 30 minutes. The HMAC key and raw credential are never returned. A changed model or endpoint requires re-verification. This status is process-local and resets when the backend restarts.

## Distinguish the measurements

- **Model steps** (`llm_calls`) count provider-capable stages inside the investigation engine. A declared no-op selector is excluded.
- **Provider requests** count actual successful requests plus recorded failed requests where available. Retry attempts can make this number differ from model steps.
- **Input/output tokens** are provider-reported values, not estimates. If old records do not have measurements, usage analytics returns unavailable, not zero.
- **Embedding calls** are independent from language-model generation. Hugging Face MiniLM is local embedding inference; it is not a diagnosis-generating LLM. Per-investigation embedding call totals are not currently persisted.
- **Cost** is not derived unless explicit prices are configured. Recorded token totals alone are not an invoice.

The budgets reserve the configured maximum retry attempts before a model step. This bounds worst-case exposure but can reserve more attempts than the provider actually uses. A budget rejection prevents the next model step rather than silently switching provider.

## Safe verification procedure

1. Confirm that the desired provider, model and credential are configured server-side.
2. Use **Test Connection** to check reachability/model listing. Do not report this as an inference test.
3. If authorized and willing to incur any provider charge, explicitly confirm **Test Inference**. The endpoint sends bounded synthetic content, not shipment records or hidden challenge truth.
4. Confirm `inference_verified` and inspect the sanitized result/latency.
5. Only then activate a provider for new investigations. Active investigations keep their captured provider.
6. For actual investigation usage, filter analytics by provider, model, time range and investigation ID; report provider requests, internal model steps and tokens separately.

## Verification recorded before this control-center change

- Gemini model-list/connection checks succeeded for the configured Gemini project, but generation returned HTTP 403 for the tested model identifiers. The response does not identify whether the cause is API enablement, billing, project permissions, key restrictions or policy. No credential was exposed or changed. Live Gemini generation remains unverified until an authorized project owner resolves the provider-side denial.
- Ollama `qwen3:1.7b` completed a real structured inference in the earlier seeded blind challenge `inv-19478bac`: three provider-reported requests, 8,099 input tokens, 2,346 output tokens and a diagnosis citing 20 R02 destination violations. These are historical results for that exact run, not evidence from a new inference in this control-center implementation.
- The previous implementation recorded Hugging Face MiniLM `all-MiniLM-L6-v2` local embedding inference. This confirms an embedding path, not generative diagnosis.
- The newly added control-center routes have not been exercised by the currently running backend process. Restart that process before using the routes. No live provider request was made while implementing them.

See [`LIVE_AI_VERIFICATION.md`](upgrade-2.1/LIVE_AI_VERIFICATION.md) for the prior smoke-run record and [`AI_PROVIDER_MANAGEMENT.md`](AI_PROVIDER_MANAGEMENT.md) for setup.
