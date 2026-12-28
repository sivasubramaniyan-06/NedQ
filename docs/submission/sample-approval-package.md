# Sample Advisory Approval Package

> **SAMPLE ONLY — pending human review.** This is a static Level 1 submission artifact, not a completed Level 2 automation feature. No remediation has been executed, and NEDQ does not dispatch the proposed actions.

Machine-readable package: [`sample-approval-package.json`](sample-approval-package.json). Source trace: [`investigation-trace-inv-c213ffae.json`](investigation-trace-inv-c213ffae.json).

## Incident summary

- **Source:** verified synthetic Docker investigation `inv-c213ffae`
- **Service/domain/severity:** `analytics-pipeline` / reconciliation / high
- **Mode:** deterministic `local_diagnostic`; 8 read-only tool calls, 0 LLM calls
- **Observed diagnosis:** “Missing shipment records were detected in reconciliation (2 missing).”
- **Confidence:** medium band; numeric confidence unavailable.
- **Approval:** **PENDING**; no approver or approval timestamp recorded.

## Evidence basis and uncertainty

`ev-c2e9032f5b8b1fc5` reports 10 source records, 8 analytics records, 2 missing and 0 duplicates for the requested window. `ev-37fc9151a1c099b9` reports the same counts and 0.8 completeness for its investigation-window query. Both are citations from the actual returned evidence.

The initial signal said 31 records were missing; `ev-9263bd75829d785c` also reported 31 missing in a freshness response without the same explicit start-window argument. Those counts are not a single consistent snapshot. Pipeline status was reported healthy (`ev-d9e94214ef5d193d`), and logs/schema queries returned no matching items (`ev-099abdd1f9b88d7b`, `ev-e5b958500a32ea6e`). The trace therefore supports a data mismatch, but does **not** establish its mechanism, exact full-window record set, or downstream impact. The source diagnosis's numeric confidence is null.

## Proposed actions (not executed)

1. **Read-only validation:** choose one fixed time window and compare source and analytics unique record IDs, counts, and duplicate counts. Retain the exact snapshots and query bounds.
2. **Owner investigation:** ask the analytics-pipeline owner to inspect transformation/filter configuration and run history for the confirmed missing IDs. The existing evidence does not prove a filter or pipeline defect.
3. **Conditional repair:** only after cause confirmation and separate human approval, use the platform owner's existing idempotent replay runbook for the verified missing IDs. Do not broadly replay or rebuild the analytics dataset.

## Potential impact and risks

The directly observed scope is an analytics-pipeline reconciliation mismatch. Downstream impact and the final affected-record count are unquantified. A broad or incorrectly bounded replay could duplicate records, change valid aggregates, or affect consumers; rerunning against inconsistent time windows could also obscure the issue.

## Validation and rollback

Before a separately approved change, record the fixed time window and exact source/destination ID sets. Afterward, recheck that-window reconciliation, duplicate count, completeness, pipeline health, and relevant downstream outputs; retain post-change evidence and observe signal recovery.

Nothing has changed, so no rollback is needed for this sample. Before any future replay, the platform owner must identify the supported checkpoint, rollback, or compensating procedure. If validation fails, halt further replay and follow that procedure; NEDQ must not delete or overwrite data.

## Human approval

**Status: PENDING.** Required reviewers: analytics-pipeline owner and data/platform change approver. Approval applies only to the reviewed scope; any write or replay requires a separate explicit authorization and is outside NEDQ's current capabilities.
