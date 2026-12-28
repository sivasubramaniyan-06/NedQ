# NEDQ 2.0 engineering report

## Audit and architecture

The starting branch `nedq-agent-upgrade` at `53f2250` was clean. Its 61 baseline tests, lint, typecheck and build passed. It already provided FastAPI, React, SQLite, a read-only telemetry registry, a synthetic reference platform, a separate controller, monitoring, provider adapters and evaluation. The existing Level 2 patch was inspected for compatibility; the implementation extends the existing interfaces with typed, bounded behavior.

The Python investigation engine remains the orchestration runtime. It selects registered reads, tracks hypotheses and evidence, and supplies shared state to specialists. The new coordinator records real transitions, runs independent analyses in parallel, checks evidence scope and prepares an advisory automatically. A separate structured critic request is available for configured live providers. The human gate records decisions in NEDQ SQLite only.

## Implementation

- Detection and evidence: elapsed window volume baselines, reconciliation, scoped evidence comparison, explicit abstention and dependency impact.
- Remediation: evidence linked alternatives, risks, prerequisites, validation, rollback considerations, version history and backend approval checks.
- Simulation: eight typed operations in ephemeral DuckDB with external access disabled; incomplete snapshots return unavailable.
- Workspace: Agent Control Room with progress events, Simulation Lab, Impact Intelligence and Approval Center with downloads.
- Evaluation: separate synthetic development and held out fixtures; executable policy and simulation checks.

Changes span `backend/app`, `backend/tests`, `reference-platform`, `frontend`, `evaluation/runner`, `scripts` and the guides and artifacts in `docs`. The added Python dependency is DuckDB 1.5.6, pinned in the lockfile. Existing React, TypeScript, FastAPI, SQLite and provider SDKs are retained.

## Verification

The local run used Python 3.12 and deterministic diagnostics with no model calls or tokens. Mock provider tests exercise structured criticism and failure handling; no live Level 2 model was tested. See [test results](TEST_RESULTS.md) and [evaluation](EVALUATION_REPORT.md). Detection was 23/24; mechanism text classification was 16/24, below the 85% target. Citation membership was 42/42. None of 72 invalid approval attempts succeeded.

The live synthetic demo verified automatic investigation, two isolated simulations, approval without a target change, and controller recovery. Low demand and incomplete evidence produced blocked advisories. [Demo guide](DEMO_GUIDE.md) gives the steps; [quickstart](QUICKSTART.md) gives startup commands.

## Readiness

The local demo is ready for review. Mechanism accuracy remains below target, semantic causality requires human review, and live model criticism and Compose startup require verification in an authorized environment. Docker configuration validated, but its daemon was unavailable. The system has no production connector or production identity controls. See [limitations](KNOWN_LIMITATIONS.md) and [submission checklist](SUBMISSION_CHECKLIST.md).
