# NEDQ 2.0 development plan

## Goal

Extend the Level 1 read-only investigation workspace with evidence review, isolated remedy simulation, and a human advisory gate. Preserve the reference platform boundary and existing investigation paths.

## Work sequence

1. Audit the existing engine, routes, deployment, tests and proposed patch; retain compatible behavior and record the baseline.
2. Strengthen evidence selection and distinguish a failure mechanism from a symptom. Record scope, provenance and uncertainty.
3. Add typed specialist state, decision events and bounded read-only tool access. Use the existing Python state machine and asynchronous specialist review rather than introducing a second orchestration framework.
4. Add a bounded record snapshot and fixed operations in ephemeral DuckDB. Compare observed and simulated results.
5. Generate evidence-linked advisory options, independently challenge them, and enforce versioned human decisions in the backend.
6. Expose actual execution, simulation, impact and approval state in the frontend.
7. Run regression, policy, simulation and browser checks; exercise the local controller separately and record actual evaluation results.
8. Update the guides, sample exports, limitations and submission checklist. Commit milestones locally for review.

See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) and [TEST_RESULTS.md](TEST_RESULTS.md) for the current verification boundary.
