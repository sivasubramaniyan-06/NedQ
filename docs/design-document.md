# NEDQ — Level 1 Design Summary

## Purpose

Data-platform incidents often appear first as stale data, failed pipelines, latency, or record-count discrepancies, while their cause crosses service and processing boundaries. NEDQ is a read-only investigation workspace: it polls authorised telemetry, tests explanations using registered observations, and presents a diagnosis with traceable evidence and uncertainty. It is an advisory demo, not an automated repair system.

## System design

The React/TypeScript dashboard calls a FastAPI backend. The backend connects to one explicitly configured telemetry base URL through a fixed connector and typed tool registry. A separate synthetic logistics platform publishes service health, metrics, pipeline state, logs, schema history, and reconciliation data. Its fault controller is isolated from NEDQ and exists only to drive local demonstrations and evaluation.

An investigation validates its signal and reads service/dependency context before building competing hypotheses. It repeatedly selects an approved observation, validates its typed arguments and capability, executes a fixed HTTP GET, sanitises and stores the result, and updates hypotheses. The process stops when evidence is sufficient, the remaining registered tools are unhelpful, a budget or timeout is reached, or an operator cancels.

```text
Signal → context and hypotheses → bounded registered GET tools
       → sanitised evidence → citation verification → diagnosis or uncertainty
```

Evidence is persisted with investigation events, tool history, diagnosis, and timestamps. The dashboard exposes the investigation timeline and an Evidence Explorer; the API serves the investigation, events, evidence, and diagnosis separately. A diagnosis citation is accepted only when its identifier belongs to evidence returned in that investigation.

## Modes and monitoring

`local_diagnostic` is deterministic rule-based reasoning, not an LLM. `gemini` uses the configured Google Gemini API for investigation. `hybrid` first establishes local evidence and hypotheses, then asks Gemini to consider alternatives or missing evidence; unsupported conclusions and citations are rejected. Gemini errors remain visible as `provider_unavailable` or explicit degraded hybrid results. There is no silent relabelling of local results as AI. OpenAI and Ollama adapters exist but were not live-verified for this submission.

The backend monitor runs independently of the browser. In autonomous mode, repeated signals start a single investigation per active signal, and the monitor clears its active state after observed recovery. Manual mode reports signals without automatically investigating.

## Safety and boundaries

The registry exposes only fixed read-only telemetry routes with validated inputs, capability checks, time/output limits, and duplicate-call and investigation budgets. NEDQ does not offer arbitrary SQL, shell execution, filesystem access, target-selected URLs, or remediation tools. The demo controller is not configured as a NEDQ tool. Logs and source text are treated as untrusted and sanitised before persistence/display. Provider credentials remain server-side in a git-ignored local environment file.

## Verification and limitations

The final 12-scenario synthetic comparison used frozen engine `a69542e`. Detection was 100% in local, Gemini, and hybrid modes. Heuristic root-cause accuracy was 50.0%, 33.3%, and 58.3%; evidence validity was 100%, 58.3%, and 100%. Gemini recorded five provider-unavailable incident cases and hybrid one degraded fallback. These small results use mechanism-term scoring rather than expert semantic review and do not estimate production performance.

Docker Compose was built and run locally using deterministic mode. All three application containers passed health checks; an autonomous missing-record investigation cited retrieved evidence and the simulated system recovered after the fault was cleared. The backend investigation persisted across restart, while the synthetic reference fixture reseeds on restart. Three Playwright smoke tests and 61 regression tests passed; lint, TypeScript, and production build checks passed.

No external SwiftShip endpoint or real enterprise system was connected. API contract checks against the local simulator do not establish external interoperability. OpenAI and Ollama live execution, production security controls, and durable reference-fixture recovery remain unverified. See [TEST_REPORT.md](../TEST_REPORT.md), [limitations](limitations.md), and [usage declaration](usage-declaration.md). This concise document is intended to fit within the four-page submission limit, subject to the submission template's typography and margins.
