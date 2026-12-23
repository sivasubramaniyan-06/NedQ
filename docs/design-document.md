# NEDQ Design Summary

## Problem and solution

Data platform failures can first appear as a latency, pipeline, data freshness or record-reconciliation anomaly while their cause spans dependencies, schemas and processing stages. NEDQ is an advisory framework that reads authorised platform telemetry and returns an incident explanation linked to retrieved observations. It never performs remediation.

## Architecture and investigation

The FastAPI backend starts a telemetry monitor and exposes an investigation API to the React UI. NEDQ uses one configured target base URL and a static connector map. At investigation start it discovers target capabilities from `GET /api/v1/health`, validates the signal, reads initial service/dependency context, and creates competing hypotheses. It then repeats a bounded plan → select → read → verify → update loop until evidence is sufficient, no useful registered observation remains, a budget ends, a provider fails, or an operator cancels.

```mermaid
flowchart TD
  S[Signal] --> V[Validate and classify]
  V --> C[Read initial service and dependency context]
  C --> H[Create competing hypotheses]
  H --> P{Plan next evidence query}
  P --> A[Validate tool name and arguments]
  A --> R[Execute fixed read-only connector tool]
  R --> E[Sanitise, bound and register evidence]
  E --> U[Update hypotheses and timeline]
  U --> Q{Enough evidence or stop condition?}
  Q -->|No| P
  Q -->|Yes / budget / unavailable| D[Diagnose with citations and missing information]
```

Every external tool is a typed `ToolSpec` mapped to a fixed HTTP GET route. Pydantic rejects extra or invalid arguments. The registry requires `target.read`, checks advertised capabilities, limits time and output, redacts sensitive text, and records evidence metadata. Providers receive only registered tool schemas. The engine validates evidence IDs after provider output and reports insufficient evidence if a causal claim has no supporting retrieved reference.

## Runtime modes

`local_diagnostic` is the default and uses deterministic rules for hypotheses and tool selection. It is not a language model. `openai` and `gemini` providers support structured outputs and dynamic selection among registered read-only tools. Missing credentials or provider errors produce `provider_unavailable`; there is no quiet fallback. Provider code is present, but there is no live key or real provider run verified in the current workspace.

## Monitoring

The monitor polls platform signals independently of the browser. The default mode is `manual`, which detects and lists signals without auto-starting investigations. `autonomous` mode starts one investigation per signal activation after a sample gate, with critical, pipeline and reconciliation signals allowed to bypass the gate. It removes active deduplication when the signal clears. NEDQ also watches rolling source-count growth and schema version changes.

## Safety

```mermaid
flowchart LR
  OP[Operator / NEDQ monitor] --> N[NEDQ]
  N -->|only registered GET calls| T[Configured telemetry target]
  MODEL[OpenAI / Gemini or local rules] -->|tool proposal from registry only| N
  CTRL[Isolated reference controller] -.->|demo faults only| REF[Local reference platform]
  N -. no route or credential .-> CTRL
```

No arbitrary SQL, shell execution, file access or user-supplied destination is exposed as an investigation tool. The separate reference controller is not in NEDQ's connector routes and is not given to the provider. Logs and source text are untrusted data. The application is read-only with respect to investigated systems and has no remediation executor.

## Evaluation and current limits

The evaluator stores expected conditions separately in 12 core and 3 held-out JSON scenarios. It controls only the isolated reference fixture, invokes NEDQ through HTTP, and scores signal detection, evidence references, tool coverage, source shape, uncertainty and runtime. The latest report is `not_run` with 0 executed HTTP scenarios; mock tests are not counted as diagnostic results. It cannot independently observe NEDQ's outbound telemetry HTTP verbs.

The workspace has not been tested against a live SwiftShip system, no live OpenAI/Gemini request has been made, and Docker validation remains pending. Local persistence is SQLite; external auth uses an optional server-side bearer token. This document is concise enough for a four-page submission layout.
