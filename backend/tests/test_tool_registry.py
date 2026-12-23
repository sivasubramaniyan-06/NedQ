import pytest

from app.connectors.reference import ReferenceConnector
from app.tools.registry import (
    SPECS,
    ToolResult,
    available_tools,
    execute,
)


def test_default_registry_has_only_named_read_tools():
    specs = available_tools()
    names = {spec.name for spec in specs}
    assert "get_service_health" in names
    assert "reconcile_records" in names
    assert "get_recent_commits" not in names
    assert "inspect_approved_code_diff" not in names
    assert all(spec.required_permissions == ("target.read",) for spec in specs)


def test_capabilities_filter_advertised_tools():
    specs = available_tools({"service_health", "record_reconciliation"})
    assert {spec.name for spec in specs} == {
        "get_service_health",
        "get_record_counts",
        "reconcile_records",
    }


def test_provider_schema_is_strict_and_uses_typed_parameters():
    tool = SPECS["get_service_metrics"].provider_schema()
    assert tool["type"] == "function"
    assert tool["function"]["name"] == "get_service_metrics"
    schema = tool["function"]["parameters"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    assert "title" not in schema
    assert all("default" not in item for item in schema["properties"].values())
    assert "limit" in schema["properties"]


@pytest.mark.asyncio
async def test_unknown_tool_is_rejected_without_connector_access():
    result = await execute("run_shell", {"command": "echo unsafe"}, {})
    assert isinstance(result, ToolResult)
    assert result.status == "unavailable"
    assert result.error_code == "unknown_tool"


@pytest.mark.asyncio
async def test_invalid_arguments_are_rejected_before_connector_access():
    result = await execute("get_pipeline_runs", {"pipeline_id": "../../control"}, {})
    assert result.status == "error"
    assert result.error_code == "invalid_arguments"


@pytest.mark.asyncio
async def test_permission_and_capability_checks_are_external_to_provider():
    denied = await execute("get_service_health", {}, {"permissions": set()})
    assert denied.status == "error"
    assert denied.error_code == "permission_denied"

    unsupported = await execute(
        "get_pipeline_errors",
        {"pipeline_id": "shipment-analytics"},
        {"capabilities": {"service_health"}},
    )
    assert unsupported.status == "unavailable"
    assert unsupported.error_code == "unsupported_capability"


@pytest.mark.asyncio
async def test_read_result_has_source_time_query_and_evidence(monkeypatch):
    async def fake_get(self, path, params=None):
        assert path == "/api/v1/metrics"
        assert "limit" in params
        return {
            "data": {"items": [{"service": "api", "error_rate": 0.03}]},
            "source": "https://approved.example/api/v1/metrics",
            "retrieved_at": "2026-01-01T00:00:00Z",
        }

    monkeypatch.setattr(ReferenceConnector, "get", fake_get)
    result = await execute(
        "get_service_metrics",
        {"service": "api", "limit": 10},
        {"connector": ReferenceConnector(), "target_id": "reference-platform"},
    )
    assert result.status == "ok"
    assert result.evidence is not None
    assert result.evidence.source.endswith("/api/v1/metrics")
    assert result.evidence.retrieved_at == "2026-01-01T00:00:00Z"
    assert result.evidence.query["service"] == "api"
    assert result.evidence.raw == result.data


@pytest.mark.asyncio
async def test_duplicate_call_limit_blocks_third_identical_call(monkeypatch):
    calls = 0

    async def fake_get(self, path, params=None):
        nonlocal calls
        calls += 1
        return {
            "data": {"items": []},
            "source": "https://approved.example/api/v1/services",
            "retrieved_at": "2026-01-01T00:00:00Z",
        }

    monkeypatch.setattr(ReferenceConnector, "get", fake_get)
    context = {
        "tool_history": [
            {"tool_name": "get_service_health", "arguments": {}},
            {"tool_name": "get_service_health", "arguments": {}},
        ]
    }
    result = await execute("get_service_health", {}, context)
    assert result.error_code == "duplicate_call_limit"
    assert calls == 0


@pytest.mark.asyncio
async def test_duplicate_detection_normalises_default_arguments():
    context = {
        "tool_history": [
            {"tool_name": "get_pipeline_runs", "arguments": {}},
            {
                "tool_name": "get_pipeline_runs",
                "arguments": {"pipeline_id": "shipment-analytics", "limit": 100},
            },
        ]
    }
    result = await execute("get_pipeline_runs", {}, context)
    assert result.error_code == "duplicate_call_limit"


@pytest.mark.asyncio
async def test_evidence_consistency_marks_unknown_ids():
    result = await execute(
        "verify_evidence_consistency",
        {"evidence_ids": ["ev-known", "ev-missing"], "claim": "A reconciliation issue occurred."},
        {
            "evidence": [
                {
                    "id": "ev-known",
                    "source": "https://approved.example",
                    "retrieved_at": "2026-01-01T00:00:00Z",
                }
            ]
        },
    )
    assert result.status == "ok"
    assert result.data["valid"] is False
    assert result.data["unknown_evidence_ids"] == ["ev-missing"]


@pytest.mark.asyncio
async def test_large_tool_output_is_truncated_after_redaction(monkeypatch):
    async def fake_get(self, path, params=None):
        return {
            "data": {"items": ["secret=never-store " + ("x" * 12_000) for _ in range(4)]},
            "source": "https://approved.example/api/v1/services",
            "retrieved_at": "2026-01-01T00:00:00Z",
        }

    monkeypatch.setattr(ReferenceConnector, "get", fake_get)
    result = await execute("get_service_health", {}, {})
    assert result.status == "ok"
    assert result.data["truncated"] is True
    assert "never-store" not in result.data["sanitised_json_preview"]


@pytest.mark.asyncio
async def test_unavailable_endpoint_is_not_a_successful_observation(monkeypatch):
    import httpx

    async def fake_get(self, path, params=None):
        response = httpx.Response(
            404, request=httpx.Request("GET", "https://approved.example/api/v1/schema/history")
        )
        raise httpx.HTTPStatusError("not found", request=response.request, response=response)

    monkeypatch.setattr(ReferenceConnector, "get", fake_get)
    result = await execute("compare_schema_versions", {}, {})
    assert result.status == "unavailable"
    assert result.evidence is None
