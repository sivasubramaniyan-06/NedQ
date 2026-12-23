# NEDQ Architecture

NEDQ is an advisor that observes platform telemetry and produces an evidence-backed incident explanation. The local reference platform is a separate service. NEDQ connects to it through explicit, read-only HTTP routes that are also documented for SwiftShip in [`contracts/swiftship-integration.md`](../contracts/swiftship-integration.md).

```text
Reference platform / SwiftShip
  health, services, dependencies, metrics, logs, pipelines, data quality
                      │ approved GET calls
                      ▼
NEDQ connector → signal detector → bounded investigation → evidence store
                                                │
                                                ▼
                                    FastAPI API + React UI
```

The backend validates an incoming signal, samples relevant sources, records returned observations with source and retrieval metadata, and evaluates competing explanations. Local diagnostic mode uses transparent deterministic rules. A structured OpenAI adapter is implemented for diagnosis synthesis, but live execution is unverified. No inference is made from inaccessible system state.

Investigations are budgeted by time and tool count. Missing or conflicting observations should lead to a partial or insufficient-evidence result. Logs and source strings are untrusted input; they are not instructions. Monitored systems are never modified by NEDQ.

## Current implementation boundary

The initial demo is intentionally a compact Level 1 slice. Treat a component as implemented only when its code is present and verified. Live LLM execution, production authentication, external SwiftShip connectivity, and a full blind benchmark remain unverified until they are run in a configured environment. See [`limitations.md`](limitations.md) and the repository test report for current status.
