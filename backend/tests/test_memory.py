"""Exercise real SQLite approval decisions, API search and isolated inference."""

import json
from copy import deepcopy

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.approval.models import DecisionInput, utc_now
from app.approval.service import build_package
from app.approval.store import decide, save_new
from app.config import settings
from app.memory import index_approved, lookup_leads, router
from app.memory.embedding import DEFAULT_PATH, MiniLM
from app.memory.store import rebuild, status
from app.storage import get_investigation, save_investigation, session


def investigation(identifier="inv-1"):
    return {
        "id": identifier,
        "created_at": utc_now(),
        "status": "completed",
        "signal": {
            "id": "shipments",
            "domain": "reconciliation",
            "summary": "Duplicate shipment identifiers in warehouse",
        },
        "diagnosis": {
            "root_cause": "Repeated shipment ingestion",
            "confidence_band": "medium",
            "supporting_evidence_ids": ["count-" + identifier],
            "causal_chain": [
                {
                    "step": "failure_mechanism",
                    "status": "supported",
                    "claim": "Repeated shipment identifiers in analytics",
                    "evidence_ids": ["count-" + identifier],
                }
            ],
        },
        "evidence": [
            {
                "id": "count-" + identifier,
                "tool": "reconcile_records",
                "summary": "Duplicate identifiers counted",
                "raw": {"duplicates": 4},
            }
        ],
        "intelligence": {"critic": {"status": "accepted", "evidence_ids": ["count-" + identifier]}},
    }


def approved(inv):
    save_investigation(inv)
    package = save_new(build_package(inv))
    return decide(
        package.id, DecisionInput(version=1, action="approve", reviewer="Test reviewer"), inv
    )


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "memory.sqlite3"))
    monkeypatch.setenv("NEDQ_MEMORY_MODEL_PATH", str(tmp_path / "no-model"))
    monkeypatch.setenv("NEDQ_MEMORY_ENABLED", "1")
    app = FastAPI()
    app.include_router(router)
    return TestClient(app, base_url="http://testserver/api/v1/memory/")


def test_only_approved_latest_reviews_can_enter_memory(api):
    inv = investigation()
    save_investigation(inv)
    pending = save_new(build_package(inv))
    assert not index_approved(pending)
    rejected = decide(
        pending.id, DecisionInput(version=1, action="reject", reviewer="reviewer"), inv
    )
    assert not index_approved(rejected)
    assert not index_approved(rejected.model_copy(update={"status": "approved"}))
    assert rebuild().indexed_count == 0


def test_query_filter_threshold_rebuild_duplicate_deletion(api):
    first = approved(investigation())
    second_inv = investigation("inv-2")
    second_inv["signal"]["domain"] = "transformation"
    second = approved(second_inv)
    for item in [first, first, second]:
        assert index_approved(item)
    assert api.get("").json()["indexed_count"] == 2
    body = {"query": "duplicate shipment", "top_k": 1, "failure_domain": "transformation"}
    result = api.post("search", json=body).json()
    assert result["mode"] == "keyword"
    assert [item["investigation_id"] for item in result["results"]] == ["inv-2"]
    assert api.post("search", json={**body, "threshold": 1}).json()["results"] == []
    assert api.post("search", json={**body, "top_k": 21}).status_code == 422
    assert api.post("search", json={"query": " "}).status_code == 422
    assert api.delete("inv-2").json()["deleted"]
    assert not index_approved(second)
    state = api.post("rebuild").json()
    assert state["indexed_count"] == 1
    assert state["history"][0]["result_count"] == 0


def test_stale_approval_invalidates_persistent_entry(api):
    package = approved(investigation())
    assert index_approved(package)
    inv = get_investigation(package.investigation_id)
    inv["diagnosis"]["root_cause"] = "A revised diagnosis"
    save_investigation(inv)
    assert status().indexed_count == 0
    assert not index_approved(package)


def test_redaction_and_no_raw_query_history(api):
    inv = investigation()
    marker = "do-not-retain"
    inv["signal"]["summary"] += " token=" + marker
    inv["evidence"][0]["raw"]["example"] = marker
    inv["evidence"][0]["summary"] += " " + marker + "@example.invalid"
    assert index_approved(approved(inv))
    result = api.post("search", json={"query": "duplicate shipment " + marker}).json()
    assert result["results"]
    assert marker not in json.dumps(result)
    with session() as db:
        rows = list(db.execute("SELECT entry, vector FROM memory_incidents"))
        assert marker not in str([tuple(r) for r in rows])
    assert marker not in api.get("").text
    assert "Test reviewer" not in json.dumps(result)


def test_leads_never_become_current_evidence(api):
    assert index_approved(approved(investigation()))
    current = investigation("inv-2")
    initial = deepcopy(current)
    match = lookup_leads(current)["results"][0]
    assert match["current_evidence_ids"] == ["count-inv-2"]
    assert current == initial
    current["evidence"][0]["raw"] = {"missing": 4}
    match = lookup_leads(current)["results"][0]
    assert match["current_evidence_ids"] == []
    assert "does not independently support" in match["comparison"]
    assert not lookup_leads(investigation())["results"]


def test_evaluation_isolation(api, monkeypatch):
    inv = investigation()
    inv["evidence"][0]["source"] = "synthetic://reference"
    assert not index_approved(approved(inv))
    assert rebuild().indexed_count == 0
    monkeypatch.setenv("NEDQ_MEMORY_ENABLED", "0")
    assert not index_approved(approved(investigation("inv-2")))
    assert lookup_leads(inv)["mode"] == "disabled"
    assert api.post("search", json={"query": "shipment"}).json()["mode"] == "disabled"


@pytest.mark.skipif(
    not (DEFAULT_PATH / "model.onnx").exists(), reason="Optional MiniLM files absent"
)
def test_real_minilm_index_reopens_and_rebuilds_after_version_change(api, monkeypatch):
    pytest.importorskip("onnxruntime")
    pytest.importorskip("tokenizers")
    assert index_approved(approved(investigation()))
    monkeypatch.setenv("NEDQ_MEMORY_MODEL_PATH", str(DEFAULT_PATH))
    assert status().index_health == "Rebuild required"
    rebuilt = rebuild()
    assert rebuilt.mode == "huggingface"
    with session() as db:
        vector = db.execute("SELECT vector FROM memory_incidents").fetchone()[0]
    assert len(vector) == 384 * 4
    # A fresh model instance can consume the vector persisted in a previous DB connection.
    model = MiniLM(DEFAULT_PATH)
    assert model.similarity(model.encode("Repeated parcel ingestion"), vector) > 0.2
    response = api.post("search", json={"query": "Multiple copies of the same shipment"})
    assert response.json()["results"][0]["investigation_id"] == "inv-1"
