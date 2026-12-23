# Hackathon Presentation Outline

1. **Operational problem** — Abnormal signals can be symptoms of failures distributed across data services and pipelines.
2. **NEDQ outcome** — Evidence-backed diagnosis with explicit uncertainty and read-only operation.
3. **System architecture** — Platform telemetry → connector → signal and investigation workflow → evidence-backed report.
4. **Investigation lifecycle** — Signal validation, evidence retrieval, alternative evaluation, diagnosis, and termination limits.
5. **Read-only integration** — SwiftShip-compatible contract, scoped identity, endpoint allowlist, and sanitisation.
6. **Live demonstration** — Healthy baseline, isolated fault, observed signal, retrieved evidence, diagnosis.
7. **Evidence interface** — Show real tool results and evidence IDs; distinguish supporting, contradicting, and missing evidence.
8. **Evaluation method** — Blind reference scenarios with ground truth kept outside agent tools; present only measured results.
9. **Current limitations** — Label local diagnostic mode, provider verification status, and untested integration boundaries.
10. **Extension path** — Dynamic provider-driven investigation and human-reviewed remediation proposals beyond the current diagnosis-synthesis adapter, while keeping execution out of NEDQ.

Only include screenshots or result values captured from the actual implementation. Do not present planned Level 2 work as implemented.
