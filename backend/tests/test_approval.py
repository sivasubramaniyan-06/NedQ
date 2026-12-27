"""Approval policy, version history and export tests."""

from __future__ import annotations

from copy import deepcopy

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.approval.api import router
from app.approval.models import DecisionInput
from app.approval.service import build_package
from app.approval.store import (
    ApprovalConflict,
    decide,
    get_package,
    save_new,
    save_revision,
    versions,
)
from app.config import settings
from app.storage import save_investigation


def investigation():
    return {
        "id": "inv-123",
        "created_at": "2026-01-01T00:00:00Z",
        "status": "completed",
        "mode": "local_diagnostic",
        "signal": {
            "id": "sig-1",
            "summary": "Shipment count mismatch",
            "severity": "high",
            "domain": "reconciliation",
        },
        "diagnosis": {
            "root_cause": "A transformation filter excludes eligible records.",
            "confidence_band": "medium",
            "affected_services": ["analytics"],
            "supporting_evidence_ids": ["ev-log", "ev-count"],
            "contradicting_evidence_ids": [],
            "causal_chain": [
                {
                    "step": "failure_mechanism",
                    "claim": "Filter excluded records",
                    "status": "supported",
                    "evidence_ids": ["ev-log"],
                }
            ],
            "missing_information": [],
        },
        "evidence": [
            {
                "id": "ev-log",
                "tool": "read_application_logs",
                "source": "reference/logs",
                "raw": {
                    "items": [
                        {
                            "message": "Transformation filter excluded eligible records",
                            "attributes": {"excluded_records": 3},
                        }
                    ]
                },
            },
            {
                "id": "ev-count",
                "tool": "reconcile_records",
                "source": "reference/reconciliation",
                "raw": {"match": False, "missing": 3, "duplicates": 0},
            },
        ],
        "hypotheses": [],
        "timeline": [],
        "events": [],
        "intelligence": {
            "critic": {
                "status": "accepted",
                "mode": "deterministic",
                "evidence_ids": ["ev-log", "ev-count"],
                "findings": [],
            }
        },
    }


@pytest.fixture
def database(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "approvals.sqlite3"))


def test_plans_distinct_options_only_with_retrieved_support():
    inv = investigation()
    package = build_package(inv)
    assert package.status == "pending"
    assert [o.id for o in package.options] == ["correct-filter", "bounded-replay"]
    assert package.recommended_option_id == "correct-filter"
    assert all(o.evidence_ids and o.validation and o.rollback_triggers for o in package.options)
    inv["diagnosis"]["supporting_evidence_ids"] = ["ev-made-up"]
    blocked = build_package(inv)
    assert blocked.status == "blocked"
    assert not blocked.options


def test_rejects_insufficient_invalid_and_critical_review():
    inv = investigation()
    inv["diagnosis"]["confidence_band"] = "insufficient_evidence"
    assert build_package(inv).status == "blocked"
    inv = investigation()
    inv["intelligence"]["critic"]["findings"] = [
        {"severity": "critical", "description": "Scope unknown", "evidence_ids": ["ev-count"]}
    ]
    assert build_package(inv).status == "blocked"
    inv = investigation()
    inv["intelligence"]["critic"]["evidence_ids"] = ["ev-other-run"]
    assert build_package(inv).status == "blocked"
    inv = investigation()
    inv["diagnosis"]["causal_chain"][0]["evidence_ids"] = ["ev-unknown"]
    assert build_package(inv).status == "blocked"


def test_approval_is_single_use_and_checks_snapshot_freshness(database):
    inv = investigation()
    package = save_new(build_package(inv))
    changed = deepcopy(inv)
    changed["diagnosis"]["root_cause"] = "New diagnosis"
    approval = DecisionInput(version=1, action="approve", reviewer="Operator", comment="Reviewed")
    with pytest.raises(ApprovalConflict, match="changed"):
        decide(package.id, approval, changed)
    approved = decide(package.id, approval, inv)
    assert approved.status == "approved"
    assert len(approved.decisions) == 1
    with pytest.raises(ApprovalConflict, match="final decision"):
        decide(package.id, approval, inv)


def test_blocked_package_can_request_revision_and_preserve_history(database):
    inv = investigation()
    inv["intelligence"]["critic"]["status"] = "needs_evidence"
    package = save_new(build_package(inv))
    with pytest.raises(ApprovalConflict, match="blocked"):
        decide(package.id, DecisionInput(version=1, action="approve", reviewer="Operator"), inv)
    decide(
        package.id,
        DecisionInput(
            version=1, action="request_revision", reviewer="Operator", comment="Verify logs"
        ),
        inv,
    )
    inv["intelligence"]["critic"]["status"] = "accepted"
    new = build_package(inv, package_id=package.id, version=2, revision_feedback="Verify logs")
    save_revision(new, 1)
    assert [p.version for p in versions(package.id)] == [2, 1]
    assert get_package(package.id).status == "pending"
    with pytest.raises(ApprovalConflict, match="stale"):
        decide(package.id, DecisionInput(version=1, action="approve", reviewer="Operator"), inv)
    assert versions(package.id)[1].decisions[0].comment == "Verify logs"
    with pytest.raises(ApprovalConflict):
        save_revision(new, 1)


def test_api_creates_decides_and_exports_escaped_html(database, monkeypatch):
    inv = investigation()
    inv["signal"]["summary"] = "<script>alert(1)</script>"
    save_investigation(inv)

    async def prepared(record):
        return record["intelligence"]

    monkeypatch.setattr("app.approval.api._prepare", prepared)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        result = client.post("/api/v1/approval-packages", json={"investigation_id": inv["id"]})
        assert result.status_code == 200
        package_id = result.json()["id"]
        assert client.get("/api/v1/approval-packages").json()[0]["id"] == package_id
        response = client.get(f"/api/v1/approval-packages/{package_id}/export?format=html")
        assert response.status_code == 200
        assert "attachment" in response.headers["content-disposition"]
        assert "&lt;script&gt;" in response.text and "<script>" not in response.text
        response = client.post(
            f"/api/v1/approval-packages/{package_id}/decisions",
            json={
                "version": 1,
                "action": "reject",
                "reviewer": "Operator",
                "comment": "Needs review",
            },
        )
        assert response.json()["status"] == "rejected"
        assert (
            client.get(f"/api/v1/approval-packages/{package_id}/export?format=json").json()[
                "status"
            ]
            == "rejected"
        )
