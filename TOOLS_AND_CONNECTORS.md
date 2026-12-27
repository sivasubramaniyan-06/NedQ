# Tools and connectors

`backend/app/tools/registry.py` is the runtime boundary. Tools validate typed arguments, require read permission and discovered capability, use a configured reference connector, and impose time, output and duplicate-call limits. They return provenance and sanitized evidence or a structured unavailable/error result. The registry does not accept caller-selected destinations.

| Tool group | Observations |
| --- | --- |
| Health, metrics, dependencies | Service status, rates and directed edges |
| Logs and deployments | Application logs, pipeline errors and runs, deployment metadata |
| Data and schema | Record counts, reconciliation, quality, freshness, schema and history |
| Snapshot | Bounded source and processed shipment records for a declared eligibility window |
| Local checks | Window comparisons and evidence consistency checks |

See [registry reference](backend/app/tools/README.md) and the generated API schema at `/docs`. The snapshot is a read-only reference endpoint; if a connector lacks the capability or the snapshot is incomplete, simulation is unavailable. The local consistency checker is not proof of causal correctness.

NEDQ uses SQLite for its own history and DuckDB for isolated simulation. The fault controller, shell, arbitrary SQL, arbitrary filesystem access and arbitrary HTTP are not runtime investigation tools. GitHub, PostgreSQL, Prometheus, Loki and OpenTelemetry integrations are not configured by this demo; do not infer connectivity from a proposed integration.
