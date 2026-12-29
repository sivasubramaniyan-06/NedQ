# How NEDQ investigates a shipment problem

Imagine a company books 100 shipments. The analytics database also contains 100 shipments, the IDs match and every API responds. Yet a route report sends 20 deliveries to the wrong city. A dashboard that checks only uptime and totals would miss the problem. Dispatch teams could plan the wrong routes and support staff could give customers incorrect information.

**NEDQ compares what arrived with what should have arrived.** It collects evidence, explains what can be established, tests possible corrections on copies and hands an advisory to a reviewer. In this demo the logistics company, shipments and failures are synthetic.

## Start here

From the repository root, use Python 3.12, Node.js and npm. A fresh checkout needs `./scripts/setup` once. If you want local neural search, install the optional [MiniLM files and dependencies](HUGGINGFACE_SETUP.md) into the same Python environment. For a fresh setup, substitute `.venv` for `.venv-level2` in those commands.

```sh
./scripts/start-21
```

The launcher checks four local ports before starting. It uses `.venv-level2` when present, then `.venv`. Keep that terminal open. If the demo is already running, use the two sites below. Stop a stack you launched yourself with Ctrl+C.

| Website | Who uses it | What to do |
| --- | --- | --- |
| [NEDQ Intelligence Dashboard](http://127.0.0.1:15174) | Investigator | Look at ordinary service and shipment evidence, compare explanations and review an advisory. |
| [Blind Challenge Console](http://127.0.0.1:18122) | Judge or instructor | Create synthetic conditions, freeze the answer, reveal the expected outcome and download a scorecard. |

The local [NEDQ API](http://127.0.0.1:18021/docs) and [reference health check](http://127.0.0.1:18121/health) support these sites. Keep the console token in the judge's tab. See the [console guide](BLIND_CHALLENGE_GUIDE.md) for access and reset instructions.

## Try the shipment puzzle

1. In the console, choose **Single failure** and **Incorrect destination mapping**. Use 100 records, 20% affected, all regions and high severity. Start the challenge and note the investigation ID.
2. In **Live monitor**, inspect service health. In **Semantic Integrity**, choose the recorded report with that ID. Check the count, identity result, affected fields and shipment examples.
3. Find rule **R02**. In this teaching contract, north maps to Delhi, south to Chennai, east to Kolkata and west to Mumbai. A northbound record observed as Mumbai fails the check even if its text type and ID are valid. The example ID is masked.
4. Open **Evidence explorer** and match the finding's evidence ID to the returned shipment snapshot. Check the query window. A changed destination shows where a value diverged. Identifying the specific software edit would need more evidence.
5. In **Simulation Lab**, compare the unchanged baseline and candidate results. A valid correction must resolve the relevant field errors and pass the other checks. In **Approval Center**, inspect risks, validation and rollback. You can leave the advisory pending.
6. Back in the console, wait for **Frozen v1**, then reveal and download the report. Read any misses. Reset the synthetic environment and confirm that **Latest observation** is healthy again. The recorded investigation still describes the old window.

## How information travels

```mermaid
flowchart LR
  J[Judge] --> C[Blind Challenge Console]
  C -->|synthetic observations| T[Reference telemetry]
  C -->|signal ID or neutral request| N[NEDQ API]
  U[Investigator] --> D[Intelligence Dashboard]
  D --> N
  N --> A[Orchestrator and specialists]
  A --> R[Registered read tools]
  R -->|GET only| T
  T -->|facts from this window| R
  R --> E[Shared evidence]
  E --> A
  A --> S[(NEDQ SQLite)]
  A --> B[Isolated simulation]
  S --> M[Reviewed incident search]
  M -->|historical leads| A
  N -->|final answer and package| C
  C -->|after freeze| Q[Comparison with private outcome]
```

The judge owns the answer key. The controller hands the reference platform synthetic rows, metrics and events. The investigator can only request registered reads of the configured telemetry service. A signal is a reason to investigate. It cannot support a causal claim until tools return observations.

### What each dashboard page is for

| Page | A question it helps answer |
| --- | --- |
| Overview | Which services, recent signals and investigations deserve attention? |
| Live monitor | What are the current service readings? Is the monitor starting investigations automatically? |
| Semantic Integrity | Are individual shipment values correct? Switch between the latest observation and a saved run. |
| Incidents | Which active signals match a search or severity? Select one to investigate. |
| Investigations | What was observed, which explanations fit and what remains unknown? Start, cancel or download a report here. |
| Evidence explorer | Which tool returned a cited observation, from what source and at what time? |
| Dependency map | Which connected services might share the impact? A link alone cannot prove an outage. |
| Agent Control Room | Which specialists ran, which tools returned data and which checks were skipped? Use **Recorded replay** to step through saved events. |
| Incident Memory | Which previously approved cases resemble this one? Check the retrieval mode, similarity and current evidence separately. |
| Simulation Lab | How do the proposed transformations change the observed snapshot? Inspect remaining errors and run a registered experiment. |
| Impact Intelligence | Which differences are measured, which dependencies may be affected and which costs remain unknown? |
| Approval Center | What does the critic object to? Review versions, decide or request revision, and export JSON or HTML. Browser printing can save a PDF where supported. |
| Evaluation | What did a saved evaluation measure? Check the dataset and execution mode before comparing scores. |
| Demo mode | Is the synthetic platform ready? Use the separate judge site to alter demo conditions. |
| Connected systems | Which configured telemetry service is visible and which services did it report? |
| Usage | How many tools and model requests were recorded? Missing token counts mean the provider supplied no count. |
| Settings | Which runtime profile and safety constraints apply? Provider configuration lives on the server. |

## How the eleven roles work together

A specialist is a piece of the Python workflow with a defined task. Roles can share a model, work entirely with rules or be skipped when their evidence is unavailable. The orchestrator chooses reads according to capabilities, remaining budget and evidence. Each run has a shared record containing hypotheses, evidence IDs, activity, findings, usage and decisions. Specialists refer to that record instead of inventing observations for one another.

| Role | Job |
| --- | --- |
| Detection | Classify the signal and check whether lower volume also means processing loss. |
| Log Investigation | Review retrieved logs, errors and deployments as untrusted observations. |
| Data Quality | Compare counts, identities, schema and freshness. |
| Dependency and Impact | Trace service relationships and separate measured effects from possible exposure. |
| Root Cause Reasoning | Rank explanations and record supported links and gaps in the causal chain. |
| Semantic Integrity | Recompute expected business fields from comparable source rows under a known contract. |
| Incident Memory | Retrieve reviewed cases after diagnosis and compare historical recommendations with current support. |
| Remediation Planning | Propose evidence-linked options, prerequisites, risks, checks and rollback conditions. |
| Digital Twin Simulation | Run a registered transformation on copied records and measure the result. |
| Independent Critic | Challenge evidence, contradictions, option support and simulation outcomes. |
| Approval Package | Assemble the versioned record and explain whether a reviewer may approve it. |

```mermaid
flowchart TD
  S[Signal] --> H[Form competing hypotheses]
  H --> R[Collect bounded evidence]
  R --> V{Need more evidence and have budget?}
  V -->|Yes| R
  V -->|No| F[Check identity, contract and evidence scope]
  F --> P[Review logs, data and dependencies in parallel where relevant]
  P --> D{Supported mechanism?}
  D -->|No| X[Record uncertainty and block unsupported approval]
  D -->|Yes| M[Compare reviewed historical leads when enabled]
  M --> O[Prepare supported options and simulate on copies]
  O --> C[Independent review and server checks]
  C -->|Unresolved| X
  C -->|Accepted| A[Human reviews the versioned advisory]
  A --> L[(Local decision history)]
  X --> L
```

## Rules, models and simulation

**Python performs the exact checks.** The `logistics-v1` contract defines legitimate changes. For example, 2 kg can become 4.41 lb after rounding. The demo also uses a fixed teaching rate of 83 INR per USD. A different exchange rate could be legitimate under a different contract. Without a supported version, exact field verification remains uncertain. A category shift helps locate drift, but it cannot on its own prove corruption.

**Gemini is optional.** With a usable configuration, model adapters can propose hypotheses, select registered tools, interpret evidence and suggest a diagnosis. A supported model critic receives a separate structured request. Local diagnostic mode uses rules and records zero language-model calls. Hybrid mode can report degradation when Gemini fails. [Provider checks](LIVE_AI_VERIFICATION.md) document the HTTP 403 smoke-test result and the unverified providers.

**MiniLM finds related cases.** A local Hugging Face model turns a sanitized case summary into 384 numbers. Similar directions in this vector space suggest related descriptions. The fallback compares words instead. A prior incident can help a reviewer decide what to inspect, but similarity cannot verify a shipment ID, price or present cause. To try it, review and approve an eligible synthetic advisory, then start a second similar run and inspect the comparison in **Incident Memory**. If the current evidence differs, the earlier recommendation may no longer apply.

**A simulation is a controlled experiment.** Python transforms copies using one of 14 registered operations. A temporary DuckDB database checks identities and contract counts using fixed queries. Python compares business fields before and after. For example, replaying missing IDs cannot repair an incorrect city if every ID is already present. Compare the destination-specific correction instead. A successful result covers only the supplied observations.

## What persists

| Location in a native run | Contents |
| --- | --- |
| `.data/demo21/nedq.sqlite3` | Investigations, evidence, events, versioned advisory decisions, retrieval index and timing history. |
| `.data/demo21/reference.sqlite3` | Separate synthetic logistics data. |
| `.data/demo21/control.json` | Controller-to-reference handoff. In blind mode this contains synthetic observations and a command ID. |
| Controller process memory | Challenge settings, private expected answer and frozen comparison. Download before resetting or restarting. |
| `.data/memory-minilm/` | Optional public model and tokenizer files. |
| Process memory | Temporary simulation database, discarded after measurement. |

## Where the demo stops

The registered snapshot read is limited to 1,000 rows per side. A partial, mismatched or out-of-window snapshot can leave a question unanswered. The fixed shipment contract needs review before use in another business. The local deployment assumes a trusted operator, and the reviewer name is a demo field. It has no production identity system. Historical search can return wrong matches. **Approval stores a decision in NEDQ only.** Any real operational change would require a separate authorized process.

Continue with the [technology map](TECH_STACK.md), [judge questions](JUDGE_QUESTIONS.md) and [design summary](../design-document.md).
