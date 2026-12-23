# NEDQ Release Audit

## Executed local demonstration

- Healthy baseline: reconciliation source 128, analytics 128, no missing/duplicate/difference.
- Missing-record fault: 148 source records, 102 analytics records, 46 missing records.
- Autonomous monitor: opened investigation `inv-8e6cb7e6` for reconciliation.
- Hybrid investigation: completed with 4 tool calls and 7 model calls.
- Provider usage: 43,913 input tokens and 3,056 output tokens observed.
- Diagnosis: missing records in reconciliation.
- Supporting evidence: `ev-d3adfb2a1c456212`, returned by `reconcile_records`.
- Recovery: reset reconciliation returned 92/92 matched and monitor active signals cleared.

This was a synthetic reference-platform run. It is not a production enterprise diagnosis.

## Provider mode

- Active local application mode: hybrid.
- Gemini model: `gemini-3.5-flash-lite`.
- Hybrid provider fallback is explicit and leaves evidence-backed local diagnosis available.
- Provider 429/503/timeouts/invalid structured responses are handled with bounded retries and a circuit breaker.
- OpenAI live integration and Ollama runtime availability remain unverified.

## Deployment and integration

- Docker Compose configuration is valid.
- Docker daemon startup was unavailable, so no Compose containers were started.
- All four native local listeners were reachable.
- The local reference platform returned HTTP 200 for 13 SwiftShip contract route inventory checks.
- No external SwiftShip endpoint or authorized external credential was configured.
- External auth, pagination, payload compatibility, and write-prohibition behavior remain unverified.

## Security

- `.env` is gitignored.
- No credential value was written to tracked files or printed.
- The reference controller is separate from NEDQ and loopback-only.
- NEDQ tools use fixed GET routes, schemas, capability checks, output limits, and no redirects.
- The diagnostic agent has no SQL, shell, deployment, remediation, or write tool.
