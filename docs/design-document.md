# NEDQ 2.1 | System design

IIT Madras × FedEx SMART Center Hackathon · Read-only investigation and advisory review

[Four-page design brief](submission/design-2.1.pdf) · [Student guide](upgrade-2.1/STUDENT_GUIDE.md) · [Technology map](upgrade-2.1/TECH_STACK.md)

## 1. Problem and measured example

A logistics pipeline may preserve every shipment ID while changing delivery destinations. Uptime, basic types and count checks can all look healthy. Operations teams need to know which values diverged, how many shipments were affected, what evidence supports the explanation and how to test a proposed correction safely.

NEDQ gathers read-only telemetry, checks a versioned shipment contract, compares remedies on isolated copies and ends at a human decision. Its investigator dashboard and judge console have different responsibilities.

In local synthetic run `inv-abf6292c`, all 100 source IDs matched the 100 processed IDs. Rule R02 found 20 incorrect destinations. The snapshot citation was `ev-1500187f2b9303b7`. In one masked example, `aa918fd8db7b`, the expected city was Delhi and the observed city was Kolkata. The affected counts were west 8, north 6, south 4 and east 2. Six registered reads supported the investigation. Local diagnostic reasoning used zero language-model calls. The divergence was observable. The initiating software edit remained unknown.

## 2. Architecture and evidence

```mermaid
flowchart LR
  J[Judge console] -->|Synthetic observations| T[Reference service]
  J -->|Signal ID or neutral request| API[NEDQ API]
  D[Investigator dashboard] --> API
  API --> A[Orchestrator]
  A --> R[Registered tools]
  R -->|HTTP GET| T
  R --> E[Shared evidence]
  E --> S[Conditional specialists]
  S --> H[(Investigation history)]
  H --> M[Reviewed incident lookup]
  M -->|Historical leads| S
  S --> P[Advisory options]
  P --> B[Isolated simulation]
  B --> C[Independent critic and policy]
  C --> G[Human review]
  G --> H
  API -->|Completed answer| J
```

The React dashboard uses FastAPI. Python coordinates eleven roles covering detection, log review, data quality, dependency impact, root cause, semantic integrity, incident memory, planning, simulation, independent criticism and packaging. Specialists share citations and recorded events. Relevant log, data and dependency reviews can run concurrently. Recorded replay uses saved transitions.

A typed registry checks capabilities, permissions, arguments, repetition and timeouts before issuing fixed reads to the configured reference service. Evidence carries source, IDs and retrieval time. Scope review compares units, aggregation, sampling, eligibility and windows. Conflicting comparable measurements require resolution. Text is untrusted and sensitive patterns are redacted.

## 3. Business rules, simulation and human approval

The registered read accepts up to 1,000 rows per side. The contract requires aligned timestamps, consistent totals and unique matched identities. Python derives the expected destinations, weights, prices, currency, delivery states and timestamps under `logistics-v1`. A fixed teaching rate and region mapping make the example reproducible. Distribution shifts provide context. Unknown contracts or ambiguous source fields limit the conclusion.

Fourteen typed operations transform copies. A temporary DuckDB database with external access disabled measures record identities and contract counts. Python rechecks business values. Without representative inputs a simulation is unavailable.

| Recorded example | Before | Destination correction | Field restoration | Business rules |
| --- | ---: | ---: | ---: | ---: |
| Output records | 100 | 100 | 100 | 100 |
| Corrupted shipments | 20 | 0 | 0 | 0 |
| Field recoveries | 0 | 20 | 20 | 20 |
| Introduced corruption | — | 0 | 0 | 0 |

These results apply to the measured window only. Each supported option includes prerequisites, risks, validation and rollback. The critic challenges support and contradictions. Server policy checks citations, required simulations, version, source digest and freshness. Approve, reject and request revision are local decisions. There is no target remediation executor.

## 4. Validation and limits

The separate console keeps the expected outcome and seed in memory. It supplies only synthetic observations to the reference service and starts an investigation with a signal ID or neutral request. It freezes a completed diagnosis before revealing the answer. The [scorecard](upgrade-2.1/BLIND_CHALLENGE_GUIDE.md) checks detection, mechanism, record counts, fields, citations, uncertainty, remedy relevance, usage and approval safety. Pattern matching and citation membership still require human interpretation.

An eligible approved advisory can enter a local SQLite vector index. MiniLM encodes a sanitized summary into 384 values. The lookup compares historical options with independently retrieved current evidence. In the [small retrieval study](upgrade-2.1/INCIDENT_MEMORY.md), the relevant record appeared in the top three for 17 of 17 positive queries versus 4 of 17 using keyword cosine. MiniLM ranked a wrong result first twice. Both methods returned a false match on one of three unrelated controls.

The [provider smoke check](upgrade-2.1/LIVE_AI_VERIFICATION.md) encountered HTTP 403 on Gemini. Live model reasoning and criticism remain unverified. Both native startup and Docker Compose were exercised. The native environment verified MiniLM, while the default container uses keyword retrieval. The synthetic demo assumes a trusted local host and a limited contract. Production deployment would require access controls, isolated operator infrastructure, domain validation and larger independent trials.

Run `./scripts/setup` once, optionally [install MiniLM](upgrade-2.1/HUGGINGFACE_SETUP.md) in the same environment, then run `./scripts/start-21`. The default [dashboard](http://127.0.0.1:15174) and [console](http://127.0.0.1:18122) open on separate loopback ports.
