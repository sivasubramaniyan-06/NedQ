from fastapi.testclient import TestClient

from reference_platform.main import controller_app, state, telemetry_app


def test_live_telemetry_and_read_only_route_surface():
    with TestClient(telemetry_app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert len(client.get("/api/v1/services").json()["items"]) >= 3
        assert client.get("/api/v1/shipments/stats").json()["total_shipments"] > 0
        assert client.get("/api/v1/database/health").json()["engine"] == "sqlite"
        assert client.get("/api/v1/database/health").json()["record_count"] > 0
        assert client.get("/api/v1/pipelines").json()["items"][0]["id"] == "shipment-analytics"
        assert client.get("/control/status").status_code == 404


def test_fault_control_is_separate_and_requires_token(monkeypatch, tmp_path):
    monkeypatch.setenv("REFERENCE_CONTROL_TOKEN", "test-controller-token")
    monkeypatch.setenv("REFERENCE_CONTROL_FILE", str(tmp_path / "control.json"))
    telemetry = TestClient(telemetry_app)
    controller = TestClient(controller_app)
    assert controller.post("/control/fault", json={"name": "failed_pipeline"}).status_code == 401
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
