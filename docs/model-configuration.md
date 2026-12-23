# Model Configuration

The default development behavior is local diagnostic mode and requires no model credentials. The UI and report must call this mode by name; do not describe deterministic rules as an LLM investigation. A structured OpenAI provider adapter is present, but real provider execution has not been verified.

Gemini can be configured locally on the backend through the git-ignored `.env` file:

```dotenv
NEDQ_LLM_PROVIDER=gemini
NEDQ_GEMINI_API_KEY=<key stored locally only>
NEDQ_GEMINI_MODEL=gemini-3.5-flash-lite
```

Restart the backend after changing provider configuration. `/api/v1/provider/validate`
must report `reachable=true` before an investigation is described as live Gemini.
The free-tier model `gemini-3.5-flash-lite` was reached successfully in 2026-12-23
validation. Provider-side overload or quota failures remain visible as
`provider_unavailable` and must not fall back silently to local diagnosis.

Configure the implemented OpenAI adapter server-side with:

```dotenv
NEDQ_LLM_PROVIDER=openai
NEDQ_OPENAI_API_KEY=
NEDQ_OPENAI_MODEL=
```

Do not commit key values or return them to the browser. Record the provider, exact model identifier, SDK version, prompt/version identifier, tool count, token counts, and investigation duration when available. If usage metadata is unavailable, report it as unavailable.

Provider output must use a typed schema and cite evidence IDs that exist in the current investigation. Invalid output or provider errors must yield a safe error or an honest partial diagnosis. The current implementation collects deterministic evidence before provider-backed diagnosis synthesis; a dynamic model-driven investigation loop is not verified.

## Hybrid mode

```dotenv
NEDQ_LLM_PROVIDER=hybrid
NEDQ_GEMINI_API_KEY=<key stored locally only>
NEDQ_GEMINI_MODEL=gemini-3.5-flash-lite
```

Hybrid mode always collects evidence and produces a local evidence assessment first.
Gemini may add hypotheses or a diagnosis, but all citations are verified against
retrieved evidence. On Gemini 429, 503, timeout, invalid response, or circuit-open
failure, the investigation explicitly reports degraded mode and continues from the
local assessment.

## Optional Ollama mode

```dotenv
NEDQ_LLM_PROVIDER=ollama
NEDQ_OLLAMA_URL=http://127.0.0.1:11434
NEDQ_OLLAMA_MODEL=<installed local model>
```

Ollama is a separate live local LLM provider, not the deterministic local diagnostic
engine. Its connection and model availability are reported explicitly.

See `docs/usage-declaration.md` for the declaration format and update it with actual versions when a provider is configured and exercised.
