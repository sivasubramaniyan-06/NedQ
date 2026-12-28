# Five-Minute Demo Script

Use only an isolated reference environment. The testing controller changes the reference platform, never a monitored production system. Keep the expected answer out of NEDQ's visible tool surface.

1. **0:00–0:50 — Establish baseline.** Open Executive Overview. Show connected systems, healthy services, reconciliation data, provider mode, and monitoring status.
2. **0:50–1:20 — Introduce a silent fault.** Use the separate reference controller to apply `missing_records` or `incorrect_filter`. Do not reveal the scenario label to NEDQ.
3. **1:20–1:55 — Observe the signal.** Open Live monitor or Incidents and show the reconciliation discrepancy while service health remains green.
4. **1:55–3:15 — Investigate.** Start an investigation. Show tool execution, evidence IDs, hypotheses, uncertainty, fallback status, and causal links. Do not show hidden chain-of-thought.
5. **3:15–3:50 — Review evidence.** Open Evidence explorer and inspect a sanitized payload. Confirm citations refer to evidence returned by registered tools.
6. **3:50–4:25 — Compare and reset.** Reveal the isolated controller fault only after the report, then reset the fixture outside NEDQ.
7. **4:25–5:00 — Close with readiness.** Open Evaluation, show actual saved reports, and explain provider limitations honestly. Show that no paid service or external SwiftShip endpoint was used.

Optional extension: show a healthy or low-traffic case and explain that a quiet interval alone is not enough to claim an outage. Only use this if that behavior has been verified in the current build.
