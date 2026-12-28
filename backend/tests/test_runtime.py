from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.config import settings
from app.runtime import ACTIVE, CANCEL_EVENTS, TASKS, start
from app.tools import registry


@pytest.mark.asyncio
async def test_runtime_persists_evidence_linked_local_investigation(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "runtime.sqlite3"))
    monkeypatch.setattr(settings, "llm_provider", "local_diagnostic")
    monkeypatch.setattr(settings, "max_tool_calls", 12)
    monkeypatch.setattr(settings, "max_llm_calls", 10)
    ACTIVE.clear()
    CANCEL_EVENTS.clear()
    TASKS.clear()

    async def fake_get(self, path, params=None):
        del self, params
        if path == "/api/v1/health":
            return {
                "data": {
                    "capabilities": [
                        "service_health",
                        "service_dependencies",
                        "service_metrics",
                        "application_logs",
                        "pipeline_status",
                        "pipeline_runs",
                        "pipeline_errors",
                        "database_schema",
                        "schema_history",
                        "record_reconciliation",
                        "data_quality",
                        "deployments",
                        "analytics_summary",
                    ]
                }
            }
        raise AssertionError(f"Unexpected direct connector call: {path}")

    async def fake_execute(name: str, arguments: dict[str, Any], context: dict[str, Any]):
        assert context["read_only"] is True
        assert "target.read" in context["permissions"]
        assert "capabilities" in context
        data: dict[str, Any] = {"items": []}
        if name == "get_service_health":
            data = {"items": [{"id": "analytics-pipeline", "status": "failed"}]}
        elif name == "get_service_dependencies":
            data = {"items": [{"source": "analytics-pipeline", "target": "postgres"}]}
        elif name == "get_pipeline_status":
            data = {"items": [{"id": "shipment-analytics", "status": "failed"}]}
        elif name == "get_pipeline_errors":
            data = {"items": [{"error": "Worker could not publish aggregate."}]}
        evidence = registry.ToolEvidence(
            id=f"ev-{name}",
            source="reference://test",
            tool=name,
            kind=name,
            retrieved_at="2026-12-23T00:00:00Z",
            summary=f"Read-only {name} observation.",
            raw=data,
        )
        return registry.ToolResult(
            tool_name=name, status="ok", data=data, evidence=evidence, duration_ms=1
        )

    monkeypatch.setattr("app.runtime.ReferenceConnector.get", fake_get)
    monkeypatch.setattr("app.runtime.tool_registry.execute", fake_execute)

    created = await start(
        {
            "id": "sig-pipeline-analytics-pipeline",
            "service": "analytics-pipeline",
            "domain": "pipeline",
            "severity": "high",
            "summary": "Shipment analytics pipeline reports failed status.",
            "observed_at": "2026-12-23T00:00:00Z",
        }
    )
    for _ in range(100):
        if created["status"] not in {"queued", "investigating"}:
            break
        await asyncio.sleep(0.01)

    assert created["status"] in {"completed", "insufficient_evidence"}
    assert created["mode"] == "local_diagnostic"
    assert created["tool_calls"] >= 3
    assert created["llm_calls"] == 0
    assert created["evidence"]
    assert created["diagnosis"] is not None
    assert set(created["diagnosis"]["supporting_evidence_ids"]).issubset(
        {item["id"] for item in created["evidence"]}
    )
