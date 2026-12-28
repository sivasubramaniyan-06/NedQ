from datetime import datetime

from fastapi.testclient import TestClient
from reference_platform.main import CONTROLLER_FAULTS, controller_app, telemetry_app
from reference_platform.state import ReferenceState, now_utc


def test_snapshot_is_bounded_and_uses_the_same_window():
    with TestClient(telemetry_app) as client:
        response = client.get("/api/v1/shipments/snapshot", params={"limit": 5})
        response.raise_for_status()
        snapshot = response.json()
        assert snapshot["provenance"] == "synthetic_reference_platform"
        assert len(snapshot["source_records"]) <= 5
        assert len(snapshot["processed_records"]) <= 5
        for row in snapshot["source_records"] + snapshot["processed_records"]:
            assert snapshot["window_start"] <= row["updated_at"] < snapshot["window_end"]
        assert client.get("/api/v1/shipments/snapshot", params={"limit": 1001}).status_code == 422


def test_synthetic_records_do_not_have_future_update_timestamps(monkeypatch, tmp_path):
    monkeypatch.setenv("REFERENCE_DATABASE_PATH", str(tmp_path / "timestamps.sqlite3"))
    fixture = ReferenceState()
    try:
        observed = now_utc()
        assert all(datetime.fromisoformat(str(r["updated_at"])) <= observed for r in fixture.source_records)
    finally:
        fixture.db.close()


def test_incomplete_evidence_has_loss_but_no_log_access(monkeypatch, tmp_path):
    monkeypatch.setenv("REFERENCE_DATABASE_PATH", str(tmp_path / "incomplete.sqlite3"))
    fixture = ReferenceState()
    try:
        fixture.apply_fault("incomplete_evidence")
        assert not fixture.reconciliation()["match"]
        assert fixture.pipeline_status == "healthy"
    finally:
        fixture.db.close()


def test_live_telemetry_and_read_only_route_surface():
    with TestClient(telemetry_app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert len(client.get("/api/v1/services").json()["items"]) >= 3
        assert client.get("/api/v1/shipments/stats").json()["total_shipments"] > 0
        assert client.get("/api/v1/database/health").json()["engine"] == "sqlite"
        assert client.get("/api/v1/database/health").json()["record_count"] > 0
        assert (
            client.get("/api/v1/pipelines").json()["items"][0]["id"]
            == "shipment-analytics"
        )
        assert client.get("/control/status").status_code == 404
        assert client.get("/control/random").status_code == 404
        assert client.post("/control/reveal", json={"confirm_after_investigation": True}).status_code == 404


def test_fault_control_is_separate_and_requires_token(monkeypatch, tmp_path):
    monkeypatch.setenv("REFERENCE_CONTROL_TOKEN", "test-controller-token")
    monkeypatch.setenv("REFERENCE_CONTROL_FILE", str(tmp_path / "control.json"))
    telemetry = TestClient(telemetry_app)
    controller = TestClient(controller_app)
    assert (
        controller.post("/control/fault", json={"name": "failed_pipeline"}).status_code
        == 401
    )
    response = controller.post(
        "/control/fault",
        headers={"X-Control-Token": "test-controller-token"},
        json={"name": "failed_pipeline"},
    )
    assert response.status_code == 200
    assert telemetry.get("/api/v1/pipelines").json()["items"][0]["status"] == "failed"
    assert telemetry.get("/api/v1/pipelines/shipment-analytics/errors").json()["items"]
    controller.post(
        "/control/fault",
        headers={"X-Control-Token": "test-controller-token"},
        json={"name": None},
    )
    assert telemetry.get("/api/v1/pipelines").json()["items"][0]["status"] == "healthy"
    telemetry.close()
    controller.close()


def test_successful_pipeline_can_publish_incorrect_analytics(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "REFERENCE_DATABASE_PATH", str(tmp_path / "incorrect-filter.sqlite3")
    )
    fixture = ReferenceState()
    try:
        fixture.apply_fault("incorrect_filter", {"excluded_region": "west"})
        reconciliation = fixture.reconciliation()
        assert fixture.pipeline_status == "healthy"
        assert fixture.service_items()[2]["status"] == "healthy"
        assert reconciliation["match"] is False
        assert reconciliation["missing"] > 0
        assert any(
            "excluded eligible shipment records" in str(row["message"])
            for row in fixture.logs
        )
    finally:
        fixture.db.close()


def test_stale_analytics_keeps_pipeline_green_but_sets_stale_freshness(
    monkeypatch, tmp_path
):
    monkeypatch.setenv(
        "REFERENCE_DATABASE_PATH", str(tmp_path / "stale-analytics.sqlite3")
    )
    fixture = ReferenceState()
    try:
        fixture.apply_fault("stale_analytics")
        fixture.tick()
        assert fixture.pipeline_status == "healthy"
        assert fixture.freshness_seconds() == 1800
    finally:
        fixture.db.close()


def test_controller_console_is_separate_and_random_ground_truth_is_explicit(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("REFERENCE_CONTROL_TOKEN", "blind-console-test-token")
    monkeypatch.setenv("REFERENCE_CONTROL_FILE", str(tmp_path / "control.json"))
    telemetry = TestClient(telemetry_app)
    controller = TestClient(controller_app)

    console = controller.get("/")
    assert console.status_code == 200
    assert "Blind incident evaluation" in console.text
    assert telemetry.get("/").status_code == 404
    assert telemetry.post("/control/random").status_code == 404

    assert controller.post("/control/random").status_code == 401
    headers = {"X-Control-Token": "blind-console-test-token"}
    action = controller.post("/control/random", headers=headers)
    assert action.status_code == 200
    action_text = action.text
    assert action.json()["mode"] == "random"

    status = controller.get("/control/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["platform_state"] == "fault_active"
    assert status.json()["mode"] == "random"
    assert status.json()["ground_truth_available"] is True
    status_text = status.text
    assert all(fault not in action_text for fault in CONTROLLER_FAULTS)
    assert all(fault not in status_text for fault in CONTROLLER_FAULTS)

    assert controller.post("/control/reveal", headers=headers, json={}).status_code == 400
    assert controller.post(
        "/control/reveal",
        headers=headers,
        json={"confirm_after_investigation": True},
    ).status_code == 200
    revealed = controller.post(
        "/control/reveal",
        headers=headers,
        json={"confirm_after_investigation": True},
    ).json()
    assert revealed["ground_truth"] in CONTROLLER_FAULTS
    assert revealed["selection_mode"] == "random"
    assert revealed["ground_truth"] not in action_text
    assert revealed["ground_truth"] not in status_text

    telemetry.close()
    controller.close()
