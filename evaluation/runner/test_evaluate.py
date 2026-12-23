from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx

from evaluation.runner.evaluate import (
    execute_scenario,
    load_suite,
    render_markdown,
    score_investigation,
    summarize_results,
)

ROOT = Path(__file__).resolve().parents[2]


def test_training_and_heldout_suites_are_distinguished_and_unique() -> None:
    training = load_suite(ROOT / "evaluation/scenarios/level1-core.json", "training")
    held_out = load_suite(ROOT / "evaluation/held-out/level1-parameter-variation.json", "held_out")

    assert len(training) >= 10
    assert len(held_out) >= 3
    assert all(row["split"] == "training" for row in training)
    assert all(row["split"] == "held_out" for row in held_out)
    assert not {row["id"] for row in training} & {row["id"] for row in held_out}


def test_citations_must_reference_returned_records_and_expected_tools() -> None:
    scenario = {
        "expected_incident": True,
        "investigation": "automatic",
        "expected_domains": ["pipeline"],
        "expected_evidence_tools": ["get_pipeline_status", "get_pipeline_errors"],
        "expected_uncertainty": False,
    }
    investigation = {
        "status": "completed",
        "mode": "live_ai",
        "signal_detected": True,
        "signal_domain": "pipeline",
        "evidence": [
            {"id": "e1", "tool": "get_pipeline_status", "kind": "pipeline_status", "source": "configured reference API"}
        ],
        "diagnosis": {
            "root_cause": "Pipeline worker failed.",
            "confidence_band": "medium",
            "supporting_evidence_ids": ["e1", "missing-id"],
            "causal_chain": [],
        },
    }

    score = score_investigation(scenario, investigation)
    assert score["evidence"]["citation_valid"] is False
    assert score["evidence"]["unknown_reference_ids"] == ["missing-id"]
    assert score["evidence"]["supporting_tools"] == ["get_pipeline_status"]
    assert score["evidence"]["missing_expected_tools"] == ["get_pipeline_errors"]
    assert score["detection"]["domain_match"] is True
    assert score["mode_category"] == "live_ai"


def test_unavailable_telemetry_requires_an_observed_tool_failure_and_uncertainty() -> None:
    scenario = {
        "expected_incident": "indeterminate",
        "investigation": "manual",
        "expected_domains": [],
        "expected_evidence_tools": ["read_application_logs"],
        "expected_uncertainty": True,
        "expect_unavailable_tool": "read_application_logs",
    }
    investigation = {
        "status": "completed",
        "mode": "local_diagnostic",
        "tool_calls": 4,
        "tool_history": [{"tool_name": "read_application_logs", "status": "unavailable", "error": "HTTP 503"}],
        "evidence": [],
        "diagnosis": {
            "root_cause": "Insufficient evidence to establish a root cause.",
            "confidence_band": "insufficient_evidence",
            "supporting_evidence_ids": [],
            "missing_information": ["Application logs were unavailable."],
        },
    }

    score = score_investigation(scenario, investigation)
    assert score["detection"]["correct"] is None
    assert score["uncertainty"]["unavailable_tool_status"] == "observed_failure"
    assert score["uncertainty"]["appropriate"] is True
    assert score["mode_category"] == "local_diagnostic"


def test_report_summarizes_by_suite_and_runtime_mode() -> None:
    row: dict[str, Any] = {
        "split": "held_out",
        "mode_category": "test_double",
        "duration_seconds": 2.0,
        "tool_calls": 3,
        "investigation_status": "completed",
        "detection": {"correct": True, "domain_match": True, "supporting_domain_match": None},
        "evidence": {"citation_valid": True, "source_well_formed": True, "expected_tool_coverage": 0.5},
        "uncertainty": {"appropriate": None},
    }
    summary = summarize_results([row])
    assert summary["by_split"]["held_out"]["sample_count"] == 1
    assert summary["by_runtime_mode"]["test_double"]["runtime_mode_counts"] == {"test_double": 1}
    assert summary["by_split"]["held_out"]["incident_detection_accuracy"] == 1.0

    md = render_markdown({"run_count": 0, "results": []})
    assert "No evaluation scenarios have been executed" in md
    assert "—" not in md


def test_controller_fault_truth_is_not_sent_to_nedq_api() -> None:
    observed_nedq_payloads: list[dict[str, Any]] = []

    def control_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/control/reset":
            return httpx.Response(200, json={"reset": True})
        if request.url.path == "/control/fault":
            assert json.loads(request.content)["name"] == "failed_pipeline"
            return httpx.Response(200, json={"accepted": True, "selected_fault": "failed_pipeline"})
        raise AssertionError(request.url.path)

    def nedq_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/api/v1/signals":
            return httpx.Response(200, json=[{"id": "sig-1", "domain": "pipeline"}])
        if request.method == "POST" and request.url.path == "/api/v1/investigations":
            payload = json.loads(request.content)
            observed_nedq_payloads.append(payload)
            return httpx.Response(202, json={"id": "inv-test"})
        if request.method == "GET" and request.url.path == "/api/v1/investigations/inv-test":
            return httpx.Response(
                200,
                json={
                    "id": "inv-test",
                    "status": "completed",
                    "mode": "test_double",
                    "tool_calls": 1,
                    "evidence": [{"id": "ev-1", "tool": "get_pipeline_status", "kind": "pipeline_status", "source": "configured reference API"}],
                    "diagnosis": {"root_cause": "Pipeline status failed", "supporting_evidence_ids": ["ev-1"]},
                },
            )
        raise AssertionError((request.method, request.url.path))

    async def run_case() -> dict[str, Any]:
        async with (
            httpx.AsyncClient(base_url="http://nedq.test", transport=httpx.MockTransport(nedq_handler)) as nedq,
            httpx.AsyncClient(base_url="http://control.test", transport=httpx.MockTransport(control_handler)) as control,
        ):
            return await execute_scenario(
                {
                    "id": "pipeline-case",
                    "split": "training",
                    "fault": "failed_pipeline",
                    "options": {},
                    "expected_incident": True,
                    "investigation": "automatic",
                    "expected_domains": ["pipeline"],
                    "expected_evidence_tools": ["get_pipeline_status"],
                    "expected_uncertainty": False,
                },
                nedq,
                control,
                quiet_window=0,
            )

    result = asyncio.run(run_case())
    assert result["mode_category"] == "test_double"
    assert result["detection"]["correct"] is True
    assert observed_nedq_payloads == [{"signal_id": "sig-1"}]
    assert "POST" in result["controller_http_methods"]
    assert result["read_only_http_methods"]["observed_for_reference_telemetry"] is None
