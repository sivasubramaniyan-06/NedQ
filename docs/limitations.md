# Limitations and Verification Status

This file must track the current repository state. At the time of initial documentation, implementation and verification are in progress.

- The reference platform is a development fixture, not a production logistics platform.
- NEDQ and the reference platform use local SQLite persistence in this demo, rather than the recommended PostgreSQL deployment target.
- The local diagnostic mode is not a general-purpose LLM and may not identify unfamiliar causes without relevant telemetry and rules.
- The structured OpenAI provider adapter is implemented, but live OpenAI execution remains unverified. Gemini live connection and investigation calls have been observed, while provider 429/503/outage behavior can enter provider-unavailable or hybrid degraded fallback states.
- Hybrid mode is not guaranteed to outperform local mode; it can increase latency and token usage and may receive provider failures. It preserves local evidence and explicitly labels degraded fallback.
- The connector supports an optional server-side read-only bearer token via `NEDQ_REFERENCE_READ_ONLY_TOKEN`, but a contract does not prove interoperability with a separately implemented SwiftShip service. No live SwiftShip connection has been tested; verify endpoint compatibility and read-only permissions in an authorised test environment.
- Confidence is an explanation aid, not a calibrated probability, unless calibration is demonstrated by evaluation.
- The small local smoke harness has run on 3 scenarios in local diagnostic mode: detection 3/3, root-cause keyword match 2/2 incident cases, and valid evidence references 2/2 incident cases. This is not a held-out benchmark, and confidence is not calibrated. See `evaluation/reports/latest.json` for the run.
- Production hardening may still require authentication, durable job recovery, retention policy, rate controls, monitoring, and deployment-specific network restrictions.
- Docker daemon startup was unavailable in this environment. Compose syntax validates, but containers were not started by a live daemon run.
- The local reference platform exposes the SwiftShip contract route inventory, but no authorized external SwiftShip endpoint was connected. External payload, auth, pagination, and write-prohibition behavior remain unverified.

Update this file with observed concrete blockers and remove obsolete statements after verification.
