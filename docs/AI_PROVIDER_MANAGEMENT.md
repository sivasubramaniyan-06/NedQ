# AI Provider Management

The Provider & Usage Control Center manages **server-configured** AI providers. It does not accept API keys in the browser. Credentials stay in the backend environment, and the dashboard displays only provider/model status and sanitized errors.

## Enable administrator controls

1. Set a strong `NEDQ_ADMIN_PASSWORD` in the backend's local environment. Do not commit `.env` or put credentials in source control.
2. Restart the backend so its process loads the new environment setting.
3. Open the dashboard's **Usage** page and unlock controls with the administrator password.

The API accepts administrator sessions only from a loopback client with a trusted local dashboard origin. Sessions expire after 30 minutes; the token is held in frontend memory and logout removes it. Login attempts are rate-limited. If `NEDQ_ADMIN_PASSWORD` is absent, the page remains read-only.

## Provider setup and routing

Configure provider credentials and endpoints in backend environment variables:

| Provider | Environment configuration |
| --- | --- |
| Gemini | `NEDQ_GEMINI_API_KEY`, `NEDQ_GEMINI_MODEL` |
| OpenAI | `NEDQ_OPENAI_API_KEY`, `NEDQ_OPENAI_MODEL` |
| Ollama | `NEDQ_OLLAMA_URL`, `NEDQ_OLLAMA_MODEL` |
| Hybrid | Gemini environment settings; the configured hybrid adapter supplies its local deterministic behavior when appropriate |
| Local deterministic | Built in; requires no credential or model |
| Hugging Face MiniLM | Local embedding artifacts/dependencies, configured independently from the generative provider |

The dashboard can list configured provider models, validate model availability, test a short structured inference using synthetic input, activate a model for **new** investigations, and roll back to the previous in-process selection. Cloud activation requires an explicit paid-provider confirmation. The inference test also requires explicit confirmation and can consume quota.

An investigation captures its provider/model when it starts. A later provider change affects new runs and does not change an active investigation. Selection and policy updates are process-memory-only; set the environment for durable defaults after restart. API credentials themselves are never editable through the dashboard.

## Budgets and policies

The administrator can set:

- Maximum model-capable workflow steps.
- Maximum **reserved provider attempts**, total/input/output token budgets, and read-only tool calls.
- Investigation timeout, provider retries and provider timeout.
- Cloud inference enablement.

Before each model step, the engine reserves the configured retry ceiling (`retry_count + 1`) against the provider-attempt budget and token budgets. This is intentionally conservative: unused retries still consume reserved capacity, so a run can stop before the number of actual HTTP requests reaches the configured ceiling. Model steps are not provider HTTP requests; a step may cause retries, and actual successful/failed requests are reported separately when measured.

An optional USD cost ceiling works only when input and output prices are explicitly configured server-side. No default price is inferred from provider/model names. Provider verification and usage are operational measurements, not billing statements.

## Control Center API

The backend exposes:

- `GET /api/v1/provider-control/providers` and authenticated model discovery under `/providers/{provider_id}/models`.
- Authenticated connection and inference checks under `/providers/{provider_id}/connection-test` and `/inference-test`.
- Authenticated activation/rollback under `/active` and `/rollback`.
- Read-only policies and usage analytics; authenticated `PUT /policies`.
- Administrator session creation and deletion under `/api/v1/admin/session`.

All routes use the configured local NEDQ backend; the model discovery target comes from server configuration, not browser-supplied URLs. See [`PROVIDER_VERIFICATION.md`](PROVIDER_VERIFICATION.md) for interpretation and current verification status.

## Current limitation

These source changes were not loaded into the already-running backend process. Restart the backend before using the new API routes. The current environment has no newly performed Gemini/Ollama generation test from this implementation. The previous recorded Qwen3 blind challenge remains evidence for that earlier run; it is not a fresh verification of this control center.
