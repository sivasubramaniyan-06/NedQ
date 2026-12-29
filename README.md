<p align="center">
  <img src="docs/assets/readme/nedq-banner.svg" alt="NEDQ — evidence-led incident investigation" width="100%">
</p>

<p align="center">
  <a href="https://www.python.org/"><img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white"></a>
  <a href="https://fastapi.tiangolo.com/"><img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white"></a>
  <a href="https://react.dev/"><img alt="React" src="https://img.shields.io/badge/UI-React-149ECA?logo=react&logoColor=white"></a>
  <a href="https://www.typescriptlang.org/"><img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white"></a>
  <a href="https://duckdb.org/"><img alt="DuckDB" src="https://img.shields.io/badge/Simulation-DuckDB-FFF000?logo=duckdb&logoColor=black"></a>
  <a href="https://ollama.com/"><img alt="Ollama" src="https://img.shields.io/badge/Local%20inference-Ollama-111111?logo=ollama&logoColor=white"></a>
</p>

<p align="center">
  <strong>Investigate incidents with retrieved evidence, explicit uncertainty, and safe simulation—not production write access.</strong>
</p>

**NEDQ** is a read-only platform incident investigation prototype. It collects bounded telemetry from an explicitly configured reference system, builds traceable evidence, checks shipment data against a versioned semantic contract, and prepares an advisory for human review. A local deterministic mode works without provider credentials; optional model providers can assist with structured investigation and independent review.

> **Scope:** NEDQ 2.1 is a synthetic-data demonstration and evaluation prototype, not a production incident-management product. Its logistics rules and conversion values are demonstration contracts, not universal business rules.

<p align="center">
  <img src="docs/submission/screenshots/01-overview.png" alt="NEDQ overview dashboard with incident and service health summaries" width="100%">
</p>

## Contents

- [What it does](#what-it-does)
- [Architecture and safety boundaries](#architecture-and-safety-boundaries)
- [Investigation specialists](#investigation-specialists)
- [Semantic integrity and incident memory](#semantic-integrity-and-incident-memory)
- [Digital Twin simulation](#digital-twin-simulation)
- [Blind Judge Challenge](#blind-judge-challenge)
- [Verified results and limitations](#verified-results-and-limitations)
- [Quick start](#quick-start)
- [API and configuration](#api-and-configuration)
- [Dashboard gallery](#dashboard-gallery)
- [Project layout](#project-layout)
- [Security notes](#security-notes)
- [Contributing and reuse](#contributing-and-reuse)
- [Acknowledgements](#acknowledgements)

## What it does

| Capability | What NEDQ does | Boundary |
| --- | --- | --- |
| Incident monitoring | Tracks configured signals and service health; opens scoped investigations. | Synthetic reference platform in this repository; external targets need an explicitly configured connector. |
| Evidence collection | Uses typed, validated tools mapped to fixed read-only HTTP routes. Each result retains source, retrieval time, query summary, and evidence ID. | No model-generated URL, SQL, shell command, or target-side write. |
| Multi-specialist investigation | Runs 11 typed specialist roles over shared investigation state and evidence. | Roles are workflow responsibilities, not 11 independent AI models. |
| Semantic integrity | Compares complete, time-aligned source and processed shipment snapshots against exact versioned rules. | Missing or incomplete evidence is reported as unavailable/uncertain, not silently treated as clean. |
| Incident memory | Retrieves reviewed historical leads using local MiniLM embeddings when installed, or a clearly identified keyword fallback. | Memory is contextual precedent, not proof for the current diagnosis. |
| Digital Twin | Evaluates registered transformations against a bounded in-memory snapshot using DuckDB. | Simulation is isolated; it does not execute a repair on the monitored system. |
| Human review | Packages recommendations, simulation results, evidence, and an independent critic result for approval. | Approval is gated; the prototype does not carry out target remediation. |
| Blind challenge | A separate local console creates synthetic faults, freezes diagnoses, reveals hidden expectations, and produces comparison scorecards. | A local demo/evaluation workflow, not a security boundary against a host administrator. |

The dashboard has **17 views**: Overview, Live Monitor, Semantic Integrity, Incidents, Investigations, Evidence Explorer, Dependency Map, Agent Control Room, Incident Memory, Simulation Lab, Impact Intelligence, Approval Center, Evaluation, Demo Mode, Connected Systems, Usage, and Settings.

### Why counts alone are not enough

The synthetic challenge includes a semantic corruption that preserves the shipment count and identities. NEDQ therefore checks record meaning as well as aggregate volume.

```mermaid
flowchart LR
    A["Source shipments: 100"] --> B["Processed shipments: 100"]
    B --> C["Counts and identities match"]
    C --> D["Semantic contract checks field values"]
    D --> E["R02 flags incorrect destination mappings"]
    E --> F["Evidence-backed diagnosis and isolated simulation"]
```

## Architecture and safety boundaries

The reference platform models a shipment API, source records, a simulated ingestion/transformation stage, processed analytics records, and telemetry endpoints. These are logical parts of one synthetic reference service; the repository does not claim to run a separate production ingestion-worker fleet.

```mermaid
flowchart LR
    subgraph Reference["Synthetic reference platform"]
        Source["Shipment source records"]
        Transform["Simulated ingestion and transformation"]
        Analytics["Processed analytics records"]
        Telemetry["Telemetry API"]
        Source --> Transform --> Analytics
        Source --> Telemetry
        Analytics --> Telemetry
    end

    subgraph NEDQ["NEDQ application"]
        Dashboard["React dashboard"]
        API["FastAPI investigation API"]
        Registry["Validated tool registry"]
        Evidence["Evidence and investigation store"]
        Orchestrator["Specialist workflow"]
        Memory["Reviewed incident memory"]
        Dashboard --> API --> Orchestrator
        Orchestrator --> Registry
        Orchestrator --> Evidence
        Orchestrator --> Memory
    end

    subgraph Isolated["Isolated analysis"]
        Snapshot["Bounded evidence snapshot"]
        Twin["Ephemeral DuckDB simulation"]
        Snapshot --> Twin
    end

    Model["Optional configured model provider"]
    Human["Human reviewer"]
    Console["Separate blind challenge console"]

    Telemetry -->|"fixed GET routes only"| Registry
    Evidence --> Snapshot
    Orchestrator -. "structured requests when configured" .-> Model
    Dashboard --> Human
    Human -->|"review / approval decision"| API
    Console -->|"synthetic scenario and neutral signal"| Reference
    Console -->|"start and compare investigation"| API
```

**Evidence flow:** every diagnosis claim must cite evidence returned by a registered tool. Tool inputs are schema-validated and bounded; the connector supplies the destination and fixed route. Logs and telemetry are treated as untrusted text, redacted before persistence/display, and never treated as instructions.

**Storage separation:** NEDQ's SQLite database stores investigations, evidence, review packages, and memory metadata. The reference platform owns its own synthetic data store. A Digital Twin run uses an isolated, temporary DuckDB snapshot. The challenge console keeps hidden expected results separate from the neutral signal sent to NEDQ at the application level; this is intended for a local demo, not adversarial isolation from the machine owner.

### Technology stack

Versions below are those recorded in the NEDQ 2.1 verification environment; project manifests define compatible ranges where applicable.

| Layer | Technology | Verified version / role |
| --- | --- | --- |
| Runtime | Python | 3.12.14 in the recorded environment; backend requires Python 3.11+. |
| API | FastAPI, Uvicorn, Pydantic | 0.169.0, 0.58.0, and 2.14.4; typed HTTP API and validation. |
| Dashboard | React, TypeScript, Vite | 18.3.1, 5.7.3, and 6.4.6. |
| Local persistence | SQLite | 3.53.4 for NEDQ-owned records. |
| Simulation | DuckDB | 1.5.6 for temporary, bounded simulation snapshots. |
| Local investigation model | Ollama `qwen3:1.7b` | Verified structured inference in the seeded challenge described below. |
| Historical retrieval | Hugging Face MiniLM ONNX + ONNX Runtime | Pinned `all-MiniLM-L6-v2`; local CPU embeddings when optional artifacts are installed. |
| Packaging and checks | Docker Compose, pytest, Playwright, Ruff, ESLint | Local packaging, backend/browser tests, and lint/type/build checks. |

## Investigation specialists

The workflow records 11 typed roles in the investigation timeline. Evidence specialists share retrieved observations; the log, data-quality, and dependency analyses can run concurrently. A configured provider may be used for root-cause reasoning and independent review, but the deterministic local mode does not make model calls.

| Specialist | Inputs and approved tools | Output | Execution |
| --- | --- | --- | --- |
| Detection | Signal plus scoped reconciliation/count observations; no direct target tool. | Incident classification or insufficient evidence. | Deterministic evidence checks. |
| Log investigation | Retrieved application logs, pipeline errors/runs, and deployments; read-only registry tools. | Log observations and evidence references. | Deterministic parsing of retrieved evidence. |
| Data quality | Reconciliation, counts, snapshots, freshness, quality, schema, and time-window observations. | Data mismatches and evidence references. | Deterministic comparisons. |
| Dependency impact | Retrieved service dependencies and health. | Confirmed, potential, estimated, or unknown impact categories. | Deterministic dependency/impact analysis. |
| Root cause | Signal, hypotheses, and evidence; may request registered target reads. | Diagnosis, causal chain, confidence, and evidence citations. | Deterministic local diagnosis or configured structured model assistance. |
| Remediation planning | Diagnosis and supporting evidence; no target write tool. | Bounded options, prerequisites, risks, and validation guidance. | Local planner. |
| Simulation | Bounded snapshot and a registered operation through `duckdb_simulate`. | Measurements and a simulation result. | Deterministic, isolated transformation and validation. |
| Independent critic | Diagnosis, evidence review, options, and simulations. | Accepted, rejected, needs-evidence, or unavailable review. | Deterministic checks plus an optional independent model request. |
| Approval package | Reviewed advisory and critic status. | Versioned package and review state. | Server-side approval policy and persistence. |
| Semantic integrity | Complete, bounded snapshot via `get_record_snapshot`. | Contract findings, affected fields/records, uncertainty, and evidence IDs. | Exact deterministic contract checks. |
| Incident memory | Sanitized diagnosis/options via `lookup_leads`. | Similar reviewed historical leads. | Local MiniLM embeddings or keyword fallback; not an LLM diagnosis. |

The registry currently exposes read-only tools for service health, dependencies, metrics, error rates, logs, pipeline status/runs/errors, schema, record counts/snapshots, reconciliation, freshness, quality, deployments, time-window comparison, and local evidence-consistency review. The per-investigation budgets and available tools are enforced by the backend.

## Semantic integrity and incident memory

### Semantic integrity

The `logistics-v1` contract checks exact shipment invariants, including regional destination mapping (R02), route endpoints, currency and weight conversion, valid status transitions, timestamps, and line-total aggregation. For example, R02 maps North to Delhi, South to Chennai, East to Kolkata, and West to Mumbai. These values are specific to the synthetic reference data.

The semantic report requires a complete, aligned snapshot with unique matched shipment IDs and a bounded time window. It reports affected counts, fields, regions, examples, and evidence IDs. A distribution shift alone is treated as a warning; it does not establish data corruption.

### Incident memory

When installed, memory uses the pinned Hugging Face `sentence-transformers/all-MiniLM-L6-v2` ONNX export (384-dimensional vectors) with local CPU inference and an exact SQLite cosine scan. Model files are downloaded during setup, hash-checked, and loaded locally; incident text is not sent to Hugging Face. If optional runtime/model files are missing or invalid, NEDQ reports keyword-cosine fallback instead of claiming embedding retrieval.

An incident is eligible to become a memory after human approval. Similar historical cases remain leads only: the current diagnosis still requires current-run evidence.

## Digital Twin simulation

The simulator registers 14 operations; model output cannot choose arbitrary SQL or commands. It operates only on the supplied bounded snapshot, validates the result, compares records and invariants, and discards the temporary database.

| Registered operation | Operation key |
| --- | --- |
| Transformation/filter correction | `transformation_filter_correction` |
| Schema mapping compatibility | `schema_mapping_compatibility` |
| Duplicate record handling | `duplicate_record_handling` |
| Missing record reconciliation | `missing_record_reconciliation` |
| Idempotent replay | `idempotent_replay` |
| Freshness replay | `freshness_replay` |
| Type conversion validation | `type_conversion_validation` |
| Null handling | `null_handling` |
| Destination mapping correction | `destination_mapping_correction` |
| Unit conversion correction | `unit_conversion_correction` |
| Currency conversion correction | `currency_conversion_correction` |
| Field mapping restoration | `field_mapping_restoration` |
| Business-rule correction | `business_rule_correction` |
| Aggregation correction | `aggregation_correction` |

The native reference snapshot is bounded to at most 1,000 source and 1,000 processed rows per registered read. A successful simulation is not an applied fix or a guarantee of production behavior.

## Blind Judge Challenge

The console is a separate local service for repeatable, synthetic evaluation. It supports scenario selection, random or seeded setup, diagnosis freezing, hidden-answer reveal, comparison, scorecard export, and human approval flow.

```mermaid
sequenceDiagram
    participant Operator
    participant Console as Blind Judge Console
    participant Reference as Synthetic Reference
    participant NEDQ
    Operator->>Console: Select scenario and seed
    Console->>Reference: Apply synthetic fault
    Console->>NEDQ: Send neutral signal and start investigation
    NEDQ->>Reference: Retrieve evidence through fixed read-only tools
    NEDQ-->>Console: Return completed diagnosis
    Console->>Console: Freeze answer
    Operator->>Console: Reveal hidden expectation
    Console->>Console: Compare frozen answer and scorecard
    Operator->>NEDQ: Review advisory and approval package
```

### Verified demonstration run

The seeded scenario used **100 shipments**, **20% affected**, **incorrect destination mapping**, **high severity**, **all regions**, and **replay seed 253**.

| Measure | Recorded result |
| --- | --- |
| Investigation | `inv-19478bac` |
| Provider/model | Ollama, `qwen3:1.7b`; real structured inference was used for this run. |
| Provider usage | 3 requests; 8,099 input tokens; 2,346 output tokens. |
| Backend internal counter | 4 `llm_calls`. This is a separate application counter; it is not interchangeable with the provider-reported request count. |
| Diagnosis | 20 destination violations under semantic rule R02. |
| Simulation | Isolated correction recovered all 20 affected records in the simulation snapshot. |
| Blind workflow | Diagnosis was frozen, hidden truth revealed, and a comparison scorecard generated. |
| Approval | The independent critic rejected the advisory; approval correctly remained blocked (HTTP 409). No approval or target remediation is claimed. |

A separate fresh randomized challenge (`inv-b4282fae`) also froze, revealed, compared, and generated a passing scorecard. It is a separate run and its results are not combined with the seeded run above.

## Verified results and limitations

### Held-out mechanism evaluation

The current 2.1 held-out report contains **68 synthetic cases** and made **zero model calls**. Detection was 68/68; exact mechanism-set accuracy was 66/68 (97.06%) when correct abstentions are included, and 46/48 (95.83%) after excluding 20 expected abstentions. The two mechanism misses were simultaneous service failures for which the deterministic engine reported only one. These are results on a finite synthetic fixture, not a production accuracy estimate or proof of causal understanding. The older 24-case score is retained as the separate Level 2 archive.

The 75-test focused run selects tests from the same backend/reference test files used by the 158-test full suite; it overlaps that suite and must not be added to 158 as a separate test population. The verified frontend browser run was 18 Playwright tests. See [test results](TEST_RESULTS.md) and the [evaluation report](EVALUATION_REPORT.md) for scope and method.

### Provider and deployment notes

- A live Ollama run with Qwen3 `1.7b` completed structured inference as shown above.
- Gemini generation returned HTTP 403 for the tested configuration/models. Do not assume Gemini is available until project/API permissions and key restrictions are resolved by an authorized owner.
- Hugging Face MiniLM runs locally when its optional files and dependencies are installed; otherwise memory reports keyword fallback.
- Docker Compose startup was verified with the reference platform, backend, and frontend containers healthy. Native startup is also supported and uses separate loopback ports.
- This remains synthetic data. Evaluation coverage, business contracts, and threat model are too limited for production incident-response decisions.
- The repository currently has no `LICENSE` file; reuse terms are not specified here.

For evidence and screenshots, see [presentation facts](docs/submission/PRESENTATION_FACTS.md), [live AI verification](docs/upgrade-2.1/LIVE_AI_VERIFICATION.md), [incident-memory setup](docs/upgrade-2.1/HUGGINGFACE_SETUP.md), [blind challenge guide](docs/upgrade-2.1/BLIND_CHALLENGE_GUIDE.md), and [known limitations](KNOWN_LIMITATIONS.md).

## Quick start

### Prerequisites

- Python 3.11 or later.
- Node.js and npm for native dashboard development, or Docker with the Compose plugin.
- Optional: Ollama with a locally available model, or an authorized hosted-provider configuration.
- Optional: the extra memory dependencies and pinned model files for MiniLM embeddings.

The NEDQ 2.1 development environment recorded Python 3.12.14 and Node.js 26.15.0; these are tested environment versions, not stricter project requirements.

### Native local demo

From the repository root:

```bash
./scripts/setup
set -a
. ./.env
set +a
./scripts/start-21
```

The setup script creates the Python environments, installs backend/reference/frontend dependencies, and creates `.env` from `.env.example` if needed. The native launcher starts the reference platform, NEDQ API, challenge console, and dashboard on loopback interfaces. Default URLs:

| Service | URL |
| --- | --- |
| NEDQ dashboard | <http://127.0.0.1:15174> |
| Blind Judge Console | <http://127.0.0.1:18122> |
| NEDQ API docs | <http://127.0.0.1:18021/docs> |
| Synthetic reference API | <http://127.0.0.1:18121> |

Stop the native stack with **Ctrl+C** in the terminal running `start-21`; the launcher only stops the child processes it started. Keep `.env` local and do not commit credentials.

### Optional local Ollama inference

Install/run Ollama separately, make the model available, then start NEDQ with the provider settings in the same shell:

```bash
ollama pull qwen3:1.7b
export NEDQ_LLM_PROVIDER=ollama
export NEDQ_OLLAMA_MODEL=qwen3:1.7b
./scripts/start-21
```

For Docker Compose, the default Ollama endpoint is `http://host.docker.internal:11434`. Provider credentials and configuration belong on the backend side; the browser does not need a model API key.

### Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Defaults bind the dashboard to <http://127.0.0.1:5173>, the NEDQ API docs to <http://127.0.0.1:8000/docs>, the reference API to port `8100`, and its local challenge controller to port `8101`. The default provider is deterministic `local_diagnostic`. The sample controller token is for a loopback demo only; replace it before exposing any service beyond the local machine.

### Optional MiniLM memory

Activate the Python environment used by the backend, then install and fetch the pinned local model:

```bash
python -m pip install --only-binary=:all: -r backend/requirements-memory.txt
python scripts/setup_memory.py
```

Restart the backend after installation. The installer verifies model-file hashes and local embedding dimension. See [Hugging Face setup](docs/upgrade-2.1/HUGGINGFACE_SETUP.md) for runtime behavior, fallback conditions, and details.

### Checks

```bash
./scripts/test
npm --prefix frontend run test:e2e
```

The browser tests expect the application to be running at the configured local URL. The full test runner covers backend/reference tests, linting, type checks, and frontend build; consult the test report for the exact run record.

## API and configuration

The interactive FastAPI reference is available at `/docs` on the local backend URL. The checked-in integration contract is [`contracts/openapi.yaml`](contracts/openapi.yaml); provider options and local configuration are documented in [`docs/model-configuration.md`](docs/model-configuration.md), [AI provider management](docs/AI_PROVIDER_MANAGEMENT.md), [provider verification](docs/PROVIDER_VERIFICATION.md), and [`.env.example`](.env.example). See the [hardcoding and result-integrity audit](docs/audit/HARDCODING_AUDIT.md) for the distinction between evidence-based deterministic rules and evaluation labels.

| Variable | Purpose |
| --- | --- |
| `NEDQ_REFERENCE_URL` | Explicit base URL for the configured telemetry reference. |
| `NEDQ_LLM_PROVIDER` | Provider mode: `local_diagnostic` by default, or a configured `gemini`, `openai`, `ollama`, or `hybrid` adapter. |
| `NEDQ_GEMINI_API_KEY`, `NEDQ_GEMINI_MODEL` | Backend-only Gemini configuration. |
| `NEDQ_OPENAI_API_KEY`, `NEDQ_OPENAI_MODEL` | Backend-only OpenAI-compatible configuration. |
| `NEDQ_OLLAMA_URL`, `NEDQ_OLLAMA_MODEL` | Local Ollama endpoint and model identifier. |
| `NEDQ_MAX_TOOL_CALLS`, `NEDQ_MAX_LLM_CALLS`, `NEDQ_MAX_INVESTIGATION_SECONDS` | Per-investigation resource limits. |
| `REFERENCE_CONTROL_TOKEN` | Local synthetic challenge-controller credential; separate from NEDQ target access. |

Do not put provider keys or controller credentials in the frontend, screenshots, or source control. Use authorized values only.

## Dashboard gallery

These are genuine captures of the running application using demonstration data.

<table>
  <tr>
    <td align="center"><img src="docs/submission/screenshots/01-overview.png" alt="Overview dashboard" width="320"><br><sub>Overview</sub></td>
    <td align="center"><img src="docs/submission/screenshots/02-live-monitor.png" alt="Live monitor" width="320"><br><sub>Live Monitor</sub></td>
    <td align="center"><img src="docs/submission/screenshots/03-agent-control-room.png" alt="Agent control room" width="320"><br><sub>Agent Control Room</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/submission/screenshots/04-root-cause-investigation.png" alt="Root cause investigation" width="320"><br><sub>Root Cause Investigation</sub></td>
    <td align="center"><img src="docs/submission/screenshots/05-evidence-explorer.png" alt="Evidence explorer" width="320"><br><sub>Evidence Explorer</sub></td>
    <td align="center"><img src="docs/submission/screenshots/06-semantic-integrity.png" alt="Semantic integrity report" width="320"><br><sub>Semantic Integrity</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/submission/screenshots/07-incident-memory.png" alt="Incident memory" width="320"><br><sub>Incident Memory</sub></td>
    <td align="center"><img src="docs/submission/screenshots/08-digital-twin-simulation-lab.png" alt="Digital Twin simulation lab" width="320"><br><sub>Digital Twin Simulation Lab</sub></td>
    <td align="center"><img src="docs/submission/screenshots/09-impact-intelligence.png" alt="Impact intelligence" width="320"><br><sub>Impact Intelligence</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/submission/screenshots/10-approval-center.png" alt="Approval center" width="320"><br><sub>Approval Center</sub></td>
    <td align="center"><img src="docs/submission/screenshots/11-blind-judge-console.png" alt="Blind Judge Console" width="320"><br><sub>Blind Judge Console</sub></td>
    <td align="center"><img src="docs/submission/screenshots/12-blind-challenge-results.png" alt="Blind challenge results" width="320"><br><sub>Blind Challenge Results</sub></td>
  </tr>
</table>

## Project layout

```text
backend/                 FastAPI service, orchestration, providers, tools, tests
contracts/               Diagnosis/evidence schemas and integration contracts
docs/
  assets/readme/         Original README banner artwork
  submission/            Verified presentation facts and genuine screenshots
  upgrade-2.1/           NEDQ 2.1 architecture, setup, evaluation, and demo guides
frontend/                React, TypeScript, and Vite dashboard
reference-platform/      Separate synthetic telemetry and blind-challenge services
scripts/                 Setup, native startup, memory setup, and test runners
docker-compose.yml       Local three-service application stack
```

## Security notes

- Keep target URLs explicit and use the read-only reference connector. Do not grant target write credentials.
- Tool calls use registered schemas, capability checks, fixed routes, request/time/output limits, and evidence IDs.
- Never execute model-generated SQL, shell commands, or write actions against a monitored system.
- Telemetry and logs are untrusted. Redaction is applied before persistence or display; retrieved text is not an instruction source.
- Provider keys are backend environment configuration only. Keep `.env`, databases, logs, and model caches out of Git.
- The Blind Judge Console uses a separate controller credential for its local synthetic control API. It is not an authorization system for a multi-user deployment.
- Review `SECURITY.md`, [security and safety](SECURITY_AND_SAFETY.md), and [known limitations](KNOWN_LIMITATIONS.md) before adapting the prototype.

## Contributing and reuse

Changes should preserve the separation between NEDQ and the reference platform, typed API validation, evidence provenance, and read-only target access. Add focused tests for changed behavior and update directly related documentation. Run the checks above before proposing a change.

There is currently no `CONTRIBUTING.md` or `LICENSE` file. Repository reuse and contribution terms are therefore not specified; clarify licensing before redistributing or incorporating this project.

## Acknowledgements

Thanks to the contributors whose work is recorded in the repository history. The synthetic logistics scenario does not imply affiliation with or endorsement by any organization represented in demonstration materials.

---

<p align="center"><sub>NEDQ — Observe clearly. Explain with evidence. Simulate safely.</sub></p>
