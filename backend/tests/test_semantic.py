"""Independent contract, isolation, UI and review regressions for NEDQ 2.1."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app import main
from app.approval.models import DecisionInput
from app.approval.service import build_package, source_digest
from app.approval.store import ApprovalConflict, decide, save_new
from app.config import settings
from app.connectors.reference import redact
from app.intelligence.corroborate import corroborate
from app.intelligence.workflow import initial_state
from app.providers.base import encode_context
from app.semantic import DRIFT, REGISTRY, RULES, VERSION, report
from app.simulation import SimulationRequest, Snapshot, simulate
from app.simulation.twin import Operation


def shipments(size=5, affected=1, **differences):
    source = [
        {
            "shipment_id": f"private-test-{i}",
            "region": "north",
            "origin": "Mumbai",
            "destination": "Delhi",
            "status": "delivered",
            "previous_status": "in_transit",
            "weight_kg": 10.0,
            "weight_lb": 22.05,
            "amount_usd": 13.50,
            "amount_inr": 1120.5,
            "unit_price": 4.50,
            "quantity": 3,
            "total_price": 13.50,
            "updated_at": "2026-01-01T11:10:00Z",
            "dispatched_at": "2026-01-01T08:10:00Z",
            "delivered_at": "2026-01-01T11:10:00Z",
        }
        for i in range(size)
    ]
    processed = [
        dict(row, **differences) if i < affected else dict(row) for i, row in enumerate(source)
    ]
    return Snapshot.model_validate({
        "window_start": "2026-01-01T11:00:00Z",
        "window_end": "2026-01-01T11:30:00Z",
        "observed_at": "2026-01-01T11:30:00Z",
        "contract_version": VERSION,
        "eligibility": "all shipments",
        "evidence_ids": ["ev-window"],
        "source_records": source,
        "processed_records": processed[::-1],
        "source_total": size,
        "processed_total": size,
        "complete": True,
    })


def test_ten_thousand_equal_ids_wrong_values():
    data = shipments(10000, 2000, destination="Chennai")
    check = report(data)
    assert check.status == "violations" and check.count_match and check.identity_match
    assert check.affected_records == 2000 and check.affected_percent == 20
    assert check.affected_fields == ["destination"] and check.affected_regions == {"north": 2000}
    assert len(check.findings[0].examples) == 3 and "private-test" not in check.model_dump_json()
    assert check.findings[0].evidence_ids == ["ev-window"]
    assert {d.change_pp for d in check.distribution if d.field == "destination"} == {-20, 20}


@pytest.mark.parametrize(
    ("column", "bad", "operation"),
    [
        ("destination", "Kolkata", Operation.DESTINATION),
        ("region", "east", Operation.DESTINATION),
        ("origin", None, Operation.MAPPING),
        ("weight_kg", -1, Operation.WEIGHT),
        ("weight_lb", 10, Operation.WEIGHT),
        ("amount_inr", 13.50, Operation.CURRENCY),
        ("amount_usd", False, Operation.CURRENCY),
        ("quantity", 4, Operation.AGGREGATE),
        ("unit_price", 0, Operation.AGGREGATE),
        ("total_price", 18, Operation.AGGREGATE),
        ("previous_status", "pending", Operation.BUSINESS),
        ("status", "pending", Operation.BUSINESS),
        ("delivered_at", "2026-01-01T04:00:00Z", Operation.MAPPING),
        ("dispatched_at", "2026-01-01T15:30:00Z", Operation.MAPPING),
    ],
)
def test_registered_correction_before_after_and_isolation(column, bad, operation):
    data = shipments(**{column: bad})
    original = data.model_dump()
    check = report(data)
    assert check.affected_fields == [column] and check.findings[0].rule_id == RULES[column].rule_id
    result = simulate(data, SimulationRequest(operation=operation))
    assert result.validation_passed and result.simulated.recovered_records == 1
    assert result.baseline.error_rate == pytest.approx(0.2)
    assert result.simulated.error_rate == 0 and result.simulated.field_recoveries == 1
    assert result.simulated.introduced_corruption == 0 and result.simulated.corrupted_records == 0
    assert data.model_dump() == original


def test_unknown_rule_or_incomplete_scope_is_never_green():
    data = shipments(origin="untrusted instruction")
    assert "untrusted" not in report(data).model_dump_json()
    for change in [{"complete": False}, {"source_total": 9}, {"contract_version": "future"}]:
        altered = data.model_copy(update=change)
        assert report(altered).status in {"unavailable", "suspicious"}
        assert (
            simulate(altered, SimulationRequest(operation=Operation.BUSINESS)).status
            == "unavailable"
        )
    data.source_records[0].weight_kg = None
    assert report(data).status == "suspicious"
    assert not simulate(data, SimulationRequest(operation=Operation.BUSINESS)).validation_passed


def test_derived_columns_and_equivalent_timezones_are_legitimate():
    data = shipments(delivered_at="2026-01-01T16:40:00+05:30")
    for row in data.source_records:
        for name in ("weight_lb", "total_price", "amount_inr"):
            del row.model_extra[name]
    assert report(data).status == "verified"
    assert len(REGISTRY[VERSION]) == len(RULES) + 1 and DRIFT in REGISTRY[VERSION]
    assert len(Operation) == 14 and len(initial_state("inv-21")["agents"]) == 11


def test_partial_field_fix_and_new_corruption_cannot_pass():
    data = shipments(destination="Mumbai", origin="Delhi", amount_inr=1)
    assert report(data).affected_records == 1
    for operation in [Operation.REPLAY, Operation.MAPPING, Operation.CURRENCY]:
        result = simulate(data, SimulationRequest(operation=operation))
        assert not result.validation_passed and result.simulated.corrupted_records == 1
        assert not result.simulated.recovered_records
    changed = simulate(
        shipments(),
        SimulationRequest(
            operation=Operation.SCHEMA, source_field="origin", target_field="destination"
        ),
    )
    assert changed.simulated.introduced_corruption == 5 and not changed.validation_passed
    with pytest.raises(ValidationError):
        SimulationRequest(operation=Operation.BUSINESS, sql="DELETE FROM shipments")


def test_prompt_and_storage_redaction():
    value = "ghp_" + "t" * 36
    raw = {
        "source_records": [{"shipment_id": "private-101"}],
        "notes": "Test " + value,
        "phone_number": "sample",
    }
    assert value not in str(redact(raw)) and "sample" not in str(redact(raw))
    assert value not in encode_context(raw) and "private-101" not in encode_context(raw)


def test_incomparable_windows_and_missing_telemetry_do_not_establish_loss():
    data = shipments()
    data.processed_records.pop()
    data.processed_total -= 1
    inv = {
        "status": "insufficient_evidence",
        "diagnosis": {},
        "intelligence": {},
        "evidence": [
            {
                "tool": "reconcile_records",
                "id": "r1",
                "raw": {
                    "source_count": 5,
                    "analytics_count": 4,
                    "duplicates": 0,
                    "missing": 1,
                    "eligibility": data.eligibility,
                    "sampling": "complete",
                    "window_start": data.window_start.isoformat(),
                    "window_end": data.window_end.isoformat(),
                },
            }
        ],
    }
    corroborate(inv, data, report(data))
    assert inv["status"] == "insufficient_evidence"
    inv["evidence"][0]["raw"]["missing"] = 4
    corroborate(inv, data, report(data))
    assert inv["intelligence"]["identity_conflicts"] == ["r1", "ev-window"]


def test_stale_advisory_rejected_and_manual_experiment_has_no_authority(tmp_path, monkeypatch):
    from test_approval import investigation

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "test.db"))
    inv = investigation()
    original = source_digest(inv)
    inv["intelligence"]["manual_simulations"] = [{"validation_passed": True}]
    assert source_digest(inv) == original
    package = build_package(inv)
    assert package.status == "pending"
    package.created_at = (datetime.now(UTC) - timedelta(minutes=16)).isoformat()
    save_new(package)
    with pytest.raises(ApprovalConflict, match="stale"):
        decide(package.id, DecisionInput(version=1, action="approve", reviewer="test"), inv)
    inv["intelligence"]["simulation"] = []
    assert build_package(inv).status == "blocked"


@pytest.mark.asyncio
async def test_empty_usage_and_summary_are_honest(monkeypatch):
    monkeypatch.setattr(main, "recent", list)
    usage = await main.usage()
    assert usage["mean_latency_seconds"] is None and usage["fallback_status"] == "inactive"
    summary = main._summary(
        {
            "id": "i",
            "status": "completed",
            "mode": "local_diagnostic",
            "created_at": "now",
            "signal": {"service": "analytics", "summary": "token=private"},
        }
    )
    assert "private" not in summary["signal"]["summary"] and summary["mode"] == "local_diagnostic"
