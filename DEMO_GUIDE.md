# Judge demonstration guide

Run the stack using [QUICKSTART.md](QUICKSTART.md), with autonomous monitoring and local diagnostics. All faults below affect the local synthetic reference platform only. The controller is separate from NEDQ's read-only connector.

## Demo A: silent data failure

1. Show healthy services and baseline reconciliation in Live Monitor.
2. Introduce a transformation filter fault using the operator controller:

   ~~~sh
   curl -sS -X POST http://127.0.0.1:8101/control/fault \
     -H 'Content-Type: application/json' \
     -H "X-Control-Token: ${REFERENCE_CONTROL_TOKEN:-local-demo-control-token}" \
     -d '{"name":"incorrect_filter","options":{"excluded_region":"west"}}'
   ~~~

3. Wait for the monitor to detect the discrepancy, or start an investigation from the observed signal. Show the service health and the reconciliation evidence together.
4. Open Agent Control Room and the investigation trace. Follow evidence references to the diagnosis; inspect uncertainty and competing hypotheses.
5. Open Simulation Lab. Compare supported options and their assumptions. A simulated result is limited to the snapshot and does not guarantee production recovery.
6. In Approval Center, open the automatically prepared advisory. Review risks, validation, rollback and critic findings. Record a decision only if the backend permits it. Download JSON or HTML. Approval does not execute changes.
7. Reset the synthetic fixture separately:

   ~~~sh
   curl -sS -X POST http://127.0.0.1:8101/control/reset \
     -H 'Content-Type: application/json' \
     -H "X-Control-Token: ${REFERENCE_CONTROL_TOKEN:-local-demo-control-token}" \
     -d '{"confirm":true}'
   ~~~

8. Show recovery in the monitor. Keep controller responses and fault labels away from the investigator.

## Demo B: legitimate low demand

After reset, use the same controller endpoint with `{"name":"low_demand"}`. Compare source and processed records over the same window. A volume drop with complete reconciliation is not proof of data loss; inspect the diagnosis and avoid creating an unsupported change advisory. Reset afterward.

## Demo C: insufficient telemetry

After reset, use `{"name":"incomplete_evidence"}`. The reference reports a record mismatch while structured logs are unavailable. Inspect the missing evidence and blocked advisory. Reset afterward.

## Five minute flow

Spend roughly one minute on the healthy baseline, two on evidence and specialist decisions for the silent failure, one on simulation and one on the human gate. Use low demand and missing telemetry as follow-up demonstrations. See [docs/demo-script.md](docs/demo-script.md) for the earlier presentation outline.
