# NEDQ 2.1 Presentation Facts

## Verified features

- **Architecture:** FastAPI backend, SQLite persistence, React/Vite dashboard, separate read-only synthetic reference platform and separate judge controller.
- **Specialists:** 11 typed roles: detection, log investigation, data quality, dependency impact, root cause, remediation planning, isolated simulation, independent critic, approval package, semantic integrity and incident memory.
- **Dashboard:** 17 pages: Overview, Live monitor, Semantic Integrity, Incidents, Investigations, Evidence explorer, Dependency map, Agent Control Room, Incident Memory, Simulation Lab, Impact Intelligence, Approval Center, Evaluation, Demo mode, Connected systems, Usage and Settings.
- **Digital Twin:** 14 registered operations: filter correction, schema mapping compatibility, duplicate handling, missing-record reconciliation, idempotent replay, freshness replay, type conversion validation, null handling, destination correction, weight correction, currency correction, field-mapping restoration, business-rule correction and aggregation correction. Operations run only against bounded snapshots in ephemeral DuckDB.
- **Semantic Integrity:** The `logistics-v1` contract verified destination, region, weight, currency, status transitions and derived fields. The fresh judge run found 20 destination violations with R02 and 100/100 identity and count matches.
- **Incident Memory:** The native process is using Hugging Face `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, 384-dimensional embeddings, mean pooling and L2 normalization. A live encode/similarity check returned 0.772425 similarity for duplicate-ingestion phrases. The keyword cosine encoder is the distinct fallback when model files or runtime validation are unavailable.
- **Blind Judge Console:** Verified freeze, reveal, scorecard, 100/100 source/processed records, 20/20 affected records, zero absolute count error, field match, evidence validity, remediation relevance and approval safety for an incorrect-destination-mapping challenge.

## Live AI verification

- **Gemini:** The configured key and model `gemini-3.5-flash-lite` are present, but live model generation returned HTTP 403. The key successfully listed Gemini models, including 2.5 and 3.x identifiers, and generation was also denied for `gemini-2.5-flash-lite` and `gemini-2.5-flash`. This indicates an API-key, project, billing, API enablement or restriction problem rather than a verified unsupported-model name. No key was exposed or changed. Live Gemini inference and model criticism remain unverified.
- **Ollama:** Installed locally with existing models. `qwen3:1.7b` passed NEDQ provider connectivity and returned a real structured inference result: 5 hypotheses, 125 input tokens, 548 output tokens and one provider request.
- **Native live AI:** The native application was restarted with `qwen3:1.7b` as Ollama provider. Investigation `inv-6d897d14` completed in live-AI mode with 3 LLM calls, 3 tool calls, 4787 input tokens, 1394 output tokens and 2 provider requests.
- **Seeded blind challenge (separate later run):** With 100 shipments, 20% affected, incorrect destination mapping, high severity, all regions and replay seed 253, investigation `inv-19478bac` used real Ollama `qwen3:1.7b` structured inference. Provider usage reported 3 requests, 8,099 input tokens and 2,346 output tokens; the backend's `llm_calls` counter separately reported 4. The diagnosis cited 20 R02 destination violations; the isolated simulation recovered all 20 in its snapshot. The answer was frozen, truth revealed and compared. The independent critic rejected the advisory, so approval remained blocked (HTTP 409); no approval or target remediation is claimed.
- **Separate randomized blind challenge:** Investigation `inv-b4282fae` independently completed answer freeze, reveal, comparison and scorecard generation. It is not part of the seeded challenge result.

## Evaluation

- **Held-out dataset:** 24 synthetic cases from the held-out split; 20 were true incident cases and 4 were expected negative or abstention cases.
- **Confusion:** 20 true positives, 3 true negatives, 0 false positives, 1 false negative.
- **Metrics:** 95.83% detection accuracy, 95.83% mechanism accuracy (23/24), 100% precision, 95.24% recall, 0% false-positive rate, 51/51 citation membership valid, 80/80 structurally supported claims, 6/6 abstentions correct, 11/11 relevant options and 23/23 simulation identity checks.
- **Scoring:** Fixed deterministic text rules classify mechanisms and remedial option IDs; evidence checks verify returned evidence membership and scope; simulation checks independently compute record identities. It does not establish semantic causality or production generalization.
- **Held-out independence:** The 24 held-out cases and labels are separate fixture definitions from the 4-case development split. The evaluator patches the connector with synthetic telemetry, does not pass expected labels or ground truth to the investigator, and invokes no external model in this run.
- **Prior reuse:** No held-out fixture was used to train or tune the engine. Development and held-out specifications have distinct names and variation sets; the same engine implementation and fixed synthetic generator were used.
- **Model calls:** Held-out model calls: 0. Total model tokens: 0. Provider failure rate was not measured.

## Test overlap

- Full suite: 158 tests. It collects `backend/tests`, `reference-platform/tests`, and `evaluation/runner`.
- Focused suite: 75 tests covering semantic integrity, simulation, approval, intelligence, memory and challenge-console behavior.
- Overlap: The focused suite is a focused rerun of selected test files. It is not a second independent 75-test population; its tests are included in the broader test directories used by the 158-test suite. The 158-test suite provides the complete regression count, while the 75-test suite provides feature-specific diagnosis and isolation.

## Docker and live applications

- Docker Desktop/Engine 29.10.1 and Docker Compose 5.8.1 are available.
- Compose configuration passed validation and all three Compose services built and became healthy.
- Native dashboard: <http://127.0.0.1:15174>
- Blind Judge Console: <http://127.0.0.1:18122>
- Native API: <http://127.0.0.1:18021/docs>
- Compose dashboard: <http://127.0.0.1:5173>
- Compose API: <http://127.0.0.1:8000/api/v1/health>

## Screenshot evidence

High-resolution 1440-pixel-wide Playwright captures of Overview, Live Monitor, Agent Control Room, Root Cause Investigation, Evidence Explorer, Semantic Integrity, Incident Memory, Digital Twin Simulation Lab, Impact Intelligence, Approval Center, Blind Judge Console and Blind Challenge Results are saved under [docs/submission/screenshots](screenshots/).

## Remaining limitations

- Gemini requires authorized project/API/billing and key restriction changes before live generation can be verified.
- MiniLM recall and score figures are finite synthetic retrieval observations, not production accuracy estimates.
- DuckDB recovery is identity-level and does not model production operational side effects.
- The blind console is a trusted local demonstration; it is not an external multi-tenant judge deployment.
- No external SwiftShip service or production monitored system was connected.
