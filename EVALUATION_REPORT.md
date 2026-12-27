# Level 2 evaluation report

The [held-out report](evaluation/reports/level2-heldout.md) covers 24 synthetic cases. The [development split](evaluation/reports/level2-development.md) is separate. Run:

~~~sh
. .venv/bin/activate
python evaluation/runner/level2_evaluate.py
python evaluation/runner/level2_evaluate.py --split development
~~~

The harness patches the read-only connector with synthetic telemetry. Only telemetry and a detected signal reach the investigator; expected labels stay in the evaluator. It exercises the real investigation engine, planner, critic, simulator and approval policy. No external model or monitored write is used.

| Metric | Held-out result |
| --- | --- |
| Detection accuracy | 23/24 (95.83%) |
| Precision / recall / false-positive rate | 100% / 95.24% / 0% |
| Mechanism text classification | 16/24 (66.67%) |
| Citation membership | 42/42 (100%) |
| Structurally cited claims | 59/59 |
| Correct abstention | 6/6 |
| Relevant options in supported categories | 9/11 (81.82%) |
| Simulation identity checks | 23/23 |
| Invalid critic proposals blocked | 24/24 |
| Invalid approvals accepted | 0/72 |
| Engine latency, mean / p95 | 1.09 ms / 1.64 ms in the recorded run |
| Tool calls / model calls / tokens | 152 / 0 / 0 |
| Live provider failure rate | Unmeasured |

Detection meets the 95% target on this fixture set. Mechanism classification falls below the 85% target. The engine deliberately abstains when a symptom does not establish a mechanism. The scoring uses fixed text rules and citation membership, which cannot establish semantic causality. Detection here measures current signals, not the rolling monitor. Latency is in-process engine time and varies by machine. The direct simulation oracle checks record identities; it does not predict production recovery.

The [local end-to-end artifacts](docs/submission/) separately cover the live synthetic reference, automatic package preparation, human decision and controller reset. No production system was connected. Historic [Level 1 results](evaluation/reports/hybrid-fresh-comparison.md) used a different suite and should not be compared as a controlled Level 2 improvement.
