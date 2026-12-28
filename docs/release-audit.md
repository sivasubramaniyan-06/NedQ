# NEDQ Release and Submission Audit

## Docker demonstration

The Docker Compose stack was built and run locally on 2026-12-23. Existing host services occupied the default ports, so the test used loopback ports 5180 (frontend), 8001 (NEDQ API), 8102 (reference telemetry), and 8103 (separate demo controller). Existing listeners and unrelated containers were not stopped. Frontend, backend, and reference-platform containers all passed health checks; the frontend API proxy and backend-to-reference connection returned successfully.

The run explicitly selected `local_diagnostic` and autonomous monitoring. The healthy reconciliation matched. A synthetic `missing_records` fault triggered investigation `inv-c213ffae`; the diagnosis reported two missing records, completed after eight registered-tool calls, returned eight evidence records, and cited two IDs from those records. Clearing the fault restored reconciliation and cleared active monitor signals. No Gemini/OpenAI/Ollama call was made in this Docker test.

The backend investigation remained available after backend-container restart. On 2026-12-24, the investigation, event, evidence, and diagnosis API routes each returned HTTP 200 for this saved investigation: 29 events, 8 evidence records, and 2/2 supporting citations resolved. A credential-pattern scan of the returned trace found no matches. The synthetic fixture itself reseeds at reference-process startup; its volume is mounted, but fixture rows are not durable. See [TEST_REPORT.md](../TEST_REPORT.md).

## Separate hybrid demonstration and provider evaluation

An earlier local synthetic hybrid investigation completed with four tool calls, seven model/provider calls, 43,913 input tokens, and 3,056 output tokens. It identified missing records and cited retrieved reconciliation evidence. These measurements belong to that host-process demo; they are not the Docker local-mode run.

The latest independent frozen-engine comparison is `evaluation/reports/hybrid-fresh-comparison.md` and uses engine `a69542e`. Across 12 scenarios per mode, root-cause accuracy was 50.0% local, 33.3% Gemini, and 58.3% hybrid. Direct Gemini recorded five provider-unavailable incident cases; hybrid recorded one persisted degraded fallback. All modes detected 100% of cases, but these synthetic metrics use heuristic root-cause matching and do not establish production accuracy. Exact tokens, provider requests, and registered-tool counts are in [usage declaration](usage-declaration.md).

## External integration and security

- No external SwiftShip service or authorised enterprise endpoint was connected. Local route-contract checks establish route shape only, not external interoperability.
- Gemini `gemini-3.5-flash-lite` was live-validated and used in saved evaluation runs. OpenAI and Ollama live calls remain unverified.
- `.env` is gitignored. Provider credentials are server-side; none are included in saved reports or this audit.
- The reference fault controller is separate from NEDQ. Investigations use typed, fixed read-only telemetry tools; no SQL, shell, write, or remediation tool is exposed.
- Docker bindings used for the demonstration were loopback-only. Production authentication, networking, retention, and availability controls remain deployment responsibilities.
