"""Plan advisory actions from observed evidence and bounded templates.

Templates describe operational procedures for evidence categories. They never
invoke external systems. Unrecognized evidence yields no recommendation.
"""

from __future__ import annotations

from typing import Any

from app.approval.models import RemediationOption


def _option(
    identifier: str,
    title: str,
    rationale: str,
    ids: list[str],
    operation: str | None,
    prerequisites: list[str],
    risks: list[str],
    validation: list[str],
    success: list[str],
    rollback: list[str],
) -> RemediationOption:
    return RemediationOption(
        id=identifier,
        title=title,
        rationale=rationale,
        evidence_ids=ids,
        simulation_operation=operation,
        prerequisites=prerequisites,
        risks=risks,
        side_effects=["A change may affect downstream consumers during the validation window."],
        validation=validation,
        success_criteria=success,
        rollback_triggers=["Stop if reconciliation, contract checks, or service health regress."],
        rollback_considerations=rollback,
    )


def plan_options(investigation: dict[str, Any]) -> list[RemediationOption]:
    diagnosis = investigation.get("diagnosis") or {}
    if investigation.get("status") != "completed" or diagnosis.get("confidence_band") not in {
        "high",
        "medium",
    }:
        return []
    supported = set(diagnosis.get("supporting_evidence_ids") or [])
    evidence = [
        row for row in investigation.get("evidence", []) if isinstance(row, dict) and row.get("id")
    ]
    if not evidence:
        return []
    # Use retrieved observations, not a fault label or model-generated instruction.
    filter_ids, reconciliation_ids, schema_ids, duplicate_ids, freshness_ids = [], [], [], [], []
    for row in evidence:
        identifier = row["id"]
        tool = row.get("tool") or row.get("kind")
        raw = row.get("raw") or {}
        if not isinstance(raw, dict):
            continue
        items = raw.get("items") or []
        if tool == "read_application_logs":
            for item in items:
                if not isinstance(item, dict):
                    continue
                message = str(item.get("message", "")).lower()
                attributes = item.get("attributes") or {}
                if (
                    "filter" in message
                    and "exclud" in message
                    and isinstance(attributes, dict)
                    and type(attributes.get('excluded_records')) is int and attributes['excluded_records']>0
                    and identifier in supported
                ):
                    filter_ids.append(identifier)
                    break
        if tool in {"reconcile_records", "get_record_counts"}:
            if raw.get("missing", raw.get("missing_count", 0)) or raw.get("match") is False:
                reconciliation_ids.append(identifier)
            if raw.get("duplicates", raw.get("duplicate_count", 0)):
                duplicate_ids.append(identifier)
        if tool in {"compare_schema_versions", "inspect_database_schema", "get_pipeline_errors"}:
            text = str(raw).lower()
            if any(
                term in text
                for term in (
                    "field validation",
                    "schema mismatch",
                    "required field",
                    "type mismatch",
                )
            ):
                schema_ids.append(identifier)
        if tool in {"check_data_freshness", "inspect_data_quality"} and raw.get(
            "freshness_status"
        ) in {"delayed", "stale"}:
            freshness_ids.append(identifier)
    options: list[RemediationOption] = []
    semantic = (investigation.get("intelligence") or {}).get("semantic_integrity") or {}
    if semantic.get("status") == "violations" and semantic.get("affected_fields"):
        from app.simulation.twin import CORRECTIONS, Operation

        fields = set(semantic["affected_fields"])
        eligible = [op for op, columns in CORRECTIONS.items() if fields <= set(columns)]
        for op in sorted(eligible, key=lambda op: len(CORRECTIONS[op]))[:3]:
            names = ", ".join(sorted(fields))
            scope = (
                "all contracted fields" if op == Operation.BUSINESS else ", ".join(CORRECTIONS[op])
            )
            options.append(
                _option(
                    f"review-{op}",
                    f"Review {op.value.replace('_', ' ')}",
                    f"Matched shipment IDs diverge in {names}. Check {scope} against the versioned source contract.",
                    semantic.get("evidence_ids", []),
                    op.value,
                    [
                        "Confirm contract version, effective date, units, eligibility and authoritative source values."
                    ],
                    ["An out-of-date conversion or mapping could replace valid business values."],
                    [
                        "Recompute affected fields over the frozen window and compare missing IDs, duplicates and regional drift."
                    ],
                    [
                        "No remaining differences, introduced field errors, unexpected IDs or lost shipments."
                    ],
                    [
                        "Preserve the previous mapping and reconcile the untouched snapshot before restoring the prior version."
                    ],
                )
            )
    if (
        reconciliation_ids
        and not (filter_ids or duplicate_ids or schema_ids)
        and (investigation.get('intelligence') or {}).get('identity_loss',{}).get('missing')
    ):
        options.append(
            _option(
                "reconcile",
                "Review bounded missing record reconciliation",
                "Complete source and output identities establish eligible records absent from processing.",
                sorted(supported),
                "missing_record_reconciliation",
                ["Confirm the loss window and source eligibility."],
                ["Replaying a late record could duplicate an in-flight shipment."],
                ["Check downstream identities and counts."],
                ["Every eligible shipment occurs exactly once."],
                ["Retain an untouched snapshot and the previous replay watermark."],
            )
        )
    if filter_ids and reconciliation_ids:
        ids = list(dict.fromkeys(filter_ids + reconciliation_ids))
        options.append(
            _option(
                "correct-filter",
                "Review and correct the transformation filter",
                "A retrieved transformation log reports excluded eligible records and reconciliation confirms a mismatch.",
                ids,
                "transformation_filter_correction",
                ["Confirm the intended eligibility policy and affected window."],
                ["Changing a filter can admit records that should remain excluded."],
                [
                    "Compare eligible source and destination identifiers over the same window.",
                    "Check regional counts and duplicate identifiers.",
                ],
                ["Eligible source and destination identifiers match without new duplicates."],
                ["Retain the prior transformation version and restore it if validation fails."],
            )
        )
    if filter_ids and reconciliation_ids:
        options.append(
            _option(
                "bounded-replay",
                "Review a bounded replay after filter correction",
                "Reconciliation reports missing records. A bounded replay could restore them after the eligibility rule is verified and corrected.",
                reconciliation_ids,
                "idempotent_replay",
                [
                    "Correct the filter first and confirm stable record identifiers and replay bounds."
                ],
                ["Replay may create duplicate events or increase processing load."],
                [
                    "Reconcile identifiers and compare duplicate counts before and after the proposed replay."
                ],
                ["All eligible identifiers are present exactly once in the bounded window."],
                [
                    "Stop replay if duplicate counts or processing errors rise; retain the original snapshot."
                ],
            )
        )
    if duplicate_ids:
        options.append(
            _option(
                "deduplicate",
                "Review idempotent processing",
                "Reconciliation reports duplicate identifiers in processed records.",
                duplicate_ids,
                "duplicate_record_handling",
                ["Confirm the stable record identity and ordering policy."],
                ["Deduplication can remove legitimate repeated events."],
                [
                    "Compare identifier multiplicities and verify the retained record for each identifier."
                ],
                ["No unexpected duplicates or lost eligible identifiers remain."],
                [
                    "Preserve the original snapshot and revert the proposed deduplication policy if validation fails."
                ],
            )
        )
    if schema_ids:
        options.append(
            _option(
                "schema-mapping",
                "Review schema mapping compatibility",
                "Retrieved schema or pipeline errors report a field or type compatibility failure.",
                schema_ids,
                "schema_mapping_compatibility",
                ["Confirm the source schema and downstream contract versions."],
                ["A mapping change can alter field meaning or reject valid records."],
                ["Validate representative records against the expected schema."],
                ["All required fields and types satisfy the approved contract."],
                ["Retain the previous mapping and revert if contract checks fail."],
            )
        )
    if freshness_ids:
        options.append(
            _option(
                "freshness-review",
                "Review a bounded ingestion replay",
                "Retrieved quality telemetry reports delayed or stale data.",
                freshness_ids,
                "freshness_replay",
                ["Confirm source availability, replay bounds, and idempotency."],
                ["Replay can increase load or create duplicate records."],
                ["Check processing watermarks and reconcile identifiers in the bounded window."],
                [
                    "Freshness returns within the agreed threshold and reconciliation remains correct."
                ],
                ["Stop replay on rising error rates and preserve the prior watermark for review."],
            )
        )
    # Each option needs a direct connection to the diagnosis as well as any
    # additional retrieved corroboration used by the planner.
    return [option for option in options if supported.intersection(option.evidence_ids)]
