from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.evidence_review import Observation, verify_evidence

NOW = datetime(2026, 12, 23, 10, 10, tzinfo=UTC)


def observation(identifier="ev-a", **changes):
    return Observation.model_validate(
        {
            "id": identifier,
            "metric": "missing_records",
            "value": 31,
            "source": "shipment-reconciliation",
            "stage": "analytics",
            "unit": "records",
            "aggregation": "distinct_id_count",
            "sampling": "complete",
            "eligibility": "all shipments",
            "window_start": "2026-12-23T10:00:00Z",
            "window_end": "2026-12-23T10:05:00Z",
            "observed_at": "2026-12-23T10:09:00Z",
            **changes,
        }
    )


def test_equal_scope_disagreement_blocks_and_agreement_verifies():
    conflict = verify_evidence([observation(), observation("ev-b", value=2)], now=NOW)
    assert conflict.blocks_approval
    assert conflict.evidence_states["ev-a"] == "contradicted"
    agree = verify_evidence([observation(), observation("ev-b")], now=NOW)
    assert not agree.blocks_approval
    assert agree.evidence_states["ev-b"] == "verified"


@pytest.mark.parametrize(
    "changes",
    [
        {"window_start": "2026-12-23T09:00:00Z"},
        {"source": "different-source"},
        {"stage": "ingestion"},
        {"sampling": "sampled"},
        {"aggregation": "row_count"},
        {"eligibility": "north only"},
    ],
)
def test_different_scopes_are_incomparable_without_false_contradictions(changes):
    result = verify_evidence([observation(), observation("ev-b", value=2, **changes)], now=NOW)
    assert result.evidence_states["ev-a"] == "incomparable"
    assert result.blocks_approval
    assert result.requested_evidence
    assert all(finding.state != "contradicted" for finding in result.findings)


def test_record_identity_disagreement_is_detected_even_when_counts_match():
    result = verify_evidence(
        [
            observation(record_ids=["s1", "s2"], identities_complete=True),
            observation("ev-b", record_ids=["s1", "s3"], identities_complete=True),
        ],
        now=NOW,
    )
    assert result.blocks_approval
    assert result.evidence_states["ev-b"] == "contradicted"


def test_stale_unavailable_incomplete_and_empty_block_approval():
    result = verify_evidence(
        [
            observation("stale", observed_at="2026-12-23T09:00:00Z"),
            observation("unavailable", status="unavailable", value=None),
            observation("incomplete", aggregation=None),
        ],
        now=NOW,
    )
    assert result.blocks_approval
    assert result.evidence_states == {
        "stale": "stale",
        "unavailable": "unavailable",
        "incomplete": "incomplete",
    }
    assert verify_evidence([], now=NOW).blocks_approval


def test_invalid_timestamps_and_duplicate_ids_are_rejected():
    with pytest.raises(ValidationError):
        observation(observed_at="2026-12-23T10:00:00")
    with pytest.raises(ValueError):
        verify_evidence([observation(), observation()], now=NOW)
