# Agent orchestration

NEDQ extends the existing Python investigation state machine. The engine owns tool selection, budgets, cancellation and evidence persistence. The Level 2 coordinator records role transitions and reviews shared evidence without requiring a second orchestration runtime. Parallel specialist analysis uses the same investigation record; the control room shows recorded transitions and tool counts.

| Role | Input | Output and boundary |
| --- | --- | --- |
| Detection | Observed signal and monitor telemetry | Signal state; repeat suppression belongs to the monitor |
| Log investigation | Retrieved logs, pipeline errors, deployments | Counts and recurring messages with evidence IDs |
| Data quality | Retrieved reconciliation, quality and schema observations | Differences and cited observations |
| Dependency and impact | Diagnosis and retrieved dependency edges | Confirmed count differences, reachable services and unknowns |
| Root cause | Signal, hypotheses and registered tool results | Diagnosis or explicit insufficient evidence |
| Remediation planning | Completed diagnosis and supporting observations | Distinct advisory options with prerequisites, risks, validation and rollback |
| Simulation | Supported option and bounded snapshot | Isolated measurements, assumptions and limitations, or unavailable |
| Independent critic | Diagnosis, evidence scope, options and simulation | Separate critique when a supported model is configured; deterministic policy checks always apply |
| Approval package | Validated outputs | Versioned advisory and human decision only |

The engine's configured time, tool, model and duplicate-call budgets constrain investigation. A tool failure does not create evidence. The critic may request evidence or reject a recommendation; an advisory must satisfy backend policy before approval. Deterministic checks are labeled as such. See [TOOLS_AND_CONNECTORS.md](TOOLS_AND_CONNECTORS.md) for available reads and [REMEDIATION_WORKFLOW.md](REMEDIATION_WORKFLOW.md) for the gate.

The system records concise decision events and evidence references, not private model reasoning. An event indicates a real state transition; it does not establish that a live model was called.
