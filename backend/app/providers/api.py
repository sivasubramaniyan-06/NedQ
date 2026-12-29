from __future__ import annotations

import asyncio
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.config import settings
from app.memory.embedding import encoder
from app.memory.store import status as memory_status
from app.providers.base import ProviderUnavailable, translate_provider_error
from app.providers.control import (
    admin_status,
    create_admin_session,
    delete_admin_session,
    previous_configuration,
    record_connection_result,
    record_inference_test_result,
    remember_configuration,
    require_admin,
    sanitized_error,
    verification_for,
)
from app.providers.factory import get_provider, validate_provider_connection
from app.providers.gemini import GeminiProvider
from app.providers.hybrid import HybridProvider
from app.providers.local import LocalDiagnosticProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai import OpenAIProvider
from app.runtime import ACTIVE
from app.storage import list_investigations

router = APIRouter(prefix="/api/v1", tags=["provider-control"])

ProviderId = Literal[
    "local_diagnostic", "gemini", "openai", "ollama", "hybrid", "huggingface_embeddings"
]
CLOUD_PROVIDERS = {"gemini", "openai", "hybrid"}
GENERATION_PROVIDERS = {"gemini", "openai", "ollama", "hybrid"}
SERVER_STARTED_AT = datetime.now(UTC)


class AdminLogin(BaseModel):
    password: SecretStr


class ProviderActivation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: ProviderId
    model: str | None = Field(default=None, min_length=1, max_length=180)
    confirm_cloud: bool = False


class InferenceTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: bool = False


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_llm_calls: int | None = Field(default=None, ge=1, le=50)
    max_provider_requests: int | None = Field(default=None, ge=1, le=100)
    max_model_tokens: int | None = Field(default=None, ge=1, le=2_000_000)
    max_model_input_tokens: int | None = Field(default=None, ge=1, le=1_000_000)
    max_model_output_tokens: int | None = Field(default=None, ge=1, le=8192)
    max_tool_calls: int | None = Field(default=None, ge=1, le=100)
    max_investigation_seconds: int | None = Field(default=None, ge=1, le=900)
    provider_retry_count: int | None = Field(default=None, ge=0, le=3)
    provider_timeout_seconds: int | None = Field(default=None, ge=1, le=120)
    cloud_inference_enabled: bool | None = None

    @model_validator(mode="after")
    def validate_token_limits(self):
        total = self.max_model_tokens or settings.max_model_tokens
        input_limit = self.max_model_input_tokens or settings.max_model_input_tokens
        output_limit = self.max_model_output_tokens or settings.max_model_output_tokens
        if input_limit > total or output_limit > total:
            raise ValueError("Input and output token limits cannot exceed the total token budget.")
        return self


class SmokeResponse(BaseModel):
    possible_issue: str = Field(min_length=1, max_length=500)
    evidence_considered: list[str] = Field(max_length=8)
    additional_information_required: list[str] = Field(max_length=8)
    confidence_limitations: list[str] = Field(max_length=8)


def _provider_for(provider_id: str):
    if provider_id == "local_diagnostic":
        return LocalDiagnosticProvider()
    if provider_id == "gemini":
        return GeminiProvider()
    if provider_id == "openai":
        return OpenAIProvider()
    if provider_id == "ollama":
        return OllamaProvider()
    if provider_id == "hybrid":
        return HybridProvider()
    raise HTTPException(status_code=400, detail="This provider does not generate language-model responses.")


def _memory_provider() -> Any:
    class MemoryProvider:
        provider_name = "huggingface_embeddings"

        def __init__(self):
            self.status = memory_status()
            self.model = self.status.model
            self.usage = None

        def health(self):
            from app.providers.contracts import ProviderHealth

            ready = self.status.mode == "huggingface"
            return ProviderHealth(
                state="live_ai" if ready else "provider_unavailable",
                provider=self.provider_name,
                model=self.model,
                configured=ready,
                reachable=ready,
                reason=None if ready else "MiniLM is unavailable; keyword retrieval is active.",
            )

    return MemoryProvider()


def _public_provider_card(provider_id: str, label: str, provider: Any) -> dict[str, Any]:
    health = provider.health()
    verification = verification_for(provider)
    recorded = _recorded_provider_totals(provider_id, health.model)
    return {
        "id": provider_id,
        "label": label,
        "type": (
            "local embeddings"
            if provider_id == "huggingface_embeddings"
            else "deterministic diagnostics"
            if provider_id == "local_diagnostic"
            else "hybrid language model"
            if provider_id == "hybrid"
            else "language model"
        ),
        "provider": health.provider,
        "model": health.model,
        "configured": health.configured,
        "reachable": health.reachable,
        "active": (
            settings.llm_provider.strip().lower()
            in {provider_id, "local" if provider_id == "local_diagnostic" else provider_id}
            if provider_id != "huggingface_embeddings"
            else False
        ),
        "configuration_source": (
            "server environment" if provider_id != "local_diagnostic" else "built in"
        ),
        "verification_status": verification["verification_status"],
        "last_verified_at": verification["last_verified_at"],
        "last_inference_at": verification["last_inference_at"],
        "last_latency_ms": verification["last_latency_ms"],
        "last_error": verification["last_error"] or health.reason,
        **recorded,
        "reason": health.reason,
    }


@router.get("/admin/status")
async def get_admin_status() -> dict[str, Any]:
    return admin_status()


@router.post("/admin/session")
async def login(body: AdminLogin, request: Request, response: Response) -> dict[str, Any]:
    session = create_admin_session(request, body.password.get_secret_value())
    response.headers["Cache-Control"] = "no-store"
    return session


@router.delete("/admin/session", dependencies=[Depends(require_admin)])
async def logout(request: Request, response: Response) -> dict[str, str]:
    delete_admin_session(request)
    response.headers["Cache-Control"] = "no-store"
    return {"status": "logged_out"}


@router.get("/provider-control/providers")
async def provider_cards() -> list[dict[str, Any]]:
    definitions = [
        ("gemini", "Google Gemini"),
        ("openai", "OpenAI"),
        ("ollama", "Ollama"),
        ("hybrid", "Hybrid (Gemini + local)"),
        ("local_diagnostic", "Local deterministic engine"),
    ]
    cards = [
        _public_provider_card(provider_id, label, _provider_for(provider_id))
        for provider_id, label in definitions
    ]
    memory = _memory_provider()
    cards.append(_public_provider_card("huggingface_embeddings", "Hugging Face MiniLM", memory))
    return cards


@router.get("/provider-control/providers/{provider_id}/models", dependencies=[Depends(require_admin)])
async def models(provider_id: ProviderId) -> dict[str, Any]:
    if provider_id == "local_diagnostic":
        return {"models": [{"id": "deterministic-evidence-rules", "display_name": "Deterministic evidence rules"}]}
    if provider_id == "huggingface_embeddings":
        status = await asyncio.to_thread(memory_status)
        return {
            "models": [{"id": status.model, "display_name": status.model, "mode": status.mode}],
            "mode": status.mode,
        }
    provider = _provider_for(provider_id)
    if not provider.health().configured:
        raise HTTPException(status_code=409, detail=provider.health().reason or "Provider is not configured.")
    if isinstance(provider, HybridProvider):
        provider = provider.gemini
    try:
        if isinstance(provider, OllamaProvider):
            async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
                response = await client.get(f"{provider.base_url}/api/tags")
                response.raise_for_status()
            available = response.json().get("models", [])
            result = [
                {
                    "id": item.get("name"),
                    "display_name": item.get("name"),
                    "size_bytes": item.get("size"),
                    "modified_at": item.get("modified_at"),
                    "details": item.get("details"),
                }
                for item in available
                if isinstance(item, dict) and isinstance(item.get("name"), str)
            ]
        elif isinstance(provider, (GeminiProvider, OpenAIProvider)):
            result = await provider.list_models()
        else:
            result = []
    except Exception as exc:
        raise HTTPException(status_code=502, detail=sanitized_error(translate_provider_error(exc))) from exc
    return {"models": result}


@router.post(
    "/provider-control/providers/{provider_id}/connection-test",
    dependencies=[Depends(require_admin)],
)
async def connection_test(provider_id: ProviderId) -> dict[str, Any]:
    if provider_id == "local_diagnostic":
        return {
            "status": "connected",
            "provider": provider_id,
            "model": None,
            "message": "Deterministic diagnostics are local and do not make a model request.",
            "latency_ms": None,
            "verified_at": None,
        }
    if provider_id == "huggingface_embeddings":
        target = _memory_provider()
        started = time.perf_counter()
        try:
            result = await asyncio.to_thread(_embedding_probe)
        except Exception as exc:
            error = sanitized_error(type(exc).__name__)
            record_inference_test_result(target, False, (time.perf_counter() - started) * 1000, error)
            raise HTTPException(status_code=503, detail=error) from exc
        latency = (time.perf_counter() - started) * 1000
        record_inference_test_result(target, True, latency)
        return {
            "status": "inference_verified",
            "provider": provider_id,
            "model": target.model,
            "similarity": result,
            "latency_ms": round(latency, 2),
            "verified_at": datetime.now(UTC).isoformat(),
            "note": "This test performs local embedding inference; it is not a language-model request.",
        }
    provider = _provider_for(provider_id)
    if not provider.health().configured:
        raise HTTPException(status_code=409, detail=provider.health().reason or "Provider is not configured.")
    started = time.perf_counter()
    try:
        health = await validate_provider_connection(provider_id)
    except Exception as exc:
        error = sanitized_error(translate_provider_error(exc))
        latency = (time.perf_counter() - started) * 1000
        record_connection_result(provider, False, latency, error)
        raise HTTPException(status_code=502, detail=error) from exc
    latency = (time.perf_counter() - started) * 1000
    success = health.reachable is True and health.state != "provider_unavailable"
    error = None if success else sanitized_error(health.reason or "Connection check failed.")
    record_connection_result(provider, success, latency, error)
    return {
        "status": "connected" if success else "unavailable",
        "provider": health.provider,
        "model": health.model,
        "latency_ms": round(latency, 2),
        "verified_at": datetime.now(UTC).isoformat() if success else None,
        "error": error,
    }


@router.post(
    "/provider-control/providers/{provider_id}/inference-test",
    dependencies=[Depends(require_admin)],
)
async def inference_test(provider_id: ProviderId, body: InferenceTestRequest) -> dict[str, Any]:
    if not body.confirm:
        raise HTTPException(status_code=428, detail="Explicit confirmation is required before model inference.")
    if provider_id == "local_diagnostic":
        raise HTTPException(
            status_code=409,
            detail="The deterministic engine has no generative inference endpoint.",
        )
    if provider_id == "huggingface_embeddings":
        return await connection_test(provider_id)
    if not settings.cloud_inference_enabled and provider_id in CLOUD_PROVIDERS:
        raise HTTPException(status_code=403, detail="Cloud inference is disabled by administrator policy.")
    provider = _provider_for(provider_id)
    if not provider.health().configured:
        raise HTTPException(status_code=409, detail=provider.health().reason or "Provider is not configured.")
    try:
        test_result = await _execute_smoke_test(provider)
    except Exception as exc:
        error = sanitized_error(translate_provider_error(exc))
        raise HTTPException(status_code=502, detail=error) from exc
    return test_result


@router.post("/provider-control/active", dependencies=[Depends(require_admin)])
async def activate_provider(body: ProviderActivation) -> dict[str, Any]:
    if body.provider == "huggingface_embeddings":
        raise HTTPException(status_code=400, detail="Embedding models are selected independently from the investigation provider.")
    if body.provider in CLOUD_PROVIDERS:
        if not settings.cloud_inference_enabled:
            raise HTTPException(status_code=403, detail="Enable cloud inference in Policies before selecting this provider.")
        if not body.confirm_cloud:
            raise HTTPException(status_code=428, detail="Explicit confirmation is required before enabling a potentially paid provider.")
    provider = _provider_for(body.provider)
    if not provider.health().configured:
        raise HTTPException(status_code=409, detail=provider.health().reason or "Provider is not configured.")
    selected_model = body.model
    if body.provider == "local_diagnostic":
        selected_model = None
    elif not selected_model:
        selected_model = provider.model
    if body.provider in GENERATION_PROVIDERS:
        discovery = await models(body.provider)
        available = {str(item["id"]) for item in discovery["models"]}
        if selected_model not in available:
            raise HTTPException(status_code=409, detail="Select a model returned by the provider model list.")
        test_provider = _provider_for(body.provider)
        if isinstance(test_provider, OllamaProvider):
            test_provider = OllamaProvider(model=selected_model)
        elif isinstance(test_provider, GeminiProvider):
            test_provider = GeminiProvider(model=selected_model)
        elif isinstance(test_provider, OpenAIProvider):
            test_provider = OpenAIProvider(model=selected_model)
        elif isinstance(test_provider, HybridProvider):
            test_provider.gemini.model = selected_model
            test_provider.model = selected_model
        result = (
            await validate_provider_connection(body.provider)
            if selected_model == provider.model
            else await _validate_candidate(test_provider)
        )
        if result.reachable is not True:
            raise HTTPException(status_code=409, detail=sanitized_error(result.reason or "Selected model did not pass connection validation."))
        if verification_for(test_provider)["verification_status"] != "inference_verified":
            try:
                await _execute_smoke_test(test_provider)
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=sanitized_error(translate_provider_error(exc)),
                ) from exc
    remember_configuration()
    if body.provider == "ollama":
        settings.ollama_model = selected_model
    elif body.provider == "gemini":
        settings.gemini_model = selected_model
    elif body.provider == "openai":
        settings.openai_model = selected_model
    elif body.provider == "hybrid":
        settings.gemini_model = selected_model
    settings.llm_provider = body.provider
    return {"provider": body.provider, "model": selected_model, "active_for": "new investigations"}


@router.post("/provider-control/rollback", dependencies=[Depends(require_admin)])
async def rollback_provider() -> dict[str, Any]:
    previous = previous_configuration()
    if previous is None:
        raise HTTPException(status_code=409, detail="No earlier provider configuration is available for rollback.")
    provider_name, ollama_model, gemini_model, openai_model = previous
    remember_configuration()
    settings.llm_provider = provider_name
    settings.ollama_model = ollama_model
    settings.gemini_model = gemini_model
    settings.openai_model = openai_model
    provider = get_provider()
    return {"provider": provider.provider_name, "model": getattr(provider, "model", None), "active_for": "new investigations"}


@router.get("/provider-control/policies")
async def get_policies() -> dict[str, Any]:
    return {
        "max_llm_calls": settings.max_llm_calls,
        "max_provider_requests": settings.max_provider_requests,
        "max_model_tokens": settings.max_model_tokens,
        "max_model_input_tokens": settings.max_model_input_tokens,
        "max_model_output_tokens": settings.max_model_output_tokens,
        "max_tool_calls": settings.max_tool_calls,
        "max_investigation_seconds": settings.max_investigation_seconds,
        "provider_retry_count": settings.provider_retry_count,
        "provider_timeout_seconds": settings.provider_timeout_seconds,
        "cloud_inference_enabled": settings.cloud_inference_enabled,
        "preferred_provider": settings.llm_provider,
        "fallback_provider": "local_diagnostic" if settings.llm_provider in {"hybrid", "hybrid_gemini"} else None,
        "routing": "Generative steps use the selected provider; the critic uses it only when structured output is supported. Embeddings are independent.",
        "persistence": "Process memory; set server environment values to persist across restarts.",
    }


@router.put("/provider-control/policies", dependencies=[Depends(require_admin)])
async def update_policies(body: PolicyUpdate) -> dict[str, Any]:
    updates = body.model_dump(exclude_unset=True)
    was_cloud = settings.llm_provider.strip().lower() in CLOUD_PROVIDERS
    if updates.get("cloud_inference_enabled") is False and was_cloud:
        remember_configuration()
        settings.llm_provider = "local_diagnostic"
    for key, value in updates.items():
        setattr(settings, key, value)
    return await get_policies()


@router.get("/provider-control/usage")
async def usage_analytics(
    time_range: Literal["current_session", "today", "last_7_days", "all"] = Query(default="all"),
    investigation_id: str | None = Query(default=None, max_length=100),
    provider: str | None = Query(default=None, max_length=80),
    model: str | None = Query(default=None, max_length=180),
) -> dict[str, Any]:
    persisted = list_investigations(limit=None)
    by_id = {item.get("id"): item for item in persisted}
    by_id.update(ACTIVE)
    runs = list(by_id.values())
    now = datetime.now(UTC)
    if time_range == "current_session":
        lower = SERVER_STARTED_AT
    elif time_range == "today":
        lower = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif time_range == "last_7_days":
        lower = now - timedelta(days=7)
    else:
        lower = None

    def timestamp(run: dict[str, Any]) -> datetime | None:
        try:
            value = datetime.fromisoformat(str(run.get("created_at", "")))
            return value if value.tzinfo else value.replace(tzinfo=UTC)
        except ValueError:
            return None

    selected = []
    for run in runs:
        created = timestamp(run)
        if lower and (created is None or created < lower):
            continue
        if investigation_id and run.get("id") != investigation_id:
            continue
        if provider and run.get("provider") != provider:
            continue
        if model and run.get("model") != model:
            continue
        selected.append(run)
    selected.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    rows = [_usage_row(run) for run in selected]
    live_rows = [row for row in rows if row["provider_requests"] is not None and row["provider_requests"] > 0]
    usage_inputs = [row["input_tokens"] for row in live_rows]
    usage_outputs = [row["output_tokens"] for row in live_rows]
    complete_inputs = bool(live_rows) and all(value is not None for value in usage_inputs)
    complete_outputs = bool(live_rows) and all(value is not None for value in usage_outputs)
    failed_values = [row["failed_requests"] for row in live_rows]
    failure_measured = bool(live_rows) and all(value is not None for value in failed_values)
    successes = sum(row["successful_requests"] or 0 for row in live_rows)
    failures = sum(failed_values) if failure_measured else None
    latencies = [row["mean_latency_ms"] for row in live_rows if row["mean_latency_ms"] is not None]
    tool_counts: Counter[str] = Counter()
    provider_groups: dict[str, dict[str, int]] = defaultdict(lambda: {"investigations": 0, "requests": 0})
    time_groups: dict[str, dict[str, int]] = defaultdict(lambda: {"input_tokens": 0, "output_tokens": 0})
    latency_rows = []
    for run, row in zip(selected, rows):
        for item in run.get("tool_history", []):
            if isinstance(item, dict) and isinstance(item.get("tool_name"), str):
                tool_counts[item["tool_name"]] += 1
        provider_name = str(run.get("provider") or run.get("mode") or "unavailable")
        provider_groups[provider_name]["investigations"] += 1
        provider_groups[provider_name]["requests"] += row["provider_requests"] or 0
        date = str(run.get("created_at", ""))[:10]
        if row["input_tokens"] is not None:
            time_groups[date]["input_tokens"] += row["input_tokens"]
        if row["output_tokens"] is not None:
            time_groups[date]["output_tokens"] += row["output_tokens"]
        if row["mean_latency_ms"] is not None:
            latency_rows.append(
                {"investigation_id": row["id"], "model": row["model"], "latency_ms": row["mean_latency_ms"]}
            )
    simulation_count = sum(
        len((run.get("intelligence") or {}).get("simulation") or [])
        + len((run.get("intelligence") or {}).get("manual_simulations") or [])
        for run in selected
    )
    deterministic_count = sum(run.get("mode") == "local_diagnostic" for run in selected)
    fallback_count = sum(run.get("fallback_status") == "degraded" for run in selected)
    successes_status = sum(run.get("status") in {"completed", "insufficient_evidence"} for run in selected)
    cancelled = sum(run.get("status") == "cancelled" for run in selected)
    request_total = sum((row["provider_requests"] or 0) for row in live_rows)
    totals = {
        "investigations": len(selected),
        "input_tokens": sum(usage_inputs) if complete_inputs else 0 if not live_rows and selected else None,
        "output_tokens": sum(usage_outputs) if complete_outputs else 0 if not live_rows and selected else None,
        "total_tokens": (
            sum(usage_inputs) + sum(usage_outputs)
            if complete_inputs and complete_outputs
            else 0
            if not live_rows and selected
            else None
        ),
        "provider_requests": request_total,
        "successful_requests": successes,
        "failed_requests": failures,
        "provider_failure_rate": failures / (successes + failures) if failure_measured and successes + failures else 0 if failure_measured else None,
        "internal_llm_calls": _sum_known(selected, "llm_calls"),
        "tool_calls": _sum_known(selected, "tool_calls"),
        "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "fallback_count": fallback_count,
        "completed_investigations": successes_status,
        "cancelled_investigations": cancelled,
        "local_deterministic_investigations": deterministic_count,
        "embedding_calls": None,
        "embedding_calls_note": "Embedding calls are not persisted per investigation.",
        "simulation_operations": simulation_count,
    }
    return {
        "filters": {
            "time_range": time_range,
            "investigation_id": investigation_id,
            "provider": provider,
            "model": model,
        },
        "totals": totals,
        "investigations": rows[:500],
        "charts": {
            "tokens_over_time": [
                {"date": key, **value}
                for key, value in sorted(time_groups.items())
            ],
            "provider_distribution": [
                {"provider": key, **value} for key, value in sorted(provider_groups.items())
            ],
            "latency": latency_rows,
            "tool_usage": [{"tool": key, "calls": value} for key, value in sorted(tool_counts.items())],
            "request_outcomes": [
                {"outcome": "successful", "requests": successes},
                {"outcome": "failed", "requests": failures},
            ]
            if failure_measured
            else [],
        },
    }


def _usage_row(run: dict[str, Any]) -> dict[str, Any]:
    tokens = run.get("token_usage") or {}
    successful = tokens.get("requests")
    failed = tokens.get("failed_requests")
    attempted = (
        successful + failed
        if isinstance(successful, int) and isinstance(failed, int)
        else successful
        if isinstance(successful, int)
        else None
    )
    latency_samples = tokens.get("latency_samples")
    latency_total = tokens.get("latency_ms_total")
    mean_latency = (
        round(latency_total / latency_samples, 2)
        if isinstance(latency_total, (int, float))
        and isinstance(latency_samples, int)
        and latency_samples > 0
        else None
    )
    return {
        "id": run.get("id"),
        "created_at": run.get("created_at"),
        "status": run.get("status"),
        "mode": run.get("mode"),
        "provider": run.get("provider"),
        "model": run.get("model"),
        "input_tokens": tokens.get("input"),
        "output_tokens": tokens.get("output"),
        "successful_requests": successful if isinstance(successful, int) else None,
        "failed_requests": failed if isinstance(failed, int) else None,
        "provider_requests": attempted,
        "internal_llm_calls": run.get("llm_calls"),
        "tool_calls": run.get("tool_calls"),
        "mean_latency_ms": mean_latency,
        "fallback_status": run.get("fallback_status"),
    }


def _recorded_provider_totals(provider_id: str, model: str | None) -> dict[str, Any]:
    runs = [
        run
        for run in list_investigations(limit=None)
        if run.get("provider") == provider_id
        and run.get("model") == model
    ]
    measured = [
        run
        for run in runs
        if (
            isinstance((run.get("token_usage") or {}).get("requests"), int)
            and (run.get("token_usage") or {}).get("requests", 0) > 0
        )
        or (
            isinstance((run.get("token_usage") or {}).get("failed_requests"), int)
            and (run.get("token_usage") or {}).get("failed_requests", 0) > 0
        )
    ]
    if not runs:
        return {
            "requests": 0,
            "input_tokens": 0 if provider_id == "local_diagnostic" else None,
            "output_tokens": 0 if provider_id == "local_diagnostic" else None,
        }
    successful = [
        (run.get("token_usage") or {}).get("requests") for run in measured
    ]
    failed = [
        (run.get("token_usage") or {}).get("failed_requests") for run in measured
    ]
    input_values = [(run.get("token_usage") or {}).get("input") for run in measured]
    output_values = [(run.get("token_usage") or {}).get("output") for run in measured]
    return {
        "requests": (
            sum(successful) + sum(failed)
            if successful and all(type(value) is int for value in successful + failed)
            else 0
            if not measured
            else None
        ),
        "input_tokens": (
            sum(input_values)
            if measured and all(type(value) is int for value in input_values)
            else 0
            if not measured and provider_id == "local_diagnostic"
            else None
        ),
        "output_tokens": (
            sum(output_values)
            if measured and all(type(value) is int for value in output_values)
            else 0
            if not measured and provider_id == "local_diagnostic"
            else None
        ),
    }


def _sum_known(runs: list[dict[str, Any]], key: str) -> int | None:
    values = [run.get(key) for run in runs]
    if not values:
        return 0
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in values):
        return None
    return sum(values)


def _embedding_probe() -> float:
    model = encoder()
    if model.mode != "huggingface":
        raise RuntimeError("MiniLM is unavailable; keyword fallback is active.")
    first = model.encode("A shipment destination differs from the approved route.")
    second = model.encode("The delivery route has an unexpected destination.")
    score = model.similarity(first, second)
    if not 0 <= score <= 1:
        raise RuntimeError("MiniLM returned an invalid similarity score.")
    return round(score, 6)


async def _execute_smoke_test(provider: Any) -> dict[str, Any]:
    generation = provider.gemini if isinstance(provider, HybridProvider) else provider
    structured = getattr(generation, "_structured", None)
    if not callable(structured) and not isinstance(generation, OllamaProvider):
        raise ProviderUnavailable("This provider does not support structured inference.")
    state = {
        "signal": {
            "service": "shipment-transform",
            "summary": "A synthetic comparison reports matching shipment identities and differing destination values.",
        },
        "evidence": [
            {
                "id": "synthetic-comparison",
                "tool": "synthetic_test",
                "summary": "100 source shipment IDs match 100 processed IDs; 20 processed destination values differ.",
                "raw": {
                    "source_total": 100,
                    "processed_total": 100,
                    "matching_id_count": 100,
                    "destination_difference_count": 20,
                },
            }
        ],
    }
    started = time.perf_counter()
    before = {
        key: getattr(provider.usage, key, None)
        for key in ("requests", "failed_requests", "input_tokens", "output_tokens")
    }
    try:
        if isinstance(generation, OllamaProvider):
            raw = await generation._generate(
                "Analyze this synthetic observation. Do not assume a known diagnosis.",
                state,
                SmokeResponse,
                output_tokens=1024,
            )
            result = SmokeResponse.model_validate(raw)
        else:
            result = await generation._structured(
                SmokeResponse,
                "Analyze this synthetic observation. Do not assume a known diagnosis.",
                state,
                output_tokens=1024,
            )
        latency = (time.perf_counter() - started) * 1000
        record_inference_test_result(provider, True, latency)
    except Exception as exc:
        latency = (time.perf_counter() - started) * 1000
        error = sanitized_error(translate_provider_error(exc))
        record_inference_test_result(provider, False, latency, error)
        raise
    usage = provider.usage
    return {
        "status": "inference_verified",
        "provider": provider.provider_name,
        "model": provider.model,
        "result": result.model_dump(mode="json"),
        "latency_ms": round(latency, 2),
        "input_tokens": _delta(usage.input_tokens, before["input_tokens"]),
        "output_tokens": _delta(usage.output_tokens, before["output_tokens"]),
        "provider_requests": _delta(usage.requests, before["requests"]),
        "failed_requests": _delta(usage.failed_requests, before["failed_requests"]),
        "response_validated": True,
        "verified_at": datetime.now(UTC).isoformat(),
    }


def _delta(value: Any, before: Any) -> int | None:
    if not isinstance(value, int):
        return None
    if not isinstance(before, int):
        return value
    return max(0, value - before)


async def _validate_candidate(provider: Any):
    validator = getattr(provider, "validate_connection", None)
    if not callable(validator):
        return provider.health()
    return await validator()


