# NEDQ 2.0

NEDQ is a read-only incident intelligence workspace for data platforms. It investigates observed signals using registered telemetry tools, compares evidence, proposes supported remediation options and prepares a versioned advisory for human review.

**NEDQ is advisory only. Approval does not execute changes.** The included logistics platform and fault controller are synthetic local demonstration services.

## Start locally

With Docker and Compose installed:

~~~sh
[ -f .env ] || cp .env.example .env
docker compose up --build -d
docker compose ps
~~~

Open the dashboard at http://localhost:5173. The backend is at http://localhost:8000, reference telemetry at http://localhost:8100, and the separate demo controller at http://localhost:8101. Defaults use deterministic diagnostics and require no model key. See [QUICKSTART.md](QUICKSTART.md) for alternate ports, native setup and shutdown.

## What to explore

- **Live Monitor and Incidents:** inspect observed signals and start an investigation.
- **Investigations and Evidence Explorer:** review retrieved evidence, hypotheses and uncertainty.
- **Agent Control Room:** inspect real specialist transitions, tool usage and decision events.
- **Simulation Lab:** compare supported operations on bounded isolated snapshots.
- **Impact Intelligence:** distinguish observed, potential and unknown impact.
- **Approval Center:** prepare an advisory, inspect blockers, record a decision and export JSON or HTML.

Follow [DEMO_GUIDE.md](DEMO_GUIDE.md) for the silent data failure, low demand and insufficient telemetry demonstrations. The controller is for local synthetic faults only and is never a NEDQ tool.

## Architecture and verification

The React workspace calls FastAPI. A typed registry exposes fixed read-only telemetry routes; the coordinator shares sanitized evidence with specialist reviews. DuckDB runs fixed operations in an ephemeral database. SQLite stores NEDQ's investigations and approval versions.

~~~mermaid
flowchart LR
  UI[Workspace] --> API[FastAPI]
  API --> ORCH[Orchestrator]
  ORCH --> REG[Read-only registry]
  REG --> REF[Reference telemetry]
  ORCH --> EV[Evidence review]
  EV --> PLAN[Advisory options]
  PLAN --> SIM[Isolated DuckDB]
  SIM --> CRIT[Critic and policy]
  CRIT --> GATE[Human decision]
  GATE --> DB[(NEDQ SQLite)]
  CTRL[Separate demo controller] --> REF
~~~

Run project checks with `./scripts/setup` then `./scripts/test`. See [TEST_RESULTS.md](TEST_RESULTS.md) for actual results and unverified paths, and [EVALUATION_REPORT.md](EVALUATION_REPORT.md) for scoring limitations.

## Engineering guides

[Architecture](ARCHITECTURE.md) · [Orchestration](AGENT_ORCHESTRATION.md) · [Tools](TOOLS_AND_CONNECTORS.md) · [Simulation](SIMULATION_DESIGN.md) · [Remediation](REMEDIATION_WORKFLOW.md) · [Safety](SECURITY_AND_SAFETY.md) · [Model usage](MODEL_USAGE_DECLARATION.md) · [Limitations](KNOWN_LIMITATIONS.md) · [Submission checklist](SUBMISSION_CHECKLIST.md)

The [engineering report](ENGINEERING_REPORT.md) summarizes the audit, implementation and verification. The [design summary](docs/design-document.md) is the concise presentation document. [Implementation status](IMPLEMENTATION_STATUS.md) and [development plan](DEVELOPMENT_PLAN.md) track work. Evaluation and audit artifacts are in [evaluation/reports](evaluation/reports/) and [docs/submission](docs/submission/).
