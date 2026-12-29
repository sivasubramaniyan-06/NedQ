"""Application runtime for bounded, event-persisted investigations."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from app.agent.engine import InvestigationEngine
from app.agent.state import AgentBudget, InvestigationState
from app.approval.service import build_package
from app.approval.store import save_new
from app.config import settings
from app.connectors.reference import ReferenceConnector, redact
from app.intelligence.workflow import (
    analyze_investigation,
    initial_state,
    observe_event,
    prepare_intelligence,
)
from app.providers.control import record_inference_result
from app.providers.factory import get_provider
from app.storage import get_investigation, list_investigations, save_investigation
from app.tools import registry as tool_registry

ACTIVE: dict[str, dict[str, Any]] = {}
CANCEL_EVENTS: dict[str, asyncio.Event] = {}
TASKS: dict[str, asyncio.Task[None]] = {}


class RegisteredTools:
    """Adapter that keeps runtime calls behind the static read-only registry."""

    def __init__(self, capabilities: set[str] | None = None) -> None:
        self.capabilities = capabilities or set()

    def available_tools(self, capabilities: set[str] | None = None) -> list[Any]:
        selected = self.capabilities if capabilities is None else capabilities
        return tool_registry.available_tools(set(selected) | {"local_evidence_context"})

    async def execute(self, name: str, arguments: dict[str, Any], context: dict[str, Any]) -> Any:
        bounded_context = {
            **context,
            "capabilities": sorted(self.capabilities | {"local_evidence_context"}),
        }
        return await tool_registry.execute(name, arguments, bounded_context)


def now() -> str:
    return datetime.now(UTC).isoformat()


def _initial(identifier: str, signal: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": identifier,
        "status": "queued",
        "mode": "local_diagnostic",
        "created_at": now(),
        "signal": signal,
        "hypotheses": [],
        "events": [],
        "evidence": [],
        "diagnosis": None,
        "tool_calls": 0,
        "token_usage": {"input": None, "output": None, "requests": 0},
        "tool_history": [],
        "current_stage": "queued",
    }


async def _run(
    identifier: str, inv: dict[str, Any], cancel_event: asyncio.Event, provider: Any
) -> None:
    capabilities: set[str] = set()
    try:
        health = await ReferenceConnector().get("/api/v1/health")
        advertised = health["data"].get("capabilities", [])
        if isinstance(advertised, list):
            capabilities = {str(item) for item in advertised}
    except Exception:  # noqa: BLE001 - missing health means no remote capabilities
        capabilities = set()

    async def on_event(item: Any) -> None:
        row = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item)
        row["investigation_id"] = identifier
        inv["events"].append(row)
        observe_event(inv["intelligence"], row)
        inv["status"] = "investigating"
        inv["current_stage"] = row.get("stage")
        save_investigation(inv)

    budget = AgentBudget(
        max_tool_calls=settings.max_tool_calls,
        max_provider_requests=settings.max_provider_requests,
        max_llm_calls=settings.max_llm_calls,
        max_model_tokens=settings.max_model_tokens,
        max_model_input_tokens=settings.max_model_input_tokens,
        max_model_output_tokens=settings.max_model_output_tokens,
        provider_retry_count=settings.provider_retry_count,
        max_model_cost_usd=settings.max_model_cost_usd,
        model_input_usd_per_million=settings.model_input_usd_per_million,
        model_output_usd_per_million=settings.model_output_usd_per_million,
        max_duration_seconds=settings.max_investigation_seconds,
        max_identical_tool_calls=settings.max_repeated_tool_calls,
    )
    engine = InvestigationEngine(
        RegisteredTools(capabilities),
        provider,
        budget=budget,
        environment=settings.reference_url,
        event_callback=on_event,
    )
    try:
        state: InvestigationState = await engine.run(inv["signal"], cancel_event)
        _complete_record(identifier, inv, state, provider)
        await analyze_investigation(inv)
        if inv.get("status") in {"completed", "insufficient_evidence"}:
            await prepare_intelligence(inv, provider)
            inv["completed_at"] = now()
            inv["duration_seconds"] = (
                datetime.fromisoformat(inv["completed_at"])
                - datetime.fromisoformat(inv["created_at"])
            ).total_seconds()
            save_new(build_package(inv))
            save_investigation(inv)
        usage = getattr(provider, "usage", None)
        if usage is not None and (usage.requests or usage.failed_requests):
            record_inference_result(
                provider,
                usage.last_request_success
                and inv.get("status") not in {"provider_unavailable", "failed"},
                usage.last_latency_ms,
            )
    except asyncio.CancelledError:
        inv["status"] = "cancelled"
        inv["completed_at"] = now()
        intelligence = inv.get("intelligence") or {}
        intelligence["status"] = "blocked"
        for agent in intelligence.get("agents", []):
            if agent["status"] in {"waiting", "running", "collecting_evidence"}:
                agent["status"] = "cancelled"
                agent["summary"] = "Investigation cancelled."
        save_investigation(inv)
        raise
    except Exception as exc:  # noqa: BLE001 - a failed run is persisted for inspection
        if inv.get("status") not in {"completed", "insufficient_evidence"}:
            inv["status"] = "failed"
        inv["intelligence"]["status"] = "blocked"
        inv["intelligence"]["error"] = type(exc).__name__
        inv["error"] = type(exc).__name__
        inv["completed_at"] = now()
        save_investigation(inv)
    finally:
        CANCEL_EVENTS.pop(identifier, None)
        TASKS.pop(identifier, None)
        ACTIVE.pop(identifier, None)


def _complete_record(
    identifier: str, inv: dict[str, Any], state: InvestigationState, provider: Any
) -> None:
    state.id = identifier
    hypotheses = []
    for item in state.hypotheses:
        hypotheses.append(
            {
                "id": item.id,
                "claim": item.description,
                "description": item.description,
                "status": item.status.value,
                "confidence": None,
                "evidence_ids": item.supporting_evidence_ids,
                "supporting_evidence_ids": item.supporting_evidence_ids,
                "contradicting_evidence_ids": item.contradicting_evidence_ids,
                "expected_observations": item.expected_observations,
                "missing_evidence": item.missing_evidence,
                "related_services": item.related_services,
                "explanation": item.explanation,
            }
        )
    evidence = [
        {
            "id": item.id,
            "source": item.source,
            "tool": item.tool,
            "kind": item.kind,
            "summary": item.summary,
            "retrieved_at": item.retrieved_at,
            "supports": [
                hypothesis.id
                for hypothesis in state.hypotheses
                if item.id in hypothesis.supporting_evidence_ids
            ],
            "raw": item.raw,
            "reliability": item.reliability,
        }
        for item in state.evidence
    ]
    diagnosis = None
    if state.diagnosis:
        diagnosis = {
            "status": state.diagnosis.status,
            "symptom": state.diagnosis.symptom,
            "root_cause": state.diagnosis.root_cause,
            "confidence": state.diagnosis.confidence_score,
            "confidence_band": state.diagnosis.confidence_band.value,
            "confidence_score": state.diagnosis.confidence_score,
            "affected_services": state.diagnosis.affected_services,
            "supporting_evidence_ids": state.diagnosis.supporting_evidence_ids,
            "contradicting_evidence_ids": state.diagnosis.contradicting_evidence_ids,
            "missing_information": state.diagnosis.missing_information,
            "causal_chain": state.diagnosis.causal_chain,
            "explanation": state.diagnosis.explanation,
        }
    usage = getattr(provider, "usage", None)
    usage_data = usage.model_dump(mode="json") if hasattr(usage, "model_dump") else {}
    state_data = state.model_dump(mode="json")
    inv.update(
        {
            "id": identifier,
            "status": state.status,
            "mode": state.mode.value,
            "provider": getattr(provider, "provider_name", None),
            "model": getattr(provider, "model", None),
            "created_at": state.created_at.isoformat(),
            "completed_at": state.completed_at.isoformat() if state.completed_at else now(),
            "signal": state.signal,
            "environment": state.environment,
            "service_context": state.service_context,
            "dependencies": state.dependencies,
            "hypotheses": hypotheses,
            "evidence": evidence,
            "diagnosis": diagnosis,
            "events": inv["events"],
            "tool_calls": state.budget.tool_calls,
            "llm_calls": state.budget.llm_calls,
            "tool_history": [item.model_dump(mode="json") for item in state.tool_history],
            "token_usage": {
                "input": usage_data.get("input_tokens"),
                "output": usage_data.get("output_tokens"),
                "requests": usage_data.get("requests", 0),
                "failed_requests": usage_data.get("failed_requests", 0),
                "latency_ms_total": usage_data.get("latency_ms_total", 0),
                "latency_samples": usage_data.get("latency_samples", 0),
                "last_latency_ms": usage_data.get("last_latency_ms"),
            },
            "budget": state.budget.model_dump(mode="json"),
            "current_stage": state.stage.value,
            "stop_reason": state.stop_reason,
            "fallback_status": state.service_context.get("fallback_status", "inactive"),
            "fallback_reason": state.service_context.get("fallback_reason"),
            "duration_seconds": (
                (state.completed_at - state.created_at).total_seconds()
                if state.completed_at
                else None
            ),
            "timeline": state.timeline,
            "agent_state": state_data,
        }
    )
    save_investigation(inv)


async def start(signal: dict[str, Any]) -> dict[str, Any]:
    identifier = "inv-" + uuid.uuid4().hex[:8]
    inv = _initial(identifier, redact(signal))
    inv["intelligence"] = initial_state(identifier)
    ACTIVE[identifier] = inv
    save_investigation(inv)
    event = {
        "id": str(uuid.uuid4()),
        "stage": "queued",
        "kind": "accepted",
        "message": "Investigation accepted; configured telemetry access is read-only.",
        "created_at": now(),
        "evidence_id": None,
        "data": {},
    }
    inv["events"].append(event)
    cancel_event = asyncio.Event()
    CANCEL_EVENTS[identifier] = cancel_event
    provider = get_provider()
    task = asyncio.create_task(
        _run(identifier, inv, cancel_event, provider), name=f"nedq-{identifier}"
    )
    TASKS[identifier] = task
    save_investigation(inv)
    return inv


def fetch(identifier: str) -> dict[str, Any] | None:
    active = ACTIVE.get(identifier)
    if active and active.get("status") in {"queued", "investigating", "cancelling"}:
        return active
    return get_investigation(identifier) or active


def recent() -> list[dict[str, Any]]:
    persisted = list_investigations()
    by_id = {item.get("id"): item for item in persisted}
    by_id.update(
        {
            key: value
            for key, value in ACTIVE.items()
            if value.get("status") in {"queued", "investigating", "cancelling"}
        }
    )
    return sorted(by_id.values(), key=lambda item: item.get("created_at", ""), reverse=True)


def cancel(identifier: str) -> str | None:
    inv = fetch(identifier)
    if inv is None:
        return None
    if inv.get("status") in {"queued", "investigating", "running"}:
        cancellation = CANCEL_EVENTS.get(identifier)
        if cancellation is not None:
            cancellation.set()
        inv["status"] = "cancelling"
        save_investigation(inv)
    elif identifier in TASKS and (inv.get("intelligence") or {}).get("status") in {
        "running",
        "investigated",
        "reviewing",
    }:
        TASKS[identifier].cancel()
        inv["status"] = "cancelling"
        save_investigation(inv)
    return str(inv.get("status", "unknown"))
