# Incident memory

The historical lead is a separate review aid. A search cannot create an incident, change the current diagnosis, grant approval, or run a recommendation.

1. Human approval creates a decision on a previously persisted advisory. Enrollment checks the latest version, approved decision, accepted critic, absence of blockers, cited support, completed investigation and current source digest.
2. The index stores a bounded, redacted summary, failure domain, symptoms, historical root cause, supporting observation summaries, recommended option, validation outcomes, approval time and package version. It omits raw evidence, reviewer names, comments and raw search text.
3. A new investigation searches by signal and current supporting observations, excluding itself. The agent re-runs the evidence-based option planner against the current record. It marks a prior recommendation as comparable only when the same option is independently supported by current citations. It leaves the earlier root cause as a lead. No prior citation enters the present evidence set.
4. The operator sees the comparison and can inspect or remove the historical entry. Deletion removes the vector and summary, while recording the investigation ID as excluded from rebuild. Existing approval records and recorded investigations keep their provenance.

The exact SQLite index stores one entry per investigation in `memory_incidents`, a removal list in `memory_exclusions`, and the latest 20 query timings and counts in `memory_history`. The source is revalidated during reads. This favors a small demo over high throughput. Stale sources invalidate entries and incompatible versions require explicit rebuilding. Re-approving a different investigation with identical symptoms can create a separate history item.

| Endpoint | Function |
| --- | --- |
| GET `/api/v1/memory` | Active mode, model revision, embedding version, searchable count, index health and recent timing |
| POST `/api/v1/memory/search` | `query`, optional `top_k` 1–20, `threshold` 0–1, `failure_domain` and `exclude_investigation_id` |
| POST `/api/v1/memory/rebuild` | Re-encode eligible approved packages with the active model |
| DELETE `/api/v1/memory/{investigation_id}` | Exclude a local index entry from future retrieval |

## Reproduce the retrieval comparison

Follow [local setup](HUGGINGFACE_SETUP.md), then run the following command.

```sh
.venv-level2/bin/python evaluation/runner/memory_evaluate.py
```

The [recorded result](../../evaluation/reports/memory-2.1.json) uses 15 synthetic incident descriptions, 17 independently phrased queries with a single relevant case each, and three unrelated controls. No fixtures enter application storage. Both methods use K=3 and a score floor of 0.20. Warm latency covers query encoding and scoring, excluding setup, SQLite source revalidation and network time. The API separately measures retrieval including validation.

| Metric | MiniLM | Keyword cosine |
| --- | ---: | ---: |
| Recall@3 | 100% | 23.53% |
| Precision@3 | 33.33% | 7.84% |
| MRR@3 | 0.9412 | 0.2353 |
| Wrong first result across 17 relevant queries | 2 | 0 |
| Abstentions across 17 relevant queries | 0 | 13 |
| False matches on unrelated controls | 1/3 | 1/3 |
| Mean warm latency | 1.5021 ms | 0.0374 ms |

Empty ranks count against precision, so one relevant case caps Precision@3 at one third. Missing results contribute zero to reciprocal rank. MiniLM found more relevant cases on these examples, while returning two incorrect first hits. The small, manually authored corpus cannot establish production performance or improved diagnosis accuracy.
