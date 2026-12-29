from datetime import UTC, datetime

import pytest
from fastapi import HTTPException, Request
from pydantic import SecretStr

from app.config import settings
from app.providers import api as control_api
from app.providers import control
from app.providers.ollama import OllamaProvider


def request(origin="http://127.0.0.1:15174", client=("127.0.0.1", 1234)):
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/admin/session",
            "headers": [(b"origin", origin.encode())],
            "client": client,
            "server": ("127.0.0.1", 8000),
            "scheme": "http",
        }
    )


def test_admin_auth_requires_local_trusted_origin_and_server_secret(monkeypatch):
    monkeypatch.setattr(settings, "admin_password", None)
    with pytest.raises(HTTPException) as disabled:
        control.create_admin_session(request(), "guess")
    assert disabled.value.status_code == 503

    monkeypatch.setattr(settings, "admin_password", SecretStr("correct-horse"))
    with pytest.raises(HTTPException) as wrong_origin:
        control.create_admin_session(request("https://attacker.example"), "correct-horse")
    assert wrong_origin.value.status_code == 403
    with pytest.raises(HTTPException) as remote:
        control.create_admin_session(request(client=("192.0.2.10", 1234)), "correct-horse")
    assert remote.value.status_code == 403
    with pytest.raises(HTTPException) as wrong_password:
        control.create_admin_session(request(), "wrong")
    assert wrong_password.value.status_code == 401

    session = control.create_admin_session(request(), "correct-horse")
    request_with_auth = request()
    request_with_auth.scope["headers"].append(
        (b"authorization", f"Bearer {session['token']}".encode())
    )
    control.require_admin(request_with_auth)
    control.delete_admin_session(request_with_auth)
    with pytest.raises(HTTPException) as logged_out:
        control.require_admin(request_with_auth)
    assert logged_out.value.status_code == 401


def test_provider_verification_is_bound_to_model_and_expires(monkeypatch):
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:1.7b")
    control.record_inference_test_result(provider, True, 18.5)
    current = control.verification_for(provider)
    assert current["verification_status"] == "inference_verified"
    assert current["last_latency_ms"] == 18.5

    changed = OllamaProvider(base_url="http://127.0.0.1:11434", model="different-model")
    assert control.verification_for(changed)["verification_status"] == "configured"

    monkeypatch.setattr(control, "VERIFICATION_SECONDS", 0)
    assert control.verification_for(provider)["verification_status"] == "verification_expired"


@pytest.mark.asyncio
async def test_usage_filters_do_not_mix_provider_models(monkeypatch):
    data = [
        {
            "id": "inv-ollama",
            "created_at": datetime.now(UTC).isoformat(),
            "status": "completed",
            "mode": "live_ai",
            "provider": "ollama",
            "model": "qwen3:1.7b",
            "token_usage": {
                "input": 800,
                "output": 200,
                "requests": 2,
                "failed_requests": 0,
                "latency_ms_total": 120,
                "latency_samples": 2,
            },
            "llm_calls": 3,
            "tool_calls": 2,
            "fallback_status": "inactive",
            "tool_history": [{"tool_name": "reconcile_records"}],
        },
        {
            "id": "inv-gemini",
            "created_at": datetime.now(UTC).isoformat(),
            "status": "completed",
            "mode": "live_ai",
            "provider": "gemini",
            "model": "gemini-test",
            "token_usage": {"input": 9000, "output": 1000, "requests": 1, "failed_requests": 1},
            "llm_calls": 2,
            "tool_calls": 1,
            "fallback_status": "degraded",
            "tool_history": [{"tool_name": "get_service_health"}],
        },
    ]
    monkeypatch.setattr(control_api, "list_investigations", lambda limit: data)
    result = await control_api.usage_analytics(
        time_range="all",
        investigation_id=None,
        provider="ollama",
        model="qwen3:1.7b",
    )

    assert result["totals"]["input_tokens"] == 800
    assert result["totals"]["output_tokens"] == 200
    assert result["totals"]["provider_requests"] == 2
    assert result["totals"]["internal_llm_calls"] == 3
    assert result["totals"]["provider_failure_rate"] == 0
    assert [row["id"] for row in result["investigations"]] == ["inv-ollama"]
    assert result["totals"]["embedding_calls"] is None
    assert result["totals"]["embedding_calls_note"]


@pytest.mark.asyncio
async def test_historical_usage_without_failure_measurement_is_unavailable(monkeypatch):
    data = [
        {
            "id": "inv-old",
            "created_at": datetime.now(UTC).isoformat(),
            "status": "completed",
            "mode": "live_ai",
            "provider": "ollama",
            "model": "qwen3:1.7b",
            "token_usage": {"input": None, "output": None, "requests": 2},
            "llm_calls": 3,
            "tool_calls": 2,
            "tool_history": [],
        }
    ]
    monkeypatch.setattr(control_api, "list_investigations", lambda limit: data)
    result = await control_api.usage_analytics(
        time_range="all",
        investigation_id=None,
        provider="ollama",
        model="qwen3:1.7b",
    )

    assert result["totals"]["input_tokens"] is None
    assert result["totals"]["output_tokens"] is None
    assert result["totals"]["failed_requests"] is None
    assert result["totals"]["provider_failure_rate"] is None
