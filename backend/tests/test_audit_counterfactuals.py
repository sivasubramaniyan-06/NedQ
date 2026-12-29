from app.agent.engine import InvestigationEngine
from app.agent.state import EvidenceRecord, InvestigationState
from app.providers.local import LocalDiagnosticProvider


def assessed(summary: str, domain: str, observations: list[tuple[str, dict]]) -> dict:
    state = InvestigationState(
        signal={"service": "analytics", "summary": summary, "domain": domain}
    )
    state.evidence = [
        EvidenceRecord(
            id=f"ev-{index}",
            source="test://telemetry",
            tool=tool,
            kind="test_observation",
            retrieved_at="2026-01-01T00:00:00Z",
            summary="Synthetic, non-ground-truth telemetry fixture.",
            raw=row,
        )
        for index, (tool, row) in enumerate(observations)
    ]
    return InvestigationEngine(None, LocalDiagnosticProvider())._assess_local_evidence(state)


def test_same_incident_label_with_different_counts_changes_the_evidence_conclusion():
    missing = assessed(
        "An unexpected data result was observed.",
        "same-incident-label",
        [("reconcile_records", {"missing": 7, "duplicates": 0, "match": False})],
    )
    duplicates = assessed(
        "An unexpected data result was observed.",
        "same-incident-label",
        [("reconcile_records", {"missing": 0, "duplicates": 4, "match": False})],
    )

    assert "Missing shipment records" in missing["root_cause"]
    assert "Duplicate shipment records" in duplicates["root_cause"]
    assert missing["root_cause"] != duplicates["root_cause"]


def test_same_evidence_with_different_unrelated_labels_preserves_the_conclusion():
    evidence = [("reconcile_records", {"missing": 13, "duplicates": 0, "match": False})]
    first = assessed("An unexpected result was observed.", "shipment_volume", evidence)
    second = assessed("An unexpected result was observed.", "arbitrary_fixture_name", evidence)

    assert first["root_cause"] == second["root_cause"]
    assert first["supporting_evidence_ids"] == second["supporting_evidence_ids"]


def test_record_count_changes_do_not_change_failure_type_or_invent_an_affected_count():
    seven = assessed(
        "A record discrepancy was observed.",
        "reconciliation",
        [("reconcile_records", {"missing": 7, "duplicates": 0, "match": False})],
    )
    nineteen = assessed(
        "A record discrepancy was observed.",
        "reconciliation",
        [("reconcile_records", {"missing": 19, "duplicates": 0, "match": False})],
    )

    assert seven["root_cause"] == nineteen["root_cause"]
    assert "7" not in seven["root_cause"] and "19" not in nineteen["root_cause"]


def test_missing_evidence_abstains_even_when_the_signal_name_suggests_a_failure():
    result = assessed(
        "The shipment pipeline failed because of a known cause.",
        "known-scenario-name",
        [],
    )

    assert result["confidence_band"] == "insufficient_evidence"
    assert result["supporting_evidence_ids"] == []
    assert result["root_cause"] == "Insufficient evidence to establish a root cause."
