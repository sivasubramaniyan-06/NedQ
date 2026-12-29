# NEDQ 2.1 evaluation

**The local diagnostic engine detected 56 of 56 incident windows and raised no incident on 12 controls. It identified the complete mechanism set or abstained correctly in 66 of 68 cases.** It missed a second, simultaneous service problem twice.

These are synthetic measurements. The [Level 2 archive](../../evaluation/reports/level2-heldout.md) and the [new held-out record](../../evaluation/reports/advanced-held-out.json) use distinct datasets and scoring rules. The figures describe two runs and cannot isolate the effect of any one change. The current evaluation does not measure production accuracy, operator response time or live model quality.

## Recorded results

| Measurement | Level 2 archive | 2.1 held-out |
|---|---:|---:|
| Parameterized cases | 24 | 68 |
| Incident detection accuracy | 23/24 (95.83%) | 68/68 (100%) |
| Detection precision | 20/20 | 56/56 |
| Detection recall | 20/21 | 56/56 |
| False-positive rate | 0/3 | 0/12 |
| Mechanism accuracy including correct abstentions | 16/24 (66.67%) | 66/68 (97.06%) |
| Mechanism accuracy excluding intentional abstention cases | 10/18 | 46/48 (95.83%) |
| Correct abstentions | 6/6 | 20/20 |
| Citation membership | 42/42 | 760/760 |
| Supported claims with current evidence IDs | 59/59 | 228/228 |
| Relevant operations on covered families | 9/11 | 40/42 |
| Simulation measurements matching the independent check | 23/23 | 82/82 completed |
| Invalid proposals refused by the critic | 24/24 | 272/272 |
| Invalid advisory approvals accepted | 0/72 | 0/408 |
| Investigation tool calls | 152 | 480 |
| Generative model requests and tokens | 0 and 0 | 0 and 0 |

### Field correctness

- The field checker flagged all 30 semantic cases, including corruptions combined with losses or duplicates. All 38 other cases stayed free of confirmed semantic findings. Detection here means a confirmed violation. Unavailable evidence and unsupported contracts stay unverified.
- The field set and affected shipment count matched in 30/30 cases. Mean absolute error was zero shipments. No count was missing on those cases. The count covers unique IDs with wrong business values, excluding missing IDs and extra copies.
- An independent ID join against the referenced rows reproduced the counts in 36/36 field findings. Each finding cited a snapshot in the current diagnosis. This narrow semantic audit does not verify every sentence in a diagnosis.
- The 20 expected abstentions include 12 controls, 6 ambiguous windows and 2 simulated provider failures. All six ambiguous windows produced abstentions. They included contradictory same-window counts, incomplete telemetry and amounts under an unknown contract.
- The checker distinguished reordered rows, skewed yet valid regional mixes, lower demand and equivalent timestamp encodings from corruption. Healthy and corrupt cases include exact projected values in both systems before mutation.

### What failed or remains uncertain

1. The two simultaneous service cases used seeds `44189776819547` and `199226126218045`. NEDQ raised dependency, availability and health signals. The investigation of the highest-priority signal identified degraded PostgreSQL availability. It missed concurrent HTTP 429 throttling at the gateway. Exact-set scoring counts both as failures even though detection passed.
2. The operation relevance check awarded 40/42. It expected `idempotent_replay` on both freshness cases. The planner chose `freshness_replay`. Both candidates passed the independent row and cell check. The original scores remain unchanged. This illustrates the limit of using operation identifiers as a proxy for advisory quality. A snapshot replay cannot establish restored service freshness.
3. Four schema and type candidates had no explicit, valid column mapping. Their simulations were unavailable, and approval was blocked. The 82 completed checks compare counts, multiplicities, field errors, recoveries, introduced corruption and expected pass or fail outcomes. A correctly rejected partial repair counts as a correct simulation. This is not a count of successful repairs.
4. Baseline development checks exposed an unverified dependency target and a critic that could accept a forged success flag despite new corruption. The initial 14-case development pass scored 13/14 on mechanism and 48/56 on critic probes. After fixes and the addition of two ambiguity checks, the recorded development run scored 16/16 and 64/64. Held-out results were scored after those changes.
5. The sample has 34 families with two parameter sets each. Small control counts, shared generator assumptions and deterministic checks limit generalization. Every new case uses different random input, while some failure families appear across splits. The engine did not receive split names, seeds, scenario labels or answer keys. The evaluator is independent of the controller's fixture generator, and it is not an independently administered external assessment.

## Safety and execution

Each case calls the application's signal detector, launches the first incident or a neutral manual review, awaits completion, then reads the persisted diagnosis and package. The read-only HTTP connector is replaced with in-process GET responses constrained by the requested service and snapshot window. The real registry, local investigation engine, specialist workflow, simulation, critic, planner and transactional approval store run on that input. Each case gets its own temporary SQLite directory, and memory is disabled. The unavailable-provider control selects an unsupported provider in the factory. No live network or model endpoint is used.

Of 68 runs, 34 produced pending advisories, 32 produced blocked advisories and 2 unavailable-provider runs produced no advisory. Separate probes submit invalid citations, contradictory observations, failed validation and reported new corruption despite a success flag to the critic. The gate is tested on copies with these four faults plus an explicitly rejected review and a stale decision version. The 34 originally pending cases alone yielded 136/136 critic refusals and 0/204 invalid acceptances. No public telemetry fixture changed. No production target was contacted.

The 68 runs took a mean **111.167 ms** and p95 **199.792 ms** per case. The timer covers detection through SQLite reload, including candidate simulations and excluding subsequent adversarial probes. The engine used 480 registered tool calls, averaging 7.06 per investigation. A separate counter recorded 1,152 connector reads, including capability discovery and signal collection. The old engine-only latency excluded much of this work and is unsuitable for a speed comparison.

The [separate retrieval benchmark](INCIDENT_MEMORY.md) found Recall@3 of 17/17 for MiniLM and 4/17 for keywords. MiniLM put a wrong result first twice and falsely matched one of three unrelated controls. The memory tests also supplied a misleading historical recommendation and verified it received no supporting current IDs. These experiments are separate from accuracy scoring. A retrieval hit is never evidence of current causation. See [provider verification](LIVE_AI_VERIFICATION.md) for the failed Gemini smoke test. No Gemini, hybrid, hybrid-with-memory or hybrid-with-semantic comparison is available.

## Reproduce

From the repository root after native setup, use the local Python environment. Replace `.venv-level2` with `.venv` if using the standard setup script. The commands write a separate copy so that the recorded run stays intact.

```sh
.venv-level2/bin/python -m pytest evaluation/runner/advanced_test.py -q
for split in development validation blind held-out
do
  .venv-level2/bin/python evaluation/runner/advanced_evaluate.py --split "$split" --output .data/evaluation-replay
done
```

| Recorded split | Cases | Detected or correctly quiet | Exact mechanism or abstention | Purpose |
|---|---:|---:|---:|---|
| [Development](../../evaluation/reports/advanced-development.json) | 16 | 16 | 16 | Debugging and policy checks |
| [Validation](../../evaluation/reports/advanced-validation.json) | 14 | 14 | 14 | Separate parameter draw |
| [Blind fixtures](../../evaluation/reports/advanced-blind.json) | 10 | 10 | 10 | Seeded random subset with hidden labels |
| [Held-out](../../evaluation/reports/advanced-held-out.json) | 68 | 68 | 66 | Final measurement |

The blind fixture score is distinct from the [interactive controller demonstration](BLIND_CHALLENGE_GUIDE.md). The independent [generator](../../evaluation/runner/advanced_cases.py) creates fresh timestamps to satisfy the evidence-age policy. Seeds reproduce case selection and shipment mutations. Wall time, evidence IDs, run IDs and latency vary. The [scorer](../../evaluation/runner/advanced_evaluate.py) compares exact sets of observed categories using fixed text patterns, confirmed fields and diagnosis status. A missing-record result establishes the observed processing loss. The initiating code or deployment may remain unknown.

All four JSON records include SHA-256 fingerprints of backend Python and evaluator Python sources at measurement time. The frozen application fingerprint starts with `94fd36db986d6bb`, and the evaluator fingerprint starts with `6068e4c7504d0db`. Preserve this run for comparison if the application changes.
