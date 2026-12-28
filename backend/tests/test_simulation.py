from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.simulation import SimulationRequest, Snapshot, simulate


def snapshot(processed=None, source=None, **changes):
    source = (
        source
        if source is not None
        else [
            {
                "shipment_id": "s1",
                "region": "north",
                "status": "ok",
                "updated_at": "2026-12-23T10:01:00Z",
            },
            {
                "shipment_id": "s2",
                "region": "west",
                "status": "ok",
                "updated_at": "2026-12-23T10:02:00Z",
            },
            {
                "shipment_id": "s3",
                "region": "west",
                "status": "ok",
                "updated_at": "2026-12-23T10:03:00Z",
            },
        ]
    )
    processed = processed if processed is not None else source[:1]
    data = {
        "window_start": "2026-12-23T10:00:00Z",
        "window_end": "2026-12-23T10:10:00Z",
        "observed_at": datetime(2026, 12, 23, 10, 10, tzinfo=UTC),
        "eligibility": "all shipments in the window",
        "source_records": source,
        "processed_records": processed,
        "source_total": len(source),
        "processed_total": len(processed),
        "complete": True,
        "evidence_ids": ["ev-snapshot"],
    }
    return Snapshot.model_validate({**data, **changes})


def test_filter_and_reconciliation_measure_actual_snapshot_records():
    data = snapshot()
    filtered = simulate(
        data,
        SimulationRequest(
            operation="transformation_filter_correction",
            field="region",
            allowed_values=["north", "west"],
        ),
    )
    assert filtered.status == "completed"
    assert filtered.baseline.remaining_missing == 2
    assert filtered.simulated.recovered_records == 2
    assert filtered.simulated.remaining_missing == 0
    assert filtered.validation_passed
    assert filtered.evidence_ids == ["ev-snapshot"]
    partial = simulate(
        data,
        SimulationRequest(
            operation="transformation_filter_correction", field="region", allowed_values=["north"]
        ),
    )
    assert partial.simulated.remaining_missing == 2
    assert not partial.validation_passed


def test_deduplication_and_idempotent_replay_are_bounded_and_non_mutating():
    data = snapshot()
    records = [data.source_records[0], data.source_records[0], data.source_records[1]]
    data = data.model_copy(update={"processed_records": records, "processed_total": 3})
    original = data.model_dump()
    dedup = simulate(data, SimulationRequest(operation="duplicate_record_handling"))
    assert dedup.baseline.duplicate_records == 1
    assert dedup.simulated.duplicate_records == 0
    assert dedup.simulated.remaining_missing == 1
    replay = simulate(data, SimulationRequest(operation="idempotent_replay"))
    assert replay.simulated.recovered_records == 1
    assert replay.simulated.duplicate_records == 1
    assert data.model_dump() == original


@pytest.mark.parametrize("operation", ["missing_record_reconciliation", "freshness_replay"])
def test_reconciliation_and_freshness_replay_use_source_rows(operation):
    result = simulate(snapshot(), SimulationRequest(operation=operation))
    assert result.validation_passed
    assert result.simulated.recovered_records == 2
    assert result.simulated.freshness_seconds < result.baseline.freshness_seconds


def test_schema_conversion_and_null_handling_validate_contracts():
    rows = [
        {
            "shipment_id": "s1",
            "status": "ok",
            "updated_at": "2026-12-23T10:01:00Z",
            "old_count": "12",
            "nullable": None,
        },
        {
            "shipment_id": "s2",
            "status": "ok",
            "updated_at": "2026-12-23T10:02:00Z",
            "old_count": "bad",
            "nullable": "x",
        },
    ]
    data = snapshot(source=rows, processed=rows)
    mapped = simulate(
        data,
        SimulationRequest(
            operation="schema_mapping_compatibility",
            source_field="old_count",
            target_field="new_count",
        ),
    )
    assert mapped.validation_passed
    converted = simulate(
        data,
        SimulationRequest(
            operation="type_conversion_validation", field="old_count", target_type="integer"
        ),
    )
    assert converted.simulated.contract_violations == 1
    assert not converted.validation_passed
    filled = simulate(
        data,
        SimulationRequest(
            operation="null_handling", field="nullable", null_strategy="fill", fill_value="unknown"
        ),
    )
    assert filled.validation_passed
    dropped = simulate(
        data, SimulationRequest(operation="null_handling", field="nullable", null_strategy="drop")
    )
    assert dropped.simulated.remaining_missing == 1


def test_incomplete_or_incomparable_snapshot_is_unavailable():
    request = SimulationRequest(operation="missing_record_reconciliation")
    assert simulate(None, request).status == "unavailable"
    assert simulate(snapshot(complete=False), request).status == "unavailable"
    assert simulate(snapshot(source_total=100), request).status == "unavailable"
    data = snapshot()
    data.source_records[0].updated_at = "2026-12-22T10:00:00Z"
    assert simulate(data, request).status == "unavailable"


def test_unknown_operations_and_executable_inputs_are_rejected():
    with pytest.raises(ValidationError):
        SimulationRequest(operation="execute_sql", field="DROP TABLE records")
    with pytest.raises(ValidationError):
        SimulationRequest(operation="missing_record_reconciliation", sql="DELETE FROM records")
    result = simulate(snapshot(), SimulationRequest(operation="transformation_filter_correction"))
    assert result.status == "rejected"
