"""Integration checks for specialist routing and independent review."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.agent.engine import InvestigationEngine
from app.intelligence.state import IntelligenceState
from app.intelligence.workflow import (
    CriticResponse,
    classify_incident,
    independent_critic,
    initial_state,
    prepare_intelligence,
    transition,
)
from app.monitoring import RollingCountBaseline
from app.providers.budget import reserve_model_request
from app.providers.openai import strict_schema


def investigation():
    now = datetime.now(UTC)
    scope = {
        "window_start": (now - timedelta(hours=1)).isoformat(),
        "window_end": now.isoformat(),
        "eligibility": "all shipments",
        "aggregation": "identity_count",
        "sampling": "complete",
    }
    return {
        "id": "inv-test",
        "created_at": now.isoformat(),
        "status": "completed",
        "signal": {"domain": "reconciliation"},
        "diagnosis": {
            "confidence_band": "medium",
            "root_cause": "A transformation filter excluded eligible records.",
            "supporting_evidence_ids": ["ev-log", "ev-count"],
            "contradicting_evidence_ids": [],
        },
        "evidence": [
            {
                "id": "ev-log",
                "tool": "read_application_logs",
                "raw": {
                    "items": [
                        {
                            "message": "Transformation filter excluded eligible records",
                            "attributes": {"excluded_records": 3},
                        }
                    ]
                },
            },
            {
                "id": "ev-count",
                "tool": "reconcile_records",
                "source": "warehouse",
                "retrieved_at": now.isoformat(),
                "raw": {**scope, "missing": 3, "match": False},
            },
        ],
        "budget": {"max_llm_calls": 3},
        "llm_calls": 0,
        "intelligence": initial_state("inv-test"),
    }


def test_typed_state_and_actual_transitions():
    state = initial_state("inv-test")
    IntelligenceState.model_validate(state)
    transition(
        state, "data_quality", "collecting_evidence", "Reading counts", tool="reconcile_records"
    )
    transition(state, "data_quality", "completed", "Received counts", evidence_ids=["ev-count"])
    agent = next(a for a in state["agents"] if a["role"] == "data_quality")
    assert agent["tool_calls"] == 1 and agent["evidence_ids"] == ["ev-count"]
    assert agent["duration_ms"] >= 0 and len(state["events"]) == 2


def test_volume_signal_does_not_imply_processing_loss():
    inv = investigation()
    inv["signal"]["domain"] = "shipment_volume"
    inv["evidence"][1]["raw"].update(match=True, missing=0)
    assert classify_incident(inv)["classification"] == "false_alarm_for_processing_loss"
    inv["evidence"] = []
    assert classify_incident(inv)["classification"] == "insufficient_evidence"


def test_completeness_failure_does_not_prove_staleness():
    assert not InvestigationEngine._row_has_freshness_problem(
        {"status": "degraded", "freshness_status": "current", "completeness_ratio": 0.7}
    )
    assert InvestigationEngine._row_has_freshness_problem({"freshness_status": "delayed"})


def test_baseline_samples_elapsed_windows_and_retains_the_latest_alert(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr("app.monitoring.time.monotonic", lambda: clock[0])
    baseline = RollingCountBaseline(minimum_samples=3, minimum_interval_seconds=8)
    assert baseline.observe(10) is None
    clock[0] = 2
    assert baseline.observe(10) is None
    for count in (14, 18, 22):
        clock[0] += 8
        assert baseline.observe(count) is None
    clock[0] += 8
    alert = baseline.observe(22)
    assert alert == {"observed_delta": 0, "baseline_delta": 4}
    clock[0] += 2
    assert baseline.observe(22) == alert


@pytest.mark.asyncio
async def test_independent_model_rejection_and_invalid_citations(monkeypatch):
    inv = investigation()
    calls = []

    async def structured(model, task, state):
        calls.append((model, task, state))
        provider.usage.requests += 1
        provider.usage.input_tokens += 10
        provider.usage.output_tokens += 2
        return model(
            status="rejected", findings=[], critical_contradictions=[], evidence_ids=["ev-count"]
        )

    provider = SimpleNamespace(
        mode="live_ai",
        model="test-model",
        _structured=structured,
        usage=SimpleNamespace(
            requests=0,
            failed_requests=0,
            input_tokens=0,
            output_tokens=0,
        ),
    )
    monkeypatch.setattr("app.intelligence.workflow.get_provider", lambda: provider)
    review = await independent_critic(inv, {"blocks_approval": False}, [])
    assert review.status == "rejected" and review.mode == "live_ai"
    assert calls[0][0] is CriticResponse and "Independently challenge" in calls[0][1]
    assert inv["llm_calls"] == 1 and inv["token_usage"]["input"] == 10

    async def invalid(model, _task, _state):
        return model(
            status="accepted", findings=[], critical_contradictions=[], evidence_ids=["made-up"]
        )

    provider._structured = invalid
    assert (await independent_critic(inv, {"blocks_approval": False}, [])).status == "unavailable"


@pytest.mark.asyncio
async def test_conflicts_abstain_and_block_before_planning(monkeypatch):
    inv = investigation()
    other = {
        **inv["evidence"][1],
        "id": "ev-other",
        "raw": {**inv["evidence"][1]["raw"], "missing": 8},
    }
    inv["evidence"].append(other)
    monkeypatch.setattr("app.intelligence.workflow.save_investigation", lambda _: None)
    monkeypatch.setattr("app.intelligence.workflow.obtain_snapshot", lambda _: None)
    state = await prepare_intelligence(inv)
    assert state["status"] == "blocked"
    assert inv["status"] == "insufficient_evidence"
    assert inv["diagnosis"]["confidence_band"] == "insufficient_evidence"
    assert "ev-other" in inv["diagnosis"]["contradicting_evidence_ids"]
    assert not state["simulation"]


def test_openai_strict_schema_requires_nested_properties():
    schema = strict_schema(CriticResponse)
    assert set(schema["required"]) == set(schema["properties"])
    finding = schema["$defs"]["CriticFinding"]
    assert finding["additionalProperties"] is False
    assert set(finding["required"]) == set(finding["properties"])


def test_model_budget_reserves_tokens_and_enforces_configured_prices():
    budget = {
        "max_model_tokens": 100_000,
        "max_model_output_tokens": 100,
        "max_model_cost_usd": 1,
        "model_input_usd_per_million": 2,
        "model_output_usd_per_million": 4,
    }
    reserve_model_request(budget, {"signal": "example"})
    assert 0 < budget["reserved_model_tokens"] <= 100_000
    assert 0 < budget["reserved_model_cost_usd"] <= 1
    with pytest.raises(ValueError, match="token reservation"):
        reserve_model_request({"max_model_tokens": 1}, {})
    with pytest.raises(ValueError, match="explicit input and output prices"):
        reserve_model_request({"max_model_cost_usd": 1}, {})
    with pytest.raises(ValueError, match="cost reservation"):
        reserve_model_request({**budget, "max_model_cost_usd": 0.000001}, {})


def test_model_budget_reserves_provider_retry_attempts():
    budget = {
        "max_provider_requests": 3,
        "provider_retry_count": 1,
    }
    reserve_model_request(budget, {"signal": "example"})
    assert budget["reserved_provider_requests"] == 2
    with pytest.raises(ValueError, match="(?i)provider request reservation"):
        reserve_model_request(budget, {"signal": "second"})
    assert budget["reserved_provider_requests"] == 2
