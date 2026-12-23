# Three-Minute Demo Script

Use only an isolated reference environment. The testing controller changes the reference platform, never a monitored production system. Keep the expected answer out of NEDQ's visible tool surface.

1. **0:00–0:25 — Establish baseline.** Open Overview and show the connected reference platform, current service status, and recent telemetry. State whether NEDQ is in local diagnostic mode or live AI mode.
2. **0:25–0:50 — Introduce a fault.** Use the separate reference-platform test controller (`POST /control/fault` on port 8101 with its `X-Control-Token`) to stop or disrupt an isolated pipeline. Do not pass the scenario label or expected cause to NEDQ.
3. **0:50–1:15 — Observe the signal.** Show the changed pipeline/service telemetry and the resulting signal. Point out the event time and affected service.
4. **1:15–2:20 — Investigate.** Start an investigation. Show actual registered read-only tool calls, returned evidence IDs and source timestamps, hypotheses, and how evidence supports or weakens the alternatives. Do not show hidden chain-of-thought.
5. **2:20–2:45 — Report.** Review diagnosis, confidence, evidence references, contradictions, and missing information. Emphasize the advisory-only boundary.
6. **2:45–3:00 — Compare and reset.** Only after NEDQ finishes, compare with the test controller's ground truth. Reset the isolated reference platform independently of NEDQ.

Optional extension: show a healthy or low-traffic case and explain that a quiet interval alone is not enough to claim an outage. Only use this if that behavior has been verified in the current build.
