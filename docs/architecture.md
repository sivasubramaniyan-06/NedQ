# NEDQ Architecture

NEDQ is a read-only incident advisor. It receives an observed signal, gathers observations using registered tools, tracks competing hypotheses, and reports an evidence-linked diagnosis or an explicit insufficient-evidence result. The reference logistics platform is a separate service. Its demo fault controller is isolated on a separate listener and is used only by an operator or evaluation harness.

```mermaid
flowchart LR
  RP[Reference platform / compatible SwiftShip API]
  HC[Health and capability discovery]
  MON[AutonomousMonitor<br/>manual or autonomous]
  DET[Signal detection<br/>telemetry thresholds, rolling volume, schema change]
  ENG[InvestigationEngine<br/>bounded state machine]
  REG[Typed Tool Registry<br/>registered read-only tools]
  PROV{Provider mode}
  LOCAL[Local deterministic policy]
  OAI[OpenAI structured output + function calling]
  GEM[Gemini structured output + function calling]
  EVID[Evidence and investigation state<br/>SQLite persistence]
  API[FastAPI API + SSE]
  UI[React dashboard]
  CTRL[Separate controller :8101]
  EVAL[Blind evaluation harness]

  RP --> HC --> MON --> DET
  DET -->|signal| ENG
  ENG --> REG -->|fixed GET route| RP
  ENG --> PROV
  PROV --> LOCAL
  PROV --> OAI
  PROV --> GEM
  ENG --> EVID --> API --> UI
  EVAL --> CTRL
  EVAL --> API
  CTRL -. isolated fault command .-> RP
```

The connector uses the operator configured `NEDQ_REFERENCE_URL`, optional server-side `NEDQ_REFERENCE_READ_ONLY_TOKEN`, a fixed route map, a four-second HTTP timeout, no redirects, redaction, and a 24 KB per-tool output cap. The model never receives the configured destination URL as a tool argument. NEDQ performs capability discovery with `GET /api/v1/health`; it only exposes registry tools whose capability names the target advertises. The reference platform advertises capabilities such as `service_health`, `pipeline_runs`, `record_reconciliation`, and `analytics_summary`.

## Investigation state machine

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> validate_signal
  validate_signal --> failed: invalid service or summary
  validate_signal --> classify_incident: valid
  classify_incident --> gather_initial_context
  gather_initial_context --> generate_hypotheses
  generate_hypotheses --> plan_next_action
  plan_next_action --> select_tool: investigate
  select_tool --> execute_tool: registered + schema valid
  select_tool --> plan_next_action: rejected action
  execute_tool --> verify_evidence
  verify_evidence --> update_hypotheses
  update_hypotheses --> reconstruct_timeline
  reconstruct_timeline --> evaluate_sufficiency
  evaluate_sufficiency --> plan_next_action: more useful evidence may exist
  evaluate_sufficiency --> diagnose: stopped / exhausted
  plan_next_action --> diagnose: provider stops
  diagnose --> generate_report
  generate_report --> completed
  generate_report --> insufficient_evidence
  queued --> provider_unavailable: configured provider is unavailable
  gather_initial_context --> cancelled: operator cancellation
  execute_tool --> cancelled: operator cancellation
```

At startup, the engine validates the signal, records service/domain/severity context, reads initial service health and dependency context when those capabilities exist, and generates competing hypotheses. In live AI mode the provider may choose a next action from the strict schemas of registered tools. In local diagnostic mode, a deterministic policy chooses relevant reads based on signal terms and observations. Provider text cannot introduce a new URL, shell command, SQL statement, or unregistered tool.

Defaults are 20 tool calls, 10 model calls, 120 seconds, and two identical calls per investigation. These limits are configurable. Operator cancellation and source/provider timeouts are handled in the engine. Provider failure produces `provider_unavailable`; it does not silently relabel the run as local mode.

## Providers

The provider factory supports:

- `local_diagnostic`: deterministic hypotheses, tool selection, and rules. It does not call a model.
- `openai`: official OpenAI SDK, structured Pydantic output, and function selection over registered tools.
- `gemini`: official Google Gen AI SDK, structured output, and function declarations; automatic SDK tool execution is disabled.
- `provider_unavailable`: missing configuration, unsupported provider name, or a provider failure.

Configure a live provider with `NEDQ_LLM_PROVIDER=openai` plus `NEDQ_OPENAI_API_KEY` and `NEDQ_OPENAI_MODEL`, or `NEDQ_LLM_PROVIDER=gemini` plus `NEDQ_GEMINI_API_KEY` and `NEDQ_GEMINI_MODEL`. No live API key is configured or live provider request verified in the current workspace. `GET /api/v1/provider` reports configuration state; `POST /api/v1/provider/validate` performs a real provider check and must only be used when an authorised key is configured.

## Evidence and diagnosis

```mermaid
flowchart LR
  CALL[Validated tool call] --> SRC[Fixed configured source GET]
  SRC --> CLEAN[Redaction + output-size bound]
  CLEAN --> REC[Evidence record<br/>id, source, tool, time, summary, raw]
  REC --> HYP[Hypothesis update<br/>support, contradiction, gaps]
  HYP --> CHECK[Evidence ID and causal-chain validation]
  CHECK --> REPORT[Diagnosis<br/>confidence band, evidence IDs, uncertainty]
  CHECK -->|unknown evidence ref| GAP[Reject reference / downgrade confidence]
```

Evidence records retain an identifier, source route, tool name, retrieval time, sanitised payload and summary. Providers receive sanitised, size-bounded state; external log/source text is explicitly untrusted. The state validator rejects hypothesis and diagnosis references not present in that investigation. A non-insufficient diagnosis without a supporting evidence ID is downgraded to insufficient evidence; causal-chain steps without supporting IDs become uncertain. The local `verify_evidence_consistency` tool checks evidence membership and source/time coverage, not semantic proof.

## Monitoring and persistence

The API lifespan starts a backend monitor that polls telemetry independently of browser activity. `manual` is the default mode: it observes and lists signals but does not automatically start investigations. In `autonomous` mode it starts one investigation for an active signal, uses the configured sample gate except for critical, pipeline, and reconciliation signals, and clears deduplication after recovery. Monitoring also observes record-count growth against a rolling baseline and new schema versions. `POST /api/v1/monitor/mode` changes NEDQ's own monitor setting; it does not write to the monitored platform.

Investigation state, events, evidence and reports are persisted in local SQLite. The local reference platform also uses SQLite. PostgreSQL deployment is not implemented. The NEDQ API exposes investigation reads, cancellation, provider status, monitor status and event streaming. There is no remediation endpoint or worker.

## Verification boundary

The local reference API has not been tested against an external SwiftShip deployment. No provider key is configured. The blind evaluation artifact currently says 0 scenarios executed. Docker/Compose readiness remains pending until the parent run verifies it. See [`evaluation.md`](evaluation.md) and [`limitations.md`](limitations.md).
