import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import settings
from app.providers import (
    GeminiProvider,
    HybridProvider,
    OpenAIProvider,
    ProviderResponseError,
    ProviderTimeout,
    ProviderUnavailable,
    get_provider,
    provider_health,
    validate_diagnosis,
)
from app.providers.base import ProviderCircuitBreaker, ProviderRateLimited, translate_provider_error


def _diagnosis(evidence_id="ev-1"):
    return {
        "root_cause": "The transformation omitted eligible records.",
        "confidence_band": "medium",
        "confidence_score": 0.64,
        "affected_services": ["analytics"],
        "supporting_evidence_ids": [evidence_id],
        "contradicting_evidence_ids": [],
        "missing_information": ["Source code diff was unavailable."],
        "causal_chain": [
            {
                "step": "failure_mechanism",
                "claim": "The transformation omitted eligible records.",
                "evidence_ids": [evidence_id],
                "status": "supported",
            }
        ],
    }


def _fake_client(response=None, error=None):
    async def create(**_kwargs):
        if error:
            raise error
        return response

    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
        models=SimpleNamespace(list=AsyncMock(return_value=[])),
    )


def _response(content=None, tool_calls=None):
    usage = SimpleNamespace(prompt_tokens=120, completion_tokens=42)
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def _spec(name="get_service_health"):
    class Spec:
        def provider_schema(self):
            return {
                "type": "function",
                "function": {
                    "name": name,
                    "description": "Read service health.",
                    "parameters": {
                        "type": "object",
                        "properties": {"service": {"type": "string"}},
                        "required": ["service"],
                        "additionalProperties": False,
                    },
                },
            }

    return Spec()


def _fake_gemini_client(response):
    return SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=AsyncMock(return_value=response))
        )
    )


@pytest.mark.asyncio
async def test_live_provider_without_credentials_is_explicitly_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", None)
    monkeypatch.setattr(settings, "openai_model", None)
    monkeypatch.setattr(settings, "llm_provider", "openai")
    provider = get_provider()
    assert provider.mode == "provider_unavailable"
    assert provider.health().state == "provider_unavailable"
    with pytest.raises(ProviderUnavailable):
        await provider.generate_diagnosis({})


@pytest.mark.asyncio
async def test_openai_structured_diagnosis_validates_citations_and_tracks_usage():
    candidate = _diagnosis()
    provider = OpenAIProvider(
        api_key="test-key",
        model="test-model",
        client=_fake_client(_response(json.dumps(candidate))),
    )
    diagnosis = await provider.generate_diagnosis(
        {"signal": {"service": "analytics"}, "evidence": [{"id": "ev-1"}]}
    )
    assert diagnosis["supporting_evidence_ids"] == ["ev-1"]
    assert diagnosis["confidence_band"] == "medium"
    assert provider.usage.input_tokens == 120
    assert provider.usage.output_tokens == 42
    assert provider.usage.requests == 1


@pytest.mark.asyncio
async def test_openai_function_call_is_limited_to_advertised_tool():
    tool_call = SimpleNamespace(
        function=SimpleNamespace(
            name="get_service_health",
            arguments=json.dumps(
                {"arguments": {"service": "analytics"}, "reason": "Check failing service health."}
            ),
        )
    )
    provider = OpenAIProvider(
        api_key="test-key",
        model="test-model",
        client=_fake_client(_response(tool_calls=[tool_call])),
    )
    action = await provider.select_next_action({"signal": {"service": "analytics"}}, [_spec()])
    assert action == {
        "tool_name": "get_service_health",
        "arguments": {"service": "analytics"},
        "reason": "Check failing service health.",
    }


@pytest.mark.asyncio
async def test_openai_rejects_unadvertised_function_name():
    tool_call = SimpleNamespace(
        function=SimpleNamespace(
            name="run_shell_command",
            arguments=json.dumps({"arguments": {}, "reason": "Inspect environment."}),
        )
    )
    provider = OpenAIProvider(
        api_key="test-key",
        model="test-model",
        client=_fake_client(_response(tool_calls=[tool_call])),
    )
    with pytest.raises(ProviderResponseError):
        await provider.select_next_action({}, [_spec()])


@pytest.mark.asyncio
async def test_openai_stop_function_returns_none_and_preserves_reason():
    tool_call = SimpleNamespace(
        function=SimpleNamespace(
            name="finish_investigation",
            arguments=json.dumps({"reason": "The available evidence is insufficient."}),
        )
    )
    provider = OpenAIProvider(
        api_key="test-key",
        model="test-model",
        client=_fake_client(_response(tool_calls=[tool_call])),
    )
    assert await provider.select_next_action({}, [_spec()]) is None
    assert provider.last_stop_reason == "The available evidence is insufficient."


@pytest.mark.asyncio
async def test_provider_timeout_is_classified():
    provider = OpenAIProvider(
        api_key="test-key", model="test-model", client=_fake_client(error=TimeoutError())
    )
    with pytest.raises(ProviderTimeout):
        await provider.generate_diagnosis({"evidence": []})


def test_diagnosis_rejects_unknown_evidence_and_supportless_claim():
    with pytest.raises(ProviderResponseError):
        validate_diagnosis(_diagnosis("ev-not-retrieved"), [{"id": "ev-1"}])
    unsupported = _diagnosis()
    unsupported["supporting_evidence_ids"] = []
    with pytest.raises(ProviderResponseError):
        validate_diagnosis(unsupported, [{"id": "ev-1"}])


def test_gemini_missing_key_reports_unavailable_not_local_fallback(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "gemini_model", None)
    provider = GeminiProvider()
    assert provider.mode == "provider_unavailable"
    assert provider.health().state == "provider_unavailable"


def test_provider_health_is_local_when_selected(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "local_diagnostic")
    health = provider_health()
    assert health.state == "local_diagnostic"
    assert health.provider == "local_diagnostic"


@pytest.mark.asyncio
async def test_gemini_function_call_returns_only_advertised_tool():
    call = SimpleNamespace(
        name="get_service_health",
        args={"arguments": {"service": "analytics"}, "reason": "Check service condition."},
    )
    response = SimpleNamespace(
        function_calls=[call],
        usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=18),
    )
    provider = GeminiProvider(
        api_key="test-key", model="test-model", client=_fake_gemini_client(response)
    )
    action = await provider.select_next_action({"evidence": []}, [_spec()])
    assert action == {
        "tool_name": "get_service_health",
        "arguments": {"service": "analytics"},
        "reason": "Check service condition.",
    }
    assert provider.usage.input_tokens == 90
    assert provider.usage.output_tokens == 18


@pytest.mark.asyncio
async def test_gemini_rejects_unadvertised_function_call():
    response = SimpleNamespace(
        function_calls=[SimpleNamespace(name="read_arbitrary_file", args={})],
        usage_metadata=None,
    )
    provider = GeminiProvider(
        api_key="test-key", model="test-model", client=_fake_gemini_client(response)
    )
    with pytest.raises(ProviderResponseError):
        await provider.select_next_action({}, [_spec()])


@pytest.mark.asyncio
async def test_hybrid_falls_back_to_local_hypotheses(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "gemini_model", "test-model")
    provider = HybridProvider()
    provider.gemini.generate_hypotheses = AsyncMock(
        side_effect=ProviderUnavailable("Gemini unavailable")
    )
    hypotheses = await provider.generate_hypotheses(
        {"signal": {"service": "analytics"}, "evidence": []}
    )
    assert provider.fallback_active is True
    assert provider.health().state == "hybrid"
    assert len(hypotheses) >= 3


@pytest.mark.asyncio
async def test_hybrid_rejects_unknown_ai_diagnosis_citations(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "gemini_model", "test-model")
    provider = HybridProvider()
    provider.gemini.generate_diagnosis = AsyncMock(
        return_value={
            "root_cause": "Fabricated cause",
            "confidence_band": "high",
            "confidence_score": 0.9,
            "supporting_evidence_ids": ["ev-fake"],
            "contradicting_evidence_ids": [],
            "affected_services": ["analytics"],
            "missing_information": [],
            "causal_chain": [],
        }
    )
    diagnosis = await provider.generate_diagnosis(
        {
            "signal": {"service": "analytics"},
            "evidence": [{"id": "ev-real"}],
            "local_assessment": {
                "root_cause": "Insufficient evidence to establish a root cause.",
                "confidence_band": "insufficient_evidence",
                "supporting_evidence_ids": [],
                "contradicting_evidence_ids": [],
                "affected_services": [],
                "missing_information": ["No causal mechanism was retrieved."],
                "causal_chain": [],
            },
        }
    )
    assert provider.fallback_active is True
    assert diagnosis["fallback_status"] == "degraded"
    assert diagnosis["root_cause"] == "Insufficient evidence to establish a root cause."


def test_provider_circuit_breaker_opens_after_failures():
    breaker = ProviderCircuitBreaker(failure_threshold=2, reset_seconds=60)
    assert breaker.is_open is False
    breaker.failure()
    assert breaker.is_open is False
    breaker.failure()
    assert breaker.is_open is True
    breaker.success()
    assert breaker.is_open is False


def test_http_429_is_classified_as_rate_limited():
    error = SimpleNamespace(code=429)
    translated = translate_provider_error(error)
    assert isinstance(translated, ProviderRateLimited)


def test_http_503_is_classified_as_provider_unavailable():
    error = SimpleNamespace(code=503)
    translated = translate_provider_error(error)
    assert isinstance(translated, ProviderUnavailable)
