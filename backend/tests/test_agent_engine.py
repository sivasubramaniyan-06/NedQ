from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel

from app.agent.engine import InvestigationEngine
from app.agent.state import AgentBudget, RuntimeMode
from app.providers.local import LocalDiagnosticProvider


class ServiceArgs(BaseModel):
    service: str | None = None


class EmptyArgs(BaseModel):
    pass


class Registry:
    def __init__(self, dynamic: str = "get_service_metrics") -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.tools = [
            self.spec("get_service_health", ServiceArgs),
            self.spec("get_service_dependencies", ServiceArgs),
            self.spec(dynamic, ServiceArgs),
            self.spec("read_application_logs", ServiceArgs),
        ]

    @staticmethod
    def spec(name: str, input_model: type[BaseModel]) -> SimpleNamespace:
        return SimpleNamespace(
            name=name,
            description=f"Read {name}",
            input_model=input_model,
            timeout_seconds=1,
            provider_schema=lambda: {
                "type": "function",
                "name": name,
                "description": f"Read {name}",
                "parameters": input_model.model_json_schema(),
            },
        )

    def available_tools(self, capabilities: set[str] | None = None) -> list[SimpleNamespace]:
        del capabilities
        return self.tools

    async def execute(self, name: str, arguments: dict[str, Any], context: dict[str, Any]) -> Any:
        del context
        self.calls.append((name, arguments))
        evidence_id = f"ev-{name}"
        return SimpleNamespace(
            status="ok",
            duration_ms=2,
            data={"service": arguments.get("service"), "status": "healthy"},
            evidence=SimpleNamespace(
                id=evidence_id,
                source=f"reference://{name}",
                tool=name,
                kind=name,
                retrieved_at="2026-01-01T00:00:00Z",
                summary=f"Observed result from {name}",
                raw={"status": "healthy"},
            ),
        )


class AdaptiveProvider:
    mode = RuntimeMode.LIVE_AI

    def __init__(self, next_tool: str = "get_service_metrics") -> None:
        self.next_tool = next_tool
        self.actions = 0

    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        assert context["signal"]["service"] == "analytics"
        return [
            {
                "id": "hyp-metric",
                "description": "The metric source may explain the reported change.",
                "expected_observations": ["service metric observation"],
                "related_services": ["analytics"],
            },
            {
                "id": "hyp-log",
                "description": "A logged application condition may explain the report.",
                "expected_observations": ["error log"],
            },
        ]

    async def select_next_action(
        self, state_dict: dict[str, Any], tool_specs: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        self.actions += 1
        if any(item["tool"] == self.next_tool for item in state_dict["evidence"]):
            return None
        assert any(spec["name"] == self.next_tool for spec in tool_specs)
        return {
            "tool_name": self.next_tool,
            "arguments": {"service": "analytics"},
            "reason": "Test provider selects a tool using the initial context.",
            "hypothesis_id": "hyp-metric",
        }

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        assert state_dict["evidence"]
        return [
            {
                "hypothesis_id": "hyp-metric",
                "status": "supported",
                "supporting_evidence_ids": [new_evidence[0]["id"]],
                "explanation": "The retrieved observation supports the possibility.",
            }
        ]

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        evidence_id = state_dict["evidence"][-1]["id"]
        return {
            "symptom": state_dict["signal"]["summary"],
            "root_cause": "Evidence-supported test diagnosis.",
            "confidence_band": "medium",
            "confidence_score": 0.63,
            "affected_services": ["analytics"],
            "supporting_evidence_ids": [evidence_id],
            "contradicting_evidence_ids": [],
            "missing_information": [],
            "causal_chain": [
                {"step": "Observed cause", "evidence_ids": [evidence_id], "uncertain": False}
            ],
        }


def signal() -> dict[str, Any]:
    return {"service": "analytics", "summary": "Observed value changed", "domain": "data"}


@pytest.mark.asyncio
async def test_adaptive_path_selects_only_one_relevant_tool_after_initial_context() -> None:
    registry = Registry()
    provider = AdaptiveProvider("get_service_metrics")
    state = await InvestigationEngine(registry, provider).run(signal())

    assert state.status == "completed"
    assert [name for name, _ in registry.calls] == [
        "get_service_health",
        "get_service_dependencies",
        "get_service_metrics",
    ]
    assert state.diagnosis is not None
    assert state.diagnosis.supporting_evidence_ids == ["ev-get_service_metrics"]
    assert [step["step"] for step in state.diagnosis.causal_chain] == [
        "initiating_event",
        "failure_mechanism",
        "affected_component",
        "downstream_impact",
        "observed_signal",
    ]
    assert all(step["status"] == "uncertain" for step in state.diagnosis.causal_chain[:-1])
    assert state.budget.llm_calls == 5
    assert state.budget.tool_calls == 3


@pytest.mark.asyncio
async def test_noop_action_selector_does_not_consume_llm_calls_or_provider_requests() -> None:
    class NoopActionProvider(AdaptiveProvider):
        def __init__(self):
            super().__init__()
            self.usage = SimpleNamespace(requests=0)

        @staticmethod
        def will_call_model(method: str) -> bool:
            return method != "select_next_action"

        async def generate_hypotheses(self, context):
            self.usage.requests += 1
            return await super().generate_hypotheses(context)

        async def generate_diagnosis(self, state_dict):
            self.usage.requests += 1
            return await super().generate_diagnosis(state_dict)

        async def select_next_action(self, state_dict, tool_specs):
            self.actions += 1

    provider = NoopActionProvider()
    state = await InvestigationEngine(Registry(), provider).run(signal())

    assert state.status == "completed"
    assert state.budget.llm_calls == 2
    assert provider.usage.requests == 2


@pytest.mark.asyncio
async def test_provider_failure_is_explicit_and_never_silently_uses_local_rules() -> None:
    class BrokenProvider(AdaptiveProvider):
        async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
            raise RuntimeError("offline")

    state = await InvestigationEngine(Registry(), BrokenProvider()).run(signal())

    assert state.status == "provider_unavailable"
    assert state.mode == RuntimeMode.PROVIDER_UNAVAILABLE
    assert state.diagnosis is None
    assert state.stop_reason == "provider_unavailable"


@pytest.mark.asyncio
async def test_unsupported_tool_is_rejected_before_registry_execution() -> None:
    class UnsupportedProvider(AdaptiveProvider):
        async def select_next_action(
            self, state_dict: dict[str, Any], tool_specs: list[dict[str, Any]]
        ) -> dict[str, Any] | None:
            del state_dict, tool_specs
            self.actions += 1
            return {"tool_name": "run_shell", "arguments": {}}

    registry = Registry()
    state = await InvestigationEngine(
        registry,
        UnsupportedProvider(),
        budget=AgentBudget(max_llm_calls=3, max_tool_calls=10),
    ).run(signal())

    assert all(name != "run_shell" for name, _ in registry.calls)
    assert any(event.kind == "invalid_action" for event in state.events)
    assert state.status == "insufficient_evidence"


@pytest.mark.asyncio
async def test_cancel_event_stops_before_any_tool_access() -> None:
    registry = Registry()
    cancel = asyncio.Event()
    cancel.set()
    state = await InvestigationEngine(registry, AdaptiveProvider()).run(signal(), cancel)

    assert state.status == "cancelled"
    assert registry.calls == []


@pytest.mark.asyncio
async def test_invalid_diagnosis_evidence_reference_is_downgraded() -> None:
    class InvalidEvidenceProvider(AdaptiveProvider):
        async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
            del state_dict
            return {
                "root_cause": "Unsupported claim",
                "confidence_band": "high",
                "confidence_score": 0.99,
                "supporting_evidence_ids": ["ev-not-retrieved"],
                "contradicting_evidence_ids": [],
                "missing_information": [],
                "causal_chain": [],
            }

    state = await InvestigationEngine(Registry(), InvalidEvidenceProvider()).run(signal())

    assert state.diagnosis is not None
    assert state.diagnosis.confidence_band.value == "insufficient_evidence"
    assert state.diagnosis.root_cause == "Insufficient evidence to establish a root cause."


@pytest.mark.asyncio
async def test_local_mode_uses_transparent_deterministic_policy_and_stays_conservative() -> None:
    class ReconciliationRegistry(Registry):
        async def execute(
            self, name: str, arguments: dict[str, Any], context: dict[str, Any]
        ) -> Any:
            result = await super().execute(name, arguments, context)
            if name == "reconcile_records":
                result.evidence.raw = {
                    "service": "analytics",
                    "match": False,
                    "missing": 3,
                    "duplicates": 0,
                    "difference": 3,
                }
            return result

    registry = ReconciliationRegistry(dynamic="reconcile_records")
    state = await InvestigationEngine(registry, LocalDiagnosticProvider()).run(signal())

    assert state.mode == RuntimeMode.LOCAL_DIAGNOSTIC
    assert [name for name, _ in registry.calls] == [
        "get_service_health",
        "get_service_dependencies",
        "reconcile_records",
        "read_application_logs",
    ]
    assert state.budget.llm_calls == 0
    assert any(event.kind == "local_action_selected" for event in state.events)
    assert state.diagnosis is not None
    assert state.diagnosis.confidence_band.value == "medium"
    assert "Missing shipment records" in state.diagnosis.root_cause
    assert state.diagnosis.causal_chain[-1]["status"] == "supported"


@pytest.mark.asyncio
async def test_incomplete_log_evidence_does_not_promote_reconciliation_mechanism() -> None:
    class IncompleteRegistry(Registry):
        async def execute(
            self, name: str, arguments: dict[str, Any], context: dict[str, Any]
        ) -> Any:
            if name == "read_application_logs":
                return SimpleNamespace(
                    status="unavailable",
                    duration_ms=2,
                    data={"error": "structured log source unavailable"},
                    evidence=None,
                )
            result = await super().execute(name, arguments, context)
            if name == "reconcile_records":
                result.evidence.raw = {
                    "service": "analytics",
                    "match": False,
                    "missing": 3,
                    "duplicates": 0,
                    "difference": 3,
                }
            return result

    registry = IncompleteRegistry(dynamic="reconcile_records")
    state = await InvestigationEngine(registry, LocalDiagnosticProvider()).run(
        {
            "service": "analytics",
            "domain": "reconciliation",
            "summary": "Source and processed shipment record counts differ.",
        }
    )

    assert state.diagnosis is not None
    assert state.diagnosis.confidence_band.value == "insufficient_evidence"
    assert state.diagnosis.root_cause == "Insufficient evidence to establish a root cause."


@pytest.mark.asyncio
async def test_different_signal_domains_take_different_local_investigation_paths() -> None:
    data_registry = Registry(dynamic="reconcile_records")
    data_state = await InvestigationEngine(data_registry, LocalDiagnosticProvider()).run(
        {
            "service": "analytics",
            "domain": "reconciliation",
            "summary": "Source and processed shipment record counts differ.",
        }
    )
    pipeline_registry = Registry(dynamic="get_pipeline_status")
    pipeline_state = await InvestigationEngine(
        pipeline_registry, LocalDiagnosticProvider()
    ).run(
        {
            "service": "analytics",
            "domain": "pipeline",
            "summary": "The analytics pipeline run failed.",
        }
    )

    assert [name for name, _ in data_registry.calls][-1] == "reconcile_records"
    assert [name for name, _ in pipeline_registry.calls][-1] == "get_pipeline_status"
    assert data_state.budget.llm_calls == pipeline_state.budget.llm_calls == 0


@pytest.mark.asyncio
async def test_cancel_event_interrupts_an_in_flight_tool_call() -> None:
    class SlowRegistry(Registry):
        async def execute(
            self, name: str, arguments: dict[str, Any], context: dict[str, Any]
        ) -> Any:
            self.calls.append((name, arguments))
            await asyncio.sleep(10)
            return await super().execute(name, arguments, context)

    registry = SlowRegistry()
    cancel = asyncio.Event()
    task = asyncio.create_task(
        InvestigationEngine(registry, AdaptiveProvider()).run(signal(), cancel)
    )
    await asyncio.sleep(0.01)
    cancel.set()
    state = await task

    assert state.status == "cancelled"
    assert state.stop_reason == "operator_cancelled"
    assert registry.calls == [("get_service_health", {"service": "analytics"})]


@pytest.mark.asyncio
async def test_tool_and_llm_budgets_stop_before_additional_calls() -> None:
    tool_limited = await InvestigationEngine(
        Registry(), AdaptiveProvider(), budget=AgentBudget(max_tool_calls=1)
    ).run(signal())
    assert tool_limited.budget.tool_calls == 1
    assert tool_limited.stop_reason == "tool_call_budget_exhausted"

    registry = Registry()
    llm_limited = await InvestigationEngine(
        registry, AdaptiveProvider(), budget=AgentBudget(max_llm_calls=1)
    ).run(signal())
    assert llm_limited.budget.llm_calls == 1
    assert llm_limited.stop_reason == "llm_call_budget_exhausted"
    assert [name for name, _ in registry.calls] == [
        "get_service_health",
        "get_service_dependencies",
    ]


@pytest.mark.asyncio
async def test_identical_tool_call_budget_blocks_repeat() -> None:
    class RepeatingProvider(AdaptiveProvider):
        async def select_next_action(
            self, state_dict: dict[str, Any], tool_specs: list[dict[str, Any]]
        ) -> dict[str, Any] | None:
            del state_dict
            self.actions += 1
            assert any(spec["name"] == "get_service_metrics" for spec in tool_specs)
            return {
                "tool_name": "get_service_metrics",
                "arguments": {"service": "analytics"},
                "reason": "The provider repeats an identical read.",
            }

    registry = Registry()
    state = await InvestigationEngine(
        registry,
        RepeatingProvider(),
        budget=AgentBudget(max_identical_tool_calls=1),
    ).run(signal())

    assert state.stop_reason == "repeated_tool_call_limit"
    assert [name for name, _ in registry.calls].count("get_service_metrics") == 1
    assert any(event.kind == "duplicate_action_blocked" for event in state.events)
