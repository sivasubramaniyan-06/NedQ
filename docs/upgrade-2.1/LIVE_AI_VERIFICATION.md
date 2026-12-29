# Provider verification

The smoke runner uses only synthetic shipment observations and an in-process connector fixture. It leaves the real investigation engine, registered tools, provider adapters, structured validation, option planner and independent critic in place. No application data or model response text is logged. The runner uses existing settings and does not modify credentials or provider selection.

The adapter matrix below records the initial `verify_ai21.py` smoke run. It predates the later live Ollama blind challenge documented after the matrix.

```sh
.venv-level2/bin/python scripts/verify_ai21.py
.venv-level2/bin/python scripts/verify_ai21.py --live --smoke-only
.venv-level2/bin/python scripts/verify_ai21.py --live
```

The first command stays local. The live flag opts into configured endpoints and may consume provider quota. A successful check is required before a larger investigation. Limits per investigation are at most five tool calls, nine model steps, 600,000 reserved tokens, 2,048 output tokens per request and 90 seconds for the engine, further restricted by configuration. The independent critic uses its own structured request if a model is available and budget remains. Remediation options come from the local planner.

| Adapter | SDK | Configured | Connection | Structured live inference | Investigation |
| --- | --- | --- | --- | --- | --- |
| Gemini | google-genai 3.12.0 | Credential and `gemini-3.5-flash-lite` present | HTTP 403 | Unavailable | Skipped after smoke failure |
| Hybrid | google-genai 3.12.0 | Same Gemini settings | Shared failed check | Unavailable | Skipped |
| OpenAI | openai 2.54.0 | Credential present, model unset | Unverified | Unverified | Skipped |
| Ollama | httpx 0.29.0 | Model unset | Unverified | Unverified | Skipped |
| Local diagnostic | Python rules | Available | Local | No LLM | Completed |

Two Gemini validation runs returned unreachable, lasting 2,110.73 ms and 2,058.76 ms. The first tracer monitored httpx, while the installed SDK used httpx2. The corrected second run recorded HTTP 403 on the initial request and both adapter retries. The first run's per-request statuses were unobserved. Both runs recorded zero successful generation responses and no token counts. The HTTP status alone does not establish the reason for denial. No larger provider evaluation was launched after this result.

Local diagnostic mode generated three deterministic hypotheses and retrieved service health, application logs and reconciliation via three registered reads. It completed with two supporting citations and produced filter correction and bounded replay options. The deterministic critic requested more evidence. No fallback, LLM calls or model tokens were recorded in this mode.

These checks do not verify live hypothesis generation, model-selected tools, model interpretation, reasoning or independent LLM criticism. The separately verified [local MiniLM encoder](HUGGINGFACE_SETUP.md) is used solely for historical retrieval.

## Later application-level Ollama verification

A separate seeded blind challenge later used Ollama `qwen3:1.7b` for real structured inference: investigation `inv-19478bac`, 3 provider-reported requests, 8,099 input tokens, and 2,346 output tokens. The backend internal `llm_calls` counter reported 4 and is retained separately from provider usage. The diagnosis cited 20 destination violations under semantic rule R02; isolated simulation recovered all 20 affected records in its snapshot.

The challenge answer was frozen, hidden truth revealed, and a comparison scorecard generated. The independent critic rejected the advisory, so approval remained blocked. This verifies a real local model path, not Gemini generation or a successful human approval.
