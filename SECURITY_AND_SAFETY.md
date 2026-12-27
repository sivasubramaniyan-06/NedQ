# Security and safety

## Trust boundaries

- Configure only explicitly authorized read-only telemetry destinations. The registry uses fixed routes, validated arguments, capability checks and bounded outputs. No tool accepts SQL, shell commands, filesystem paths or target URLs from a model.
- Logs, source text and telemetry are untrusted data. Sanitization and size limits apply before evidence is persisted or passed to providers. Citation membership checks prevent references to evidence outside the investigation; they do not prove semantic truth.
- The local controller changes only the synthetic reference fixture. It uses a separate endpoint and token and must never be configured as a NEDQ connector.
- DuckDB simulations run in memory with external access disabled. They use fixed operations on bounded snapshot data and cannot modify the monitored platform.
- Approval records a reviewer decision in NEDQ SQLite. It never performs a monitored-system change. Review versions and source evidence are checked by the backend.

## Configuration

Keep provider credentials, read-only connector tokens and controller tokens server-side in a git-ignored `.env` or the deployment secret store. Never commit credentials or real personal records. Compose publishes local endpoints on loopback. This demo does not implement production identity, authorization, retention or network isolation; do not expose it publicly without a separate security design.

See [SECURITY.md](SECURITY.md) for existing security guidance and [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for verification limits.
