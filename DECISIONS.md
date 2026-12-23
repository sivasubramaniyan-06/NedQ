# Architecture Decisions

## Initial decisions
- Use FastAPI with SQLite by default for low-friction local development, while keeping the database URL configurable. Docker Compose may use SQLite volume persistence initially unless a PostgreSQL service is fully integrated.
- Treat the local diagnostic workflow as evidence-based deterministic diagnosis, not an LLM. Provider integration is a separate adapter and must remain unverified without credentials.
- Implement the first reference platform as an independent HTTP service with generated, non-personal shipment and pipeline data. NEDQ accesses only documented read endpoints.
- Keep fault injection on a separate reference-platform controller port/path that is not included in NEDQ tools.
