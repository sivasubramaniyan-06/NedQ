# Limitations and Verification Status

- **Synthetic data only:** the reference logistics platform is a development fixture, not IITM, FedEx, SwiftShip, or another production enterprise system. Results must not be presented as enterprise validation.
- **Root-cause performance is limited:** in the latest 12-case independent suite, heuristic root-cause accuracy was 50.0% local, 33.3% Gemini, and 58.3% hybrid. The metric uses mechanism terms, not blinded expert adjudication, and is not a production generalisation estimate.
- **Provider reliability and cost:** Gemini had five provider-unavailable incident cases in the saved direct-Gemini comparison. Hybrid had one persisted degraded fallback. Hybrid was slower and used more tokens than local mode in that suite. See the saved reports and `docs/usage-declaration.md`; do not assume provider availability, free-tier quota, or billing status.
- **Evidence is not causal proof:** citation validation confirms that IDs resolve to evidence retrieved in the investigation. It does not prove that the evidence semantically establishes the entire causal explanation. Confidence is not calibrated.
- **External providers:** Gemini `gemini-3.5-flash-lite` was live-validated and used in saved evaluations. OpenAI and Ollama live integrations remain unverified.
- **SwiftShip:** the local simulator was checked against the read-only route contract, but no authorised external SwiftShip endpoint was connected. External authentication, payload compatibility, pagination, rate limits, and write protection remain unverified.
- **Persistence:** the backend's SQLite investigation data survived a container restart in the verified Compose run. The reference simulator's database volume remained mounted, but the service clears and reseeds its synthetic fixture on startup; its fixture rows are not durable across restart. PostgreSQL and interrupted-job recovery are not implemented.
- **Production deployment:** Compose was built and run locally with loopback-only bindings and healthy container checks. This does not establish production-grade authentication, retention, availability, isolation, network policy, or operational monitoring.
- **Deterministic mode:** local diagnostic mode is a rule-based policy, not an LLM. It can miss causes outside available observations and implemented reasoning.

See [TEST_REPORT.md](../TEST_REPORT.md) for the latest test evidence and [release audit](release-audit.md) for the Docker demonstration details.
