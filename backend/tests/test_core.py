import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.reference import ReferenceConnector, redact
from app.main import app
from app.providers.openai import LiveDiagnosisError, validate_diagnosis
from app.storage import get_investigation, list_investigations, save_investigation


def test_redaction_masks_credentials_and_personal_data():
    cleaned = redact("Authorization: Bearer abc123 token=secret alice@example.com")
    assert "abc123" not in cleaned
    assert "secret" not in cleaned
    assert "alice@example.com" not in cleaned


def test_connector_rejects_non_base_or_non_http_url():
    with pytest.raises(ValueError):
        ReferenceConnector("file:///etc/passwd")
    with pytest.raises(ValueError):
        ReferenceConnector("https://user:pass@example.com/api")


def test_health_endpoint_is_available():
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["mode"] in {
        "local_diagnostic",
        "live_ai",
        "provider_unavailable",
    }


def test_evaluation_reports_are_listed_and_readable():
    with TestClient(app) as client:
        response = client.get("/api/v1/evaluations")
        assert response.status_code == 200
        reports = response.json()
        assert isinstance(reports, list)
        if reports:
            detail = client.get(f"/api/v1/evaluations/{reports[0]['name']}")
            assert detail.status_code == 200


def test_provider_inventory_is_typed():
    with TestClient(app) as client:
        response = client.get("/api/v1/providers")
    assert response.status_code == 200
    providers = response.json()
    assert {item["mode"] for item in providers} >= {
        "local_diagnostic",
        "gemini",
        "hybrid",
        "ollama",
    }


def test_openapi_documents_versioned_api():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/investigations" in response.json()["paths"]


def test_model_diagnosis_must_reference_retrieved_evidence():
    candidate = {
        "root_cause": "A failed pipeline",
        "confidence": 0.8,
        "supporting_evidence_ids": ["fake"],
        "contradicting_evidence_ids": [],
        "hypotheses": [],
        "affected_services": [],
        "missing_information": [],
    }
    with pytest.raises(LiveDiagnosisError):
        validate_diagnosis(candidate, [{"id": "ev-real"}])


def test_model_root_cause_without_citation_is_rejected():
    candidate = {
        "root_cause": "A failed pipeline",
        "confidence": 0.8,
        "supporting_evidence_ids": [],
        "contradicting_evidence_ids": [],
        "hypotheses": [],
        "affected_services": [],
        "missing_information": [],
    }
    with pytest.raises(LiveDiagnosisError):
        validate_diagnosis(candidate, [{"id": "ev-real"}])


def test_investigation_persistence_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "nedq-test.sqlite3"))
    item = {"id": "inv-test", "created_at": "2026-01-01T00:00:00Z", "status": "completed"}
    save_investigation(item)
    assert get_investigation("inv-test") == item
    assert list_investigations()[0] == item
