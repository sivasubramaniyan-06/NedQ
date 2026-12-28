# Evaluation Protocol and Status

## Current status

The latest generated evaluation report is `evaluation/reports/latest.json` and `evaluation/reports/latest.md`. It currently records **0 executed HTTP scenarios** and all accuracy, citation, duration and tool-coverage metrics are unavailable. The passing mocked harness tests are not diagnostic evaluation results. Do not quote an accuracy or readiness score from the scenario definitions alone.

The suite files contain 12 core cases and 3 held-out parameter variations. They cover healthy and low-demand baselines, pipeline and schema failures, missing and duplicate records, freshness, unavailable evidence, and varied reconciliation conditions. Scenario IDs and expected causes are evaluation ground truth; NEDQ's investigation connector cannot read those files or query the control service.

## Runner flow

```mermaid
flowchart TD
  SC[Training + held-out scenario files] --> E[Evaluation runner]
  E -->|POST reset / POST fault| C[Reference controller :8101]
  C -. applies isolated fixture state .-> R[Reference telemetry API :8100]
  R -->|normal telemetry GETs| N[NEDQ API :8000]
  E -->|GET signals / POST investigation / poll result| N
  N --> I[Investigation, evidence and diagnosis]
  I --> S[Score detection, domain, citations, source/tool coverage, uncertainty, duration]
  S --> J[JSON + Markdown report]
  E -->|POST reset| C
```

The controller resets the fixture before and after each scenario. Automatic cases wait for a signal and start the investigation from the observed signal ID; manual cases submit a neutral service/summary signal. The agent receives ordinary telemetry and not the scenario's expected answer. The evaluator reports training and held-out suites separately and groups results by runtime mode (`local_diagnostic`, `live_ai`, `provider_unavailable`, or test double where applicable).

## Metrics and interpretation

When actually run, the evaluator records detection correctness, failure-domain match, evidence citation validity, supporting source shape, expected tool coverage, uncertainty handling, duration, tool calls, model calls and mode. Phrase match for cause and causal-chain wording is a heuristic, not proof of causal correctness. Citation validity checks that referenced IDs exist in the returned investigation. The source check verifies source fields and registered tool names.

The harness records NEDQ API methods and controller methods. It cannot independently inspect NEDQ's outbound telemetry requests, so the actual HTTP method used against telemetry is marked unverified by this harness. The typed registry and fixed connector code enforce GET-only behavior, but the evaluation output is not an independent network audit.

## Run after services are available

Start NEDQ and the reference telemetry/controller services first. Then run the evaluator from the repository root using the backend environment:

```sh
.venv/bin/python evaluation/runner/evaluate.py
```

The command overwrites `evaluation/reports/latest.json` and `.md`. Docker Compose status and evaluator HTTP execution have not yet been verified in the current workspace. Record the report's sample counts and modes alongside any metric you present.
