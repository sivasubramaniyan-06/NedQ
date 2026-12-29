# Test results

## Integrated checks

| Check | Result |
| --- | --- |
| `./scripts/test` | 158 passed; Ruff, ESLint, TypeScript and production build passed |
| Playwright against native frontend | 18 passed |
| Focused 2.1 feature suites | 75 passed |
| Real stack browser checks | Four Level 2 pages at 390×844, 768×1024 and 1440×900; no horizontal overflow, UI alerts or page errors |
| Browser exports | JSON and HTML downloads completed |
| `docker compose config -q` | Passed |
| Docker Compose startup | All three application services built and became healthy |
| Live Gemini smoke | Configured SDK reached Gemini; HTTP 403 on 3 attempts; live inference unverified |

The Playwright suite includes browser interaction tests against the live native frontend. Real-stack checks cover dashboard pages, simulation, incident memory, approval, exports and responsive layouts. These checks cover accessible roles and responsive layout, not a full accessibility audit.

## Local end-to-end demonstrations

The native stack used Python 3.12, DuckDB 1.5.6 and deterministic local diagnostics. The live native stack used reference port 18121, controller 18122, backend 18021 and frontend 15174.

- Silent filter failure: autonomous investigation `inv-05aab7b2` prepared advisory `pkg-1fcf8c25fa2f`. Two isolated simulations completed. A human decision was recorded; reconciliation remained mismatched until the separate controller reset the reference. Recovery was verified.
- Low demand: source and processed records matched; the investigation abstained from a processing-loss diagnosis and the advisory was blocked.
- Incomplete evidence: the reference reported loss while log access was unavailable; the investigation abstained and the advisory was blocked.

The [approval package](docs/submission/approval-package.json), [HTML export](docs/submission/approval-package.html), [decision trace](docs/submission/investigation-trace.json), [abstention results](docs/submission/abstention-results.json) and [screenshots](docs/submission/) are synthetic artifacts. Run the two `scripts/verify_level2_*.py` helpers against an isolated local stack to reproduce the demonstrations. They operate the separate controller and restore it afterward.

## Live model demonstration

A later seeded blind challenge used 100 shipments, 20% affected, incorrect destination mapping, high severity, all regions, and replay seed 253. Investigation `inv-19478bac` used real Ollama `qwen3:1.7b` structured inference. Provider usage reported 3 requests, 8,099 input tokens, and 2,346 output tokens; the backend's separate `llm_calls` counter reported 4. The diagnosis cited 20 R02 destination violations, and the isolated simulation recovered all 20 affected records in its snapshot.

The challenge answer was frozen, the hidden expectation revealed, and a comparison scorecard generated. The independent critic rejected the advisory, so human approval remained blocked (HTTP 409); no approval or target-side repair is claimed. A separate randomized challenge, `inv-b4282fae`, independently completed freeze, reveal, comparison, and scorecard generation.

## Evaluation

See [EVALUATION_REPORT.md](EVALUATION_REPORT.md) for the 24-case synthetic evaluation and scoring limits. The held-out mechanism result was 23/24 (95.83%) against an 85% project target; it is not a production accuracy estimate. Provider integration tests use mocks, while the later Ollama run above is a separate live-provider verification. Gemini generation remains unverified after HTTP 403.
