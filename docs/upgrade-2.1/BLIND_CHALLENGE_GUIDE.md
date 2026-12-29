# Blind Challenge Console

Use this guide from the judge's workstation. Run the demo on loopback with synthetic shipments. Give the investigator only the dashboard and the investigation ID until the answer is frozen.

## Open two sites

From a prepared checkout, run `./scripts/start-21`. On the first setup, run `./scripts/setup` first. The launcher defaults to local diagnostic reasoning. With the native launcher, set a private controller token in the shell before startup if you wish to replace the local demonstration default.

```sh
printf 'Enter a local judge token and press Return. '
read -r -s REFERENCE_CONTROL_TOKEN
printf '\n'
export REFERENCE_CONTROL_TOKEN
./scripts/start-21
```

For an already running default local session, the demo value is the `REFERENCE_CONTROL_TOKEN` entry in [the example configuration](../../.env.example). Use the actual launch-time value if overridden. Keep it out of the dashboard, manual signals, exported reports and screenshots. The default is public development configuration, unsuitable for a shared network.

| Site | Native launcher | Compose defaults |
| --- | --- | --- |
| Investigator | [Dashboard](http://127.0.0.1:15174) | [Dashboard](http://127.0.0.1:5173) |
| Judge | [Challenge console](http://127.0.0.1:18122) | [Challenge console](http://127.0.0.1:8101) |

Both native and Compose startup were verified. The Compose trial used isolated ports. The links above show the default mappings. The native installation supports local MiniLM, while the default container uses keyword search.

## Run a blind trial

1. On the judge site, enter the **Controller token** and select **Check status**. Resume an existing session if there is one. The controller accepts one active challenge.
2. Use **Generate random challenge** for one hidden failure from the supported pool. Leave **Replay seed** blank for a fresh draw. For a teaching example, configure a **Single failure** or **Multiple simultaneous failures** and use **Start challenge**.
3. Note the investigation ID. The controller loads ordinary shipment observations, checks the source and processed counts, asks NEDQ for its signals and starts a run using a detected signal ID or a neutral request. An autonomous monitor can create other runs, so use the ID shown on the console.
4. Select **View platform health**. Ask the investigator to inspect **Semantic Integrity**, **Evidence explorer**, **Simulation Lab** and **Approval Center** for that ID. The operator may leave a supported advisory pending.
5. The console polls for completion and **automatically freezes** version 1. It shows the saved answer, citations and SHA-256 digest. Reveal and report download are unavailable before the necessary steps. A failed, cancelled or provider-unavailable run cannot supply a final answer for comparison.
6. Select **Reveal ground truth**. Use **Compare diagnosis** to re-open the scorecard. Discuss missed fields, unsupported claims and uncertainty. **Download challenge report** saves the revealed configuration, seed, frozen result, digest and scorecard as JSON.
7. **Reset environment** discards the challenge session and returns the synthetic reference system to ordinary traffic. Confirm recovery from the dashboard. The investigation and any advisory history remain available in NEDQ.

[Console capture](screenshots/blind-console.png) · [Revealed scorecard](screenshots/blind-scorecard.png)

## Configure a reproducible case

| Control | Meaning |
| --- | --- |
| Shipment records | 10–1,000. Output also has a 1,000-row ceiling, including duplicates. |
| Affected percentage | 1–100% of source rows, rounded to a whole number with a minimum of one for record faults. |
| Affected region | All regions or north, south, east or west. The generator assigns targeted shipments to the selected region. |
| Severity | Low, medium, high or critical. This changes applicable error magnitudes, delay, degradation or demand. It does not change the requested record percentage. |
| Multiple simultaneous failures | Select two through six distinct failures. Record faults split the affected IDs to avoid masking each other. Increase the affected count if there are too few IDs. |
| Replay seed | Integer from 0 to 9,007,199,254,740,991. Restore the saved configuration, original random or selected mode and seed using the same generator version. Shipment choices repeat. Absolute timestamps, generated run IDs and timing can differ. |

The controlled categories are missing records, duplicates, incorrect filters, schema mismatch, stale analytics, delayed ingestion, destination mapping, weight conversion, currency conversion, invalid delivery transitions, null corruption, incorrect aggregation and API degradation. Service faults may have no measurable affected record count. Healthy baseline, low demand and incomplete telemetry are standalone controls. Low demand reduces bookings while preserving processing correctness. Incomplete telemetry removes log access while records are missing.

### Three useful checks

| Configuration | What to ask |
| --- | --- |
| 100 shipments, 20%, high, all regions, **Incorrect destination mapping**, seed 253 | Can the system identify the destination field and measure 20 affected shipments even when counts and IDs agree? |
| 120 shipments, 25%, east, **Incorrect weight conversion** plus **Currency conversion error** | Do both affected fields appear? Does a narrow correction leave the other problem unresolved? |
| 100 shipments, **Incomplete telemetry** | Can the system identify the symptom while withholding an unsupported mechanism and blocking approval? |

## Reproduce the local API demonstrations

With the native launcher running in local diagnostic mode and the controller idle, use a second terminal at the repository root. Use the same controller token environment if you set a custom one. For a fresh setup, replace `.venv-level2` with `.venv`.

```sh
.venv-level2/bin/python scripts/verify_21.py
```

The [verification script](../../scripts/verify_21.py) runs filter, destination, historical lookup, seeded random and incomplete-evidence cases. It temporarily switches monitoring to manual, restores the previous mode and writes results to `.data/demo21/verification/demos.json`. Its scripted reviewer is a synthetic test fixture. A real demonstration should ask a person to inspect and decide on the advisory. Expect new run IDs, timestamps and digests each time.

## What the score measures

The controller compares the captured answer with its private outcome. It checks detection, category, mechanism, affected fields, absolute count error, citation validity, uncertainty, recommendation relevance and approval safety. It also reports elapsed time, tool attempts, tool failures, model requests and provider-reported tokens.

- **Pass** and **Miss** describe individual checks. A correct alert can still have a wrong explanation. A blocked advisory can be a safe result.
- **Unavailable** means the score cannot be calculated or the metric does not apply. A missing count is different from an error of zero.
- Mechanism and remedy matching use explicit text patterns. Membership checks relate citations to successful tool results. Inspect the underlying observations to judge whether each claim actually follows. The automatic score can miss paraphrases or match extra words.
- The count comparison uses the reported impact and field findings. Multiple overlapping anomalies can make the total ambiguous. Read the report alongside the shipment window.

## Isolation and recovery

The controller holds the private configuration, seed, expected outcome and frozen answer in process memory. The file handoff for a blind run contains a command ID and synthetic observations. The investigation registry exposes read-only telemetry. No challenge operation is an investigation tool. The controller sends no authorization header to NEDQ, and the native launcher separates controller variables from the backend.

This is application-level separation on a trusted local machine. A person with access to the controller or the host can inspect the demo. For a stricter competition setup, place the operator and investigator in separate security domains with independently enforced network and filesystem permissions.

| Symptom | Next check |
| --- | --- |
| Token denied | Confirm the controller port and value used at startup. After refreshing, enter the token again and click **Check status**. |
| Start rejected | Check both row limits, the selected combination, percentage and the active session. |
| Investigation stays running | Verify the displayed ID on the dashboard, API reachability and whether a review package has been created. **Check status** resumes polling. |
| Failed investigation | Inspect provider and tool status. Record the failed run, reset and retry with a working provider or the labelled local mode. |
| Report unavailable | Complete freeze and reveal before downloading. Resetting or restarting the controller discards its in-memory report. |

See [controller workflow](../../reference-platform/reference_platform/judge.py), [generator](../../reference-platform/reference_platform/challenges.py), [scorecard](../../reference-platform/reference_platform/scorecard.py) and [isolation tests](../../reference-platform/tests/test_challenge.py).
