# Test results

## Integrated checks

| Check | Result |
| --- | --- |
| `./scripts/test` | 157 passed; Ruff, ESLint, TypeScript and production build passed |
| Playwright against local frontend | 5 passed |
| Real stack browser checks | Four Level 2 pages at 390×844, 768×1024 and 1440×900; no horizontal overflow, UI alerts or page errors |
| Browser exports | JSON and HTML downloads completed |
| `docker compose config -q` | Passed |
| Docker daemon | Unavailable; Compose image build and container startup unverified |
| Live Level 2 model review | Unverified; no external model calls were made |

The Playwright suite includes mocked API interaction tests. Separate real-stack browser checks exercised navigation, simulation and downloads. These checks cover accessible roles and responsive layout, not a full accessibility audit.

## Local end-to-end demonstrations

The native stack used Python 3.12, DuckDB 1.5.6 and deterministic local diagnostics. Reference telemetry ran on port 18100, the separate controller on 18101, the backend on 18000 and the frontend on 15173.

- Silent filter failure: autonomous investigation `inv-05aab7b2` prepared advisory `pkg-1fcf8c25fa2f`. Two isolated simulations completed. A human decision was recorded; reconciliation remained mismatched until the separate controller reset the reference. Recovery was verified.
- Low demand: source and processed records matched; the investigation abstained from a processing-loss diagnosis and the advisory was blocked.
- Incomplete evidence: the reference reported loss while log access was unavailable; the investigation abstained and the advisory was blocked.

The [approval package](docs/submission/approval-package.json), [HTML export](docs/submission/approval-package.html), [decision trace](docs/submission/investigation-trace.json), [abstention results](docs/submission/abstention-results.json) and [screenshots](docs/submission/) are synthetic artifacts. Run the two `scripts/verify_level2_*.py` helpers against an isolated local stack to reproduce the demonstrations. They operate the separate controller and restore it afterward.

## Evaluation

See [EVALUATION_REPORT.md](EVALUATION_REPORT.md) for the 24 case synthetic evaluation, scoring limits and unmet mechanism accuracy target. Provider integration tests use mocks; live provider behavior requires separate authorized verification.
