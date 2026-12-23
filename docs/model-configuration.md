# Model Configuration

The default development behavior is local diagnostic mode and requires no model credentials. The UI and report must call this mode by name; do not describe deterministic rules as an LLM investigation. A structured OpenAI provider adapter is present, but real provider execution has not been verified.

Configure the implemented OpenAI adapter server-side with:

```dotenv
NEDQ_LLM_PROVIDER=openai
NEDQ_OPENAI_API_KEY=
NEDQ_OPENAI_MODEL=
```

Do not commit key values or return them to the browser. Record the provider, exact model identifier, SDK version, prompt/version identifier, tool count, token counts, and investigation duration when available. If usage metadata is unavailable, report it as unavailable.

Provider output must use a typed schema and cite evidence IDs that exist in the current investigation. Invalid output or provider errors must yield a safe error or an honest partial diagnosis. The current implementation collects deterministic evidence before provider-backed diagnosis synthesis; a dynamic model-driven investigation loop is not verified.

See `docs/usage-declaration.md` for the declaration format and update it with actual versions when a provider is configured and exercised.
