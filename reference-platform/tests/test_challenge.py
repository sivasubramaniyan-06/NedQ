import json
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from reference_platform import main
from reference_platform.challenges import (
    BASELINES,
    FIELDS,
    LOSS,
    RANDOM_POOL,
    ChallengeInput,
    generate,
)
from reference_platform.judge import judge
from reference_platform.state import ReferenceState

BASE = {"records": 100, "affected_percent": 20, "region": "west", "seed": 999111444}
HEADERS = {"X-Control-Token": "test-operator-only"}


@pytest.fixture
def clients(tmp_path, monkeypatch):
    monkeypatch.setenv("REFERENCE_CONTROL_TOKEN", HEADERS["X-Control-Token"])
    monkeypatch.setenv("REFERENCE_CONTROL_FILE", str(tmp_path / "control.json"))
    monkeypatch.setenv("REFERENCE_DATABASE_PATH", str(tmp_path / "platform.db"))
    monkeypatch.setenv("NEDQ_JUDGE_BACKEND_URL", "http://investigation.test")
    monkeypatch.setenv("REFERENCE_API_PORT", "8100")
    state = ReferenceState()
    monkeypatch.setattr(main, "state", state)
    monkeypatch.setattr(judge, "session", None)
    telemetry = TestClient(main.telemetry_app)
    controller = TestClient(main.controller_app)
    result = {
        "id": "inv-12345678",
        "mode": "local_diagnostic",
        "status": "investigating",
        "intelligence": {"status": "running"},
    }
    sent = []

    def mock(method, url, **kwargs):
        request = httpx.Request(method, url)
        assert kwargs["follow_redirects"] is False and kwargs["trust_env"] is False
        if request.url.host == "127.0.0.1":
            assert method == "GET"
            return telemetry.get(request.url.path)
        assert request.url.host == "investigation.test"
        sent.append((method, url, kwargs))
        if method == "POST":
            assert request.url.path == "/api/v1/investigations"
            data = {"id": result["id"]}
        elif request.url.path == "/api/v1/signals":
            data = result.get("signals", [])
        elif request.url.path == "/api/v1/approval-packages":
            assert request.url.params["investigation_id"] == result["id"]
            data = [{"investigation_id": result["id"], "status": "blocked", "options": []}]
        else:
            assert request.url.path == "/api/v1/investigations/" + result["id"]
            data = result
        return httpx.Response(200, request=request, json=data)

    monkeypatch.setattr(httpx, "request", mock)
    try:
        yield controller, telemetry, result, sent
    finally:
        controller.close()
        telemetry.close()
        state.db.close()


def completed(result):
    result.update(
        status="completed", completed_at="2026-01-01T00:00:00Z", duration_seconds=2.5,
        diagnosis={
            "root_cause": "Destination mapping differs from source.",
            "supporting_evidence_ids": ["e-1"], "confidence_band": "high",
        },
        evidence=[{"id": "e-1", "tool": "get_record_snapshot"}],
        tool_history=[{"tool_name": "get_record_snapshot", "evidence_ids": ["e-1"], "status": "ok"}],
        intelligence={
            "status": "blocked",
            "semantic_integrity": {
                "status": "violations", "affected_records": 20, "affected_fields": ["destination"],
                "evidence_ids": ["e-1"], "findings": [{"rule_id": "R02", "field": "destination"}],
            },
        },
        token_usage={"input": 31, "output": 12, "requests": 1},
    )


@pytest.mark.parametrize("fault", [*RANDOM_POOL, "incomplete_evidence", *sorted(BASELINES)])
def test_each_observation_fixture_is_live_and_private(clients, fault):
    controller, telemetry, _, sent = clients
    payload = BASE | {"faults": [fault]}
    response = controller.post("/challenge/start", json=payload, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["state"] == "running"
    assert controller.get("/challenge/health", headers=HEADERS).status_code == 200
    assert controller.get("/challenge/status", headers=HEADERS).json() == response.json()
    command = main.read_controller_command()
    assert set(command) == {"command_id", "observations"}
    snapshot = telemetry.get("/api/v1/shipments/snapshot", params={"limit": 1000}).json()
    assert snapshot["contract_version"] == "logistics-v1" and snapshot["complete"]
    source, processed = snapshot["source_records"], snapshot["processed_records"]
    assert len(source) == (20 if fault == "low_demand" else 100)
    assert len(processed) == len(source) + (20 if fault == "duplicate_records" else -20 if fault in LOSS else 0)
    assert telemetry.get("/api/v1/database/health").json()["record_count"] == len(source)
    quality = telemetry.get("/api/v1/data-quality").json()
    if fault in FIELDS:
        assert quality["reconciliation_match"] and quality["pipeline_status"] == "healthy"
        assert quality["freshness_status"] == "current"
        changed = [(a, b) for a, b in zip(source, processed, strict=True) if a != b]
        assert len(changed) == 20
        for a, b in changed:
            assert a["region"] == "west"
            assert {key for key in a if a[key] != b[key]} == {FIELDS[fault]}
    if fault == "schema_mismatch":
        assert quality["pipeline_status"] == "failed"
    if fault in {"stale_analytics", "delayed_ingestion"}:
        assert quality["freshness_status"] == "delayed"
    if fault in {"api_degradation", "delayed_ingestion"}:
        assert any(s["status"] == "degraded" for s in telemetry.get("/api/v1/services").json()["items"])
    if fault == "incomplete_evidence":
        assert telemetry.get("/api/v1/logs").status_code == 503
    main.state.tick()
    assert main.state.source_records == command["observations"]["source"]
    assert sent[1][2]["json"] == {"signal": {"service": "analytics-pipeline", "summary": "Review shipment correctness and platform health."}}
    text = json.dumps([snapshot, response.json(), command, sent])
    for secret in (str(BASE["seed"]), HEADERS["X-Control-Token"], "ground_truth", "affected_percent", "faults", "randomize"):
        assert secret not in text
    if fault not in BASELINES:
        assert fault not in text


def test_hidden_random_is_reproducible_and_supports_simultaneous_failures():
    request = ChallengeInput(**BASE, randomize=True)
    first, truth = generate(request)
    second, replay = generate(request)
    assert truth == replay
    assert [r["shipment_id"] for r in first["source"]] == [r["shipment_id"] for r in second["source"]]
    multi, truth = generate(ChallengeInput(**BASE, faults=["missing_records", "duplicate_records", "currency_conversion", "api_degradation"]))
    assert truth["affected_records"] == 20
    assert sum(truth["counts_by_failure"].values()) == 20
    assert truth["affected_by_region"] == {"west": 20}
    assert multi["metrics"]["shipment-api"]["status"] == "degraded"
    assert truth["affected_fields"] == ["amount_inr"]


@pytest.mark.parametrize("bad", [
    {"records": 1000, "faults": ["duplicate_records"]}, {"randomize": True, "faults": ["healthy"]},
    {"faults": ["healthy", "missing_records"]}, {"faults": ["bad"]}, {"faults": ["healthy"], "url": "http://example.invalid"},
    {"records": 10,"affected_percent": 1,"faults": ["missing_records", "null_corruption"]},
])
def test_invalid_challenge_configuration_rejected(bad):
    with pytest.raises(ValidationError):
        ChallengeInput.model_validate(BASE | bad)


def test_freeze_is_immutable_and_legacy_cannot_bypass(clients):
    control, telemetry, result, sent = clients
    for method, path in [("GET", "status"), ("GET", "health"), ("GET", "report"),
                         ("POST", "start"), ("POST", "freeze"), ("POST", "reveal"), ("POST", "reset")]:
        assert control.request(method, "/challenge/" + path, json={}).status_code == 401
        assert telemetry.request(method, "/challenge/" + path, json={}).status_code == 404
    payload = BASE | {"faults": ["destination_mapping"]}
    assert control.post("/challenge/start", headers=HEADERS, json=payload).status_code == 200
    assert control.post("/challenge/start", headers=HEADERS, json=payload).status_code == 409
    for legacy in ["random","reset","fault","reveal"]:
        assert control.post("/control/"+legacy,headers=HEADERS,json={"confirm": True,"confirm_after_investigation": True}).status_code == 409
    assert control.get("/control/status",headers=HEADERS).status_code == 409
    assert control.post("/challenge/freeze",headers=HEADERS).json()["state"] == "running"
    assert control.post("/challenge/reveal",headers=HEADERS).status_code == 409
    completed(result)
    result["intelligence"]["status"] = "reviewing"
    assert control.post("/challenge/freeze",headers=HEADERS).json()["state"] == "running"
    result["intelligence"]["status"] = "blocked"
    frozen = control.post("/challenge/freeze",headers=HEADERS).json()
    assert frozen["version"] == 1 and frozen["state"] == "frozen"
    assert "ground_truth" not in frozen and "seed" not in frozen
    assert control.get("/challenge/report",headers=HEADERS).status_code == 409
    requests = len(sent)
    result["diagnosis"]["root_cause"] = "Post-freeze change"
    assert control.post("/challenge/freeze",headers=HEADERS).json() == frozen
    report = control.post("/challenge/reveal",headers=HEADERS).json()
    assert report["frozen"]["digest"] == frozen["digest"]
    assert report["ground_truth"]["faults"] == ["destination_mapping"]
    assert datetime.fromisoformat(report["revealed_at"]) >= datetime.fromisoformat(frozen["frozen_at"])
    assert report["scorecard"]["mechanism_correct"]
    assert report["scorecard"]["record_count_error"] == 0
    assert report["scorecard"]["input_tokens"] == 31
    assert not report["scorecard"]["remediation_relevant"]
    assert control.get("/challenge/report",headers=HEADERS).json() == report
    assert "Post-freeze change" not in str(report) and len(sent) == requests
    assert control.post("/challenge/reset",json={"confirm":True},headers=HEADERS).json()["state"] == "idle"
    assert control.get("/challenge/report",headers=HEADERS).status_code == 409
    assert telemetry.get("/api/v1/shipments/snapshot").json()["source_total"] == 80


def test_wrong_answer_and_unverified_citation_do_not_score_as_success(clients):
    control, _, result, _ = clients
    control.post("/challenge/start",headers=HEADERS,json=BASE | {"faults":["weight_conversion"]})
    completed(result)
    result["diagnosis"]["supporting_evidence_ids"] = ["unknown"]
    result["intelligence"]["semantic_integrity"]["affected_records"] = 1
    control.post("/challenge/freeze",headers=HEADERS)
    score = control.post("/challenge/reveal",headers=HEADERS).json()["scorecard"]
    assert not score["mechanism_correct"] and not score["fields_correct"] and not score["evidence_valid"]
    assert score["record_count_error"] == 19


def test_only_existing_signal_identifier_forwarded(clients):
    control, _, result, sent = clients
    result["signals"] = [{"id":"sig-availability-shipment-api", "summary":"Opaque service observation"}, {"id":"sig-another"}]
    control.post("/challenge/start",headers=HEADERS,json=BASE | {"randomize":True}).raise_for_status()
    assert sent[0][0] == "GET" and sent[0][1].endswith("/signals")
    assert sent[1][2]["json"] == {"signal_id": "sig-availability-shipment-api"}
    assert HEADERS["X-Control-Token"] not in str(sent)
