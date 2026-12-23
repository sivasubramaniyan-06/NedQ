# Security and Read-Only Operation

NEDQ is an advisory investigation service. Runtime tools read from the configured target and cannot mutate it.

## Enforced boundaries

- The connector accepts one explicitly configured HTTP(S) base URL. Investigation arguments never choose a URL.
- Registered tools map to fixed `GET` endpoints. Tool input is validated against a Pydantic schema before execution.
- Redirects are disabled. Tool permissions and target capabilities are checked outside the model.
- Tool calls have time, response-size, investigation-count, and duplicate-call limits.
- The investigation agent has no SQL, shell, filesystem, remediation, restart, deploy, or reference-controller tool.
- Tool results and model prompts are sanitized. Evidence is persisted with source, retrieval time, and a stable ID.
- The separate reference fault controller is bound to loopback by Compose and is never configured as an NEDQ target.

## Credentials and data

Keep `NEDQ_OPENAI_API_KEY`, `NEDQ_GEMINI_API_KEY`, and `NEDQ_REFERENCE_READ_ONLY_TOKEN` in the backend environment. Do not commit `.env`, controller tokens, or provider keys. Provider credentials are not sent to the browser or included in model context.

The reference platform generates synthetic shipment identifiers and broad region labels. Persisted evidence can contain target telemetry, so use an authorised test target, limit access to the SQLite file, and apply the target organisation's retention policy. NEDQ redacts common bearer, API key, password, token, and email patterns; target-specific personal data may require additional connector redaction.

## Local test controller

`REFERENCE_CONTROL_TOKEN` authorises only the local demo controller on port 8101. Keep that port loopback-only and never put the token in NEDQ configuration. The controller can change/reset only the isolated reference fixture.

## Reporting an issue

Do not include credentials or unredacted production logs in bug reports. Share a minimal synthetic reproduction and the sanitised evidence IDs instead.
