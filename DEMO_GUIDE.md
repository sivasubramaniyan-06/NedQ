# Judge Demonstration Guide

All scenarios use the local synthetic reference platform. Fault controls are on a separate local controller and are not available to NEDQ.

## Demo A — Silent incorrect transformation

1. Start the stack and show `/api/v1/health`, service health, and the initial source-to-analytics reconciliation.
2. Introduce a filter fault through the controller:

   ```sh
   curl -sS -X POST http://127.0.0.1:8101/control/fault \
     -H 'Content-Type: application/json' \
     -H "X-Control-Token: ${REFERENCE_CONTROL_TOKEN:-local-demo-control-token}" \
     -d '{"name":"incorrect_filter","options":{"excluded_region":"west"}}'
   ```

3. Show that service and pipeline health remain successful while reconciliation reports a source/analytics discrepancy.
4. Start NEDQ from the observed reconciliation signal. Follow the selected tools and evidence links in the investigation workspace.
5. Show the diagnosis only when the evidence supports it. Confirm every causal-chain step has evidence or is marked uncertain.
6. Reveal the controller's selected fault after the report is complete, then reset the reference fixture.

## Demo B — Blind random incident

1. Reset and allow the reference platform to report healthy telemetry.
2. Have the operator introduce a random fault with the local controller. Keep the controller response and ground-truth panel hidden from NEDQ and the investigator.
3. Start from the observed signal, wait for the NEDQ report, and save the sanitised report.
4. Reveal ground truth in the controller only after the NEDQ report is complete. Record mechanism, evidence validity, uncertainty, tool count, and duration.
5. Reset the fixture before the next run.

## Demo C — Expected demand variation

1. Reset the fixture and request `low_demand` from the controller.
2. Compare source and analytics counts over the same eligibility window.
3. NEDQ should retain the expected-business-variation hypothesis when source and processed counts agree. It must not claim an ingestion or transformation failure without supporting evidence.

## Demo D — Insufficient telemetry

1. Reset the fixture and request `telemetry_unavailable`.
2. Start an investigation from an observed signal or submit a manual signal describing the missing telemetry.
3. Show the structured unavailable tool result and missing-information list. The diagnosis should report insufficient evidence rather than assert an unobserved cause.

## Controller examples

Use `POST /control/fault` with `{"name":"failed_pipeline"}`, `{"name":"schema_mismatch"}`, `{"name":"missing_records"}`, `{"name":"duplicate_records"}`, `{"name":"delayed_ingestion"}`, `{"name":"dependency_unavailable"}`, or `{"name":"log_injection"}`. Keep controller credentials separate from NEDQ. Use `POST /control/reset` with `{"confirm":true}` to return the fixture to baseline.

## Autonomous reliability check

The live monitor supports manual and autonomous modes through `POST /api/v1/monitor/mode`.
In verified runs, autonomous mode started investigations for live `failed_pipeline`
signals, then cleared active-signal state after `POST /control/reset`.
The monitor remained healthy with `last_error: null`.

## Live Gemini status

Gemini `gemini-3.5-flash-lite` passed connection validation and structured hypothesis
calls in 2026-12-23 testing. The final unseen suite showed live-provider failures and
provider-unavailable states for several scenarios, so it must not be presented as a
reliable Gemini diagnosis run. The key remains in the git-ignored local `.env` only.

## Hybrid demonstration

Configure `NEDQ_LLM_PROVIDER=hybrid` on the backend and provide the Gemini key/model
only in the git-ignored local `.env`. The workspace should report `Hybrid evidence engine`.
NEDQ collects local evidence first, asks Gemini for alternatives and missing evidence,
and rejects unsupported citations. If Gemini returns 429/503, times out, or produces an
invalid structured response, the UI reports degraded fallback and continues from the
evidence-backed local assessment.

For a concise spoken walkthrough, see [docs/demo-script.md](docs/demo-script.md).
