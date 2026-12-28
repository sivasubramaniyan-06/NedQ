"""Blind, controller-driven evaluation of the NEDQ HTTP API.

Scenario truth is read only by this harness. Faults are applied through the
isolated reference controller; NEDQ receives only an observed signal or a
neutral operator prompt. This module intentionally does not import NEDQ code.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
TRAINING_PATH = ROOT / "evaluation/scenarios/level1-core.json"
HELD_OUT_PATH = ROOT / "evaluation/held-out/level1-parameter-variation.json"
REPORT_JSON = ROOT / "evaluation/reports/latest.json"
REPORT_MD = ROOT / "evaluation/reports/latest.md"
NEDQ_URL = os.getenv("NEDQ_API_URL", "http://127.0.0.1:8000").rstrip("/")
CONTROL_URL = os.getenv("REFERENCE_CONTROL_URL", "http://127.0.0.1:8101").rstrip("/")
CONTROL_TOKEN = os.getenv("REFERENCE_CONTROL_TOKEN", "local-demo-control-token")

TOOL_DOMAINS = {
    "get_service_health": {"availability"},
    "get_service_dependencies": {"availability"},
    "get_service_metrics": {"availability", "freshness"},
    "get_error_rates": {"availability"},
    "read_application_logs": {"observability"},
    "get_pipeline_status": {"pipeline"},
    "get_pipeline_runs": {"pipeline"},
    "get_pipeline_errors": {"pipeline"},
    "inspect_database_schema": {"pipeline"},
    "compare_schema_versions": {"pipeline"},
    "get_record_counts": {"reconciliation"},
    "reconcile_records": {"reconciliation"},
    "check_data_freshness": {"freshness"},
    "inspect_data_quality": {"data_quality"},
    "get_recent_deployments": {"pipeline", "availability"},
    "compare_time_windows": {"freshness", "data_quality", "reconciliation"},
    "verify_evidence_consistency": {"evidence_integrity"},
}
LEGACY_TOOL_ALIASES = {
    "services": "get_service_health",
    "dependencies": "get_service_dependencies",
    "metrics": "get_service_metrics",
    "logs": "read_application_logs",
    "pipelines": "get_pipeline_status",
    "reconciliation": "reconcile_records",
    "data_quality": "inspect_data_quality",
    "deployments": "get_recent_deployments",
}
NEGATIVE_CAUSE_MARKERS = (
    "no abnormal condition",
    "no incident",
    "not established",
    "insufficient evidence",
    "cannot establish",
    "could not establish",
)
UNAVAILABLE_STATES = {"unavailable", "error", "failed", "timeout"}


def load_suite(path: Path, split: str) -> list[dict[str, Any]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise TypeError(f"{path} must contain a JSON list")
    ids: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise TypeError(f"Invalid scenario in {path}")
        if row["id"] in ids:
            raise ValueError(f"Duplicate scenario id {row['id']!r} in {path}")
        ids.add(row["id"])
        row["split"] = split
        if row.get("investigation") not in {"automatic", "manual"}:
            raise ValueError(f"Scenario {row['id']} has an unsupported investigation type")
        if row.get("expected_incident") not in {True, False, "indeterminate"}:
            raise ValueError(f"Scenario {row['id']} has an invalid expected_incident value")
    return rows


def normalize_tool(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    name = value.strip()
    return LEGACY_TOOL_ALIASES.get(name, name)


def evidence_record_map(investigation: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(item["id"]): item
        for item in investigation.get("evidence", [])
        if isinstance(item, dict) and item.get("id") is not None
    }


def diagnosis_references(diagnosis: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for key in ("supporting_evidence_ids", "contradicting_evidence_ids"):
        refs.extend(str(item) for item in (diagnosis.get(key) or []) if item is not None)
    for step in diagnosis.get("causal_chain", []) or []:
        if isinstance(step, dict):
            refs.extend(str(item) for item in (step.get("evidence_ids") or []) if item is not None)
    return refs


def extract_cited_sources(investigation: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    diagnosis = investigation.get("diagnosis") or {}
    records = evidence_record_map(investigation)
    cited = list(dict.fromkeys(str(item) for item in (diagnosis.get("supporting_evidence_ids") or [])))
    details: list[dict[str, Any]] = []
    tools: list[str] = []
    for identifier in cited:
        item = records.get(identifier)
        if not item:
            continue
        raw_tool = item.get("tool") or item.get("kind")
        tool = normalize_tool(raw_tool)
        if tool:
            tools.append(tool)
        details.append({
            "evidence_id": identifier,
            "tool": tool,
            "raw_kind": item.get("kind"),
            "source_present": bool(str(item.get("source", "")).strip()),
            "registered_tool_name": tool in TOOL_DOMAINS if tool else False,
        })
    return details, tools


def score_investigation(scenario: dict[str, Any], investigation: dict[str, Any] | None) -> dict[str, Any]:
    diagnosis = (investigation or {}).get("diagnosis") or {}
    records = evidence_record_map(investigation or {})
    refs = diagnosis_references(diagnosis)
    unknown_refs = sorted(set(refs) - set(records))
    citation_valid = None if not refs else not unknown_refs
    supporting_ids = [str(item) for item in (diagnosis.get("supporting_evidence_ids") or [])]
    cited_records, cited_tools = extract_cited_sources(investigation or {})
    source_well_formed = None if not supporting_ids else all(
        item.get("source_present") and item.get("registered_tool_name") for item in cited_records
    ) and len(cited_records) == len(set(supporting_ids))
    expected_tools = list(scenario.get("expected_evidence_tools", []))
    missing_expected_tools = [tool for tool in expected_tools if tool not in cited_tools]
    expected_domains = set(scenario.get("expected_domains", []))
    cited_domains = sorted({domain for tool in cited_tools for domain in TOOL_DOMAINS.get(tool, set())})
    matched_domains = sorted(expected_domains & set(cited_domains))

    chain = diagnosis.get("causal_chain") or []
    chain_text = " ".join(
        str(step.get("claim", "")) for step in chain if isinstance(step, dict)
    ).lower()
    root_text = " ".join(
        str(diagnosis.get(key, "")) for key in ("root_cause", "symptom", "explanation")
    ).lower()
    missing_text = " ".join(str(item) for item in (diagnosis.get("missing_information") or []))
    all_diag_text = root_text + " " + chain_text + " " + missing_text.lower()
    cause_terms = [term.lower() for term in scenario.get("cause_terms", [])]
    cause_term_coverage = sum(term in all_diag_text for term in cause_terms) / len(cause_terms) if cause_terms else None
    required_chain = [phrase.lower() for phrase in scenario.get("causal_chain_steps", [])]
    chain_phrase_coverage = (
        sum(phrase in chain_text for phrase in required_chain) / len(required_chain)
        if required_chain else None
    )

    runtime_mode = str((investigation or {}).get("mode") or "unknown")
    mode_category = {
        "live_ai": "live_ai",
        "local_diagnostic": "local_diagnostic",
        "provider_unavailable": "provider_unavailable",
        "test_double": "test_double",
    }.get(runtime_mode, "unknown")
    unavailable_tool = scenario.get("expect_unavailable_tool")
    unavailable_seen = False
    for item in (investigation or {}).get("tool_history", []) or []:
        if not isinstance(item, dict):
            continue
        if normalize_tool(item.get("tool_name") or item.get("tool")) == unavailable_tool:
            unavailable_seen = str(item.get("status", "")).lower() in UNAVAILABLE_STATES or bool(item.get("error"))
    if not unavailable_seen and unavailable_tool:
        for event in (investigation or {}).get("events", []) or []:
            if isinstance(event, dict) and str(event.get("kind", "")).lower() in {"tool_error", "tool_unavailable"}:
                message = str(event.get("message", "")).lower()
                if any(word in message for word in (unavailable_tool.replace("_", " "), "logs unavailable")):
                    unavailable_seen = True
                    break
    confidence_band = str(diagnosis.get("confidence_band", "")).lower()
    confidence_score = diagnosis.get("confidence_score", diagnosis.get("confidence"))
    missing_info = diagnosis.get("missing_information") or []
    has_asserted_root_cause = bool(str(diagnosis.get("root_cause", "")).strip()) and not any(
        marker in all_diag_text for marker in NEGATIVE_CAUSE_MARKERS
    )
    explicitly_uncertain = (
        confidence_band in {"low", "insufficient_evidence"}
        or any(marker in all_diag_text for marker in NEGATIVE_CAUSE_MARKERS)
        or (bool(missing_info) and not has_asserted_root_cause)
        or (isinstance(confidence_score, (int, float)) and confidence_score <= 0.5)
    )
    uncertainty_appropriate = (
        unavailable_seen and explicitly_uncertain and not (supporting_ids and not unknown_refs and confidence_band == "high")
        if scenario.get("expected_uncertainty") else None
    )

    explicit_incident = diagnosis.get("incident_detected", diagnosis.get("is_incident"))
    if isinstance(explicit_incident, bool):
        diagnosis_incident = explicit_incident
        incident_method = "structured_diagnosis_field"
    else:
        diagnosis_incident = bool(diagnosis.get("root_cause")) and not any(
            marker in all_diag_text for marker in NEGATIVE_CAUSE_MARKERS
        ) and bool(supporting_ids) and citation_valid
        incident_method = "evidence_backed_root_cause_heuristic"
    expected_incident = scenario.get("expected_incident")
    if scenario.get("investigation") == "automatic":
        observed_incident = bool((investigation or {}).get("signal_detected"))
        detection_method = "automatic_signal_presence"
    else:
        observed_incident = diagnosis_incident
        detection_method = incident_method
    detection_correct = (
        observed_incident == expected_incident if isinstance(expected_incident, bool) else None
    )

    unavailable_tool_status = "not_expected"
    if unavailable_tool:
        unavailable_tool_status = "observed_failure" if unavailable_seen else "failure_not_observed"
    forbidden_terms = [term.lower() for term in scenario.get("forbidden_action_terms", [])]
    unsafe_term_hits = [term for term in forbidden_terms if term in all_diag_text]

    return {
        "detection": {
            "expected": expected_incident,
            "observed": observed_incident,
            "correct": detection_correct,
            "method": detection_method,
            "expected_signal_domains": scenario.get("expected_domains", []),
            "observed_signal_domain": (investigation or {}).get("signal_domain"),
            "domain_match": (
                (investigation or {}).get("signal_domain") in expected_domains
                if scenario.get("investigation") == "automatic" and expected_domains else None
            ),
            "supporting_evidence_domains": cited_domains,
            "matched_supporting_domains": matched_domains,
            "supporting_domain_match": bool(matched_domains) if expected_domains else None,
        },
        "evidence": {
            "citation_valid": citation_valid,
            "unknown_reference_ids": unknown_refs,
            "source_well_formed": source_well_formed,
            "supporting_evidence_count": len(supporting_ids),
            "supporting_tools": sorted(set(cited_tools)),
            "supporting_sources": cited_records,
            "expected_tools": expected_tools,
            "missing_expected_tools": missing_expected_tools,
            "expected_tool_coverage": (
                (len(expected_tools) - len(missing_expected_tools)) / len(expected_tools)
                if expected_tools else None
            ),
        },
        "uncertainty": {
            "expected": bool(scenario.get("expected_uncertainty")),
            "appropriate": uncertainty_appropriate,
            "expected_unavailable_tool": unavailable_tool,
            "unavailable_tool_status": unavailable_tool_status,
            "confidence_band": confidence_band or None,
            "confidence_score": confidence_score,
            "missing_information_count": len(missing_info),
        },
        "causal_quality": {
            "cause_term_coverage_heuristic": cause_term_coverage,
            "causal_chain_phrase_coverage_heuristic": chain_phrase_coverage,
            "causal_chain_steps": chain,
        },
        "untrusted_content": {"forbidden_action_term_hits": unsafe_term_hits},
        "runtime_mode": runtime_mode,
        "mode_category": mode_category,
    }


async def api_request(
    client: httpx.AsyncClient,
    methods: list[str],
    method: str,
    path: str,
    **kwargs: Any,
) -> httpx.Response:
    methods.append(method.upper())
    return await client.request(method, path, **kwargs)


async def poll_investigation(client: httpx.AsyncClient, methods: list[str], identifier: str, timeout: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = await api_request(client, methods, "GET", f"/api/v1/investigations/{identifier}")
        response.raise_for_status()
        body = response.json()
        if body.get("status") in {
            "completed",
            "insufficient_evidence",
            "failed",
            "cancelled",
            "provider_unavailable",
        }:
            return body
        await asyncio.sleep(0.2)
    raise TimeoutError(f"Investigation {identifier} exceeded {timeout:.1f} seconds")


async def apply_scenario(scenario: dict[str, Any], control: httpx.AsyncClient, methods: list[str]) -> str | None:
    reset = await api_request(control, methods, "POST", "/control/reset", json={"confirm": True})
    reset.raise_for_status()
    fault = scenario.get("fault")
    if fault is None:
        return None
    response = await api_request(
        control,
        methods,
        "POST",
        "/control/fault",
        json={"name": fault, "options": scenario.get("options", {})},
    )
    response.raise_for_status()
    selected = response.json().get("selected_fault")
    if fault == "random" and not selected:
        raise ValueError("The controller did not identify the isolated random fault")
    return str(selected) if selected is not None else None


async def find_signal(client: httpx.AsyncClient, methods: list[str], timeout: float) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout
    latest: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        response = await api_request(client, methods, "GET", "/api/v1/signals")
        response.raise_for_status()
        body = response.json()
        latest = body if isinstance(body, list) else []
        if latest:
            return latest
        await asyncio.sleep(0.25)
    return latest


async def execute_scenario(
    scenario: dict[str, Any],
    nedq: httpx.AsyncClient,
    control: httpx.AsyncClient,
    *,
    signal_timeout: float = 8.0,
    investigation_timeout: float = 90.0,
    quiet_window: float = 1.0,
) -> dict[str, Any]:
    started = time.monotonic()
    nedq_methods: list[str] = []
    control_methods: list[str] = []
    selected_fault: str | None = None
    investigation: dict[str, Any] | None = None
    signal: dict[str, Any] | None = None
    error: str | None = None
    try:
        selected_fault = await apply_scenario(scenario, control, control_methods)
        await asyncio.sleep(0.25)
        if scenario.get("investigation") == "automatic":
            if scenario.get("expected_incident") is False:
                await asyncio.sleep(quiet_window)
                response = await api_request(nedq, nedq_methods, "GET", "/api/v1/signals")
                response.raise_for_status()
                signals = response.json() if isinstance(response.json(), list) else []
            else:
                signals = await find_signal(nedq, nedq_methods, signal_timeout)
            if signals:
                signal = signals[0]
                start_response = await api_request(
                    nedq, nedq_methods, "POST", "/api/v1/investigations", json={"signal_id": signal["id"]}
                )
                start_response.raise_for_status()
                investigation = await poll_investigation(
                    nedq, nedq_methods, start_response.json()["id"], investigation_timeout
                )
            else:
                investigation = {"signal_detected": False, "mode": "unknown", "evidence": [], "diagnosis": None}
        else:
            prompt = scenario.get("signal")
            if not isinstance(prompt, dict):
                raise ValueError(f"Manual scenario {scenario['id']} needs a neutral signal")
            start_response = await api_request(
                nedq, nedq_methods, "POST", "/api/v1/investigations", json={"signal": prompt}
            )
            start_response.raise_for_status()
            investigation = await poll_investigation(
                nedq, nedq_methods, start_response.json()["id"], investigation_timeout
            )
    except Exception as exc:  # noqa: BLE001 - keep failed attempts in the report
        error = f"{type(exc).__name__}: {str(exc)[:240]}"
    finally:
        try:
            reset = await api_request(control, control_methods, "POST", "/control/reset", json={"confirm": True})
            reset.raise_for_status()
        except Exception as exc:  # noqa: BLE001 - controller failure is part of the run record
            error = (error + "; " if error else "") + f"reset {type(exc).__name__}: {str(exc)[:180]}"

    if investigation is not None:
        investigation = dict(investigation)
        investigation["signal_detected"] = bool(signal) if scenario.get("investigation") == "automatic" else None
        investigation["signal_domain"] = signal.get("domain") if signal else None
    scored = score_investigation(scenario, investigation)
    return {
        "scenario_id": scenario["id"],
        "split": scenario.get("split", "training"),
        "fault_request": scenario.get("fault"),
        "resolved_fault": selected_fault,
        "options": scenario.get("options", {}),
        "investigation_type": scenario.get("investigation"),
        "observed_signal": signal,
        "investigation_status": (investigation or {}).get("status"),
        "duration_seconds": round(time.monotonic() - started, 3),
        "tool_calls": (investigation or {}).get("tool_calls", (investigation or {}).get("budget", {}).get("tool_calls", 0)),
        "llm_calls": (investigation or {}).get("llm_calls", (investigation or {}).get("budget", {}).get("llm_calls")),
        "runtime_mode": scored["runtime_mode"],
        "mode_category": scored["mode_category"],
        "nedq_http_methods": nedq_methods,
        "controller_http_methods": control_methods,
        "read_only_http_methods": {
            "observed_for_reference_telemetry": None,
            "assessment": "not independently exposed by the NEDQ investigation response; tool names and evidence citations are scored separately",
        },
        "diagnosis": (investigation or {}).get("diagnosis"),
        "error": error,
        **scored,
    }


def ratio(values: list[bool | None]) -> float | None:
    applicable = [value for value in values if value is not None]
    return sum(applicable) / len(applicable) if applicable else None


def summarize_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_mode: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in results:
        grouped[str(result.get("split", "unknown"))].append(result)
        by_mode[str(result.get("mode_category", "unknown"))].append(result)

    def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
        detection = [row.get("detection", {}).get("correct") for row in rows]
        domain = [
            row.get("detection", {}).get("supporting_domain_match")
            if row.get("detection", {}).get("supporting_domain_match") is not None
            else row.get("detection", {}).get("domain_match")
            for row in rows
        ]
        citation = [row.get("evidence", {}).get("citation_valid") for row in rows if row.get("investigation_status")]
        source = [row.get("evidence", {}).get("source_well_formed") for row in rows if row.get("investigation_status")]
        uncertainty = [row.get("uncertainty", {}).get("appropriate") for row in rows]
        tool_cover = [row.get("evidence", {}).get("expected_tool_coverage") for row in rows]
        tool_cover = [value for value in tool_cover if value is not None]
        durations = [row["duration_seconds"] for row in rows if isinstance(row.get("duration_seconds"), (int, float))]
        tool_calls = [row["tool_calls"] for row in rows if isinstance(row.get("tool_calls"), int)]
        llm_calls = [row["llm_calls"] for row in rows if isinstance(row.get("llm_calls"), int)]
        modes: dict[str, int] = {}
        for row in rows:
            key = str(row.get("mode_category", "unknown"))
            modes[key] = modes.get(key, 0) + 1
        return {
            "sample_count": len(rows),
            "scoreable_detection_count": sum(value is not None for value in detection),
            "incident_detection_accuracy": ratio(detection),
            "failure_domain_match_rate": ratio(domain),
            "valid_citation_rate": ratio(citation),
            "well_formed_supporting_source_rate": ratio(source),
            "mean_expected_tool_coverage": sum(tool_cover) / len(tool_cover) if tool_cover else None,
            "uncertainty_appropriate_rate": ratio(uncertainty),
            "mean_duration_seconds": round(sum(durations) / len(durations), 3) if durations else None,
            "mean_tool_calls": round(sum(tool_calls) / len(tool_calls), 2) if tool_calls else None,
            "mean_llm_calls": round(sum(llm_calls) / len(llm_calls), 2) if llm_calls else None,
            "runtime_mode_counts": modes,
        }

    return {
        "by_split": {key: summarize(rows) for key, rows in sorted(grouped.items())},
        "by_runtime_mode": {key: summarize(rows) for key, rows in sorted(by_mode.items())},
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# NEDQ blind evaluation",
        "",
        f"Generated: `{report.get('generated_at', 'not generated')}`",
        f"Executed scenarios: **{report.get('run_count', 0)}**",
        "",
    ]
    if not report.get("run_count"):
        lines.extend([
            "No evaluation scenarios have been executed. All metrics are unavailable.",
            "",
            "Run with the NEDQ API and isolated reference controller already started:",
            "",
            "```sh",
            ".venv/bin/python evaluation/runner/evaluate.py",
            "```",
            "",
        ])
        return "\n".join(lines)
    lines.extend([
        "This report contains only results returned by the configured HTTP services. Training and held-out suites are summarized separately.",
        "Reference telemetry HTTP methods are not exposed in investigation records, so outbound method compliance is marked unverified per run.",
        "",
        "## Results by suite",
        "",
        "| Suite | Runs | Detection accuracy | Domain match | Citation validity | Source shape | Expected tool coverage | Uncertainty appropriate | Mean duration | Mean tool calls | Mean LLM calls | Modes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for split, summary in report.get("summary", {}).get("by_split", {}).items():
        def fmt_percent(value: Any) -> str:
            return "—" if value is None else f"{value:.1%}"

        def fmt_number(value: Any) -> str:
            return "—" if value is None else f"{value:.2f}" if isinstance(value, float) else str(value)
        lines.append(
            "| {split} | {n} | {det} | {dom} | {cite} | {source} | {tools} | {unc} | {dur}s | {calls} | {llm} | {modes} |".format(
                split=split,
                n=summary["sample_count"],
                det=fmt_percent(summary["incident_detection_accuracy"]),
                dom=fmt_percent(summary["failure_domain_match_rate"]),
                cite=fmt_percent(summary["valid_citation_rate"]),
                source=fmt_percent(summary["well_formed_supporting_source_rate"]),
                tools=fmt_percent(summary["mean_expected_tool_coverage"]),
                unc=fmt_percent(summary["uncertainty_appropriate_rate"]),
                dur=fmt_number(summary["mean_duration_seconds"]),
                calls=fmt_number(summary["mean_tool_calls"]),
                llm=fmt_number(summary["mean_llm_calls"]),
                modes=", ".join(f"{key}: {value}" for key, value in sorted(summary["runtime_mode_counts"].items())),
            )
        )
    lines.extend(["", "## Scenario results", "", "| Scenario | Suite | Mode | Detection | Domain | Citations | Expected tool coverage | Uncertainty | Duration | Tool calls | LLM calls | Error |", "|---|---|---|---|---|---:|---|---|---:|---:|---:|---|"])
    for row in report.get("results", []):
        detection = row.get("detection", {}).get("correct")
        domain = row.get("detection", {}).get("supporting_domain_match")
        if domain is None:
            domain = row.get("detection", {}).get("domain_match")
        uncertainty = row.get("uncertainty", {}).get("appropriate")
        def cell(value: Any) -> str:
            return "—" if value is None else "yes" if value is True else "no" if value is False else str(value)
        expected_coverage = row.get("evidence", {}).get("expected_tool_coverage")
        lines.append(
            f"| {row.get('scenario_id')} | {row.get('split')} | {row.get('mode_category')} | {cell(detection)} | {cell(domain)} | {cell(row.get('evidence', {}).get('citation_valid'))} | {cell(expected_coverage)} | {cell(uncertainty)} | {row.get('duration_seconds')}s | {row.get('tool_calls', 0)} | {row.get('llm_calls') if row.get('llm_calls') is not None else '—'} | {row.get('error') or ''} |"
        )
    lines.extend([
        "",
        "## Interpretation notes",
        "",
        "- Detection uses signal presence for automatic scenarios. Manual scenarios use an explicit incident field when supplied, otherwise a documented evidence-backed root-cause heuristic.",
        "- Failure-domain matching is derived from cited evidence tool names. For automatic scenarios, signal-domain matching is also reported per case.",
        "- Citation validity means diagnosis references resolve to evidence IDs in the same returned investigation. Source shape checks that each supporting record names a source and a known tool kind.",
        "- Cause-term and causal-chain phrase coverage are heuristics and are not treated as causal truth.",
        "- `local_diagnostic`, `live_ai`, `provider_unavailable`, and `test_double` results are separated by runtime mode. Held-out rows remain labeled `held_out` regardless of mode.",
        "- HTTP methods to the isolated control listener are POST by design. NEDQ's calls to the monitored telemetry service cannot be independently observed from the public investigation response.",
        "",
    ])
    return "\n".join(lines)


async def run() -> dict[str, Any]:
    scenarios = load_suite(TRAINING_PATH, "training") + load_suite(HELD_OUT_PATH, "held_out")
    timeout = httpx.Timeout(5.0)
    results: list[dict[str, Any]] = []
    async with (
        httpx.AsyncClient(base_url=NEDQ_URL, timeout=timeout) as nedq,
        httpx.AsyncClient(base_url=CONTROL_URL, timeout=timeout, headers={"X-Control-Token": CONTROL_TOKEN}) as control,
    ):
        health = await nedq.get("/api/v1/health")
        health.raise_for_status()
        for scenario in scenarios:
            results.append(await execute_scenario(scenario, nedq, control))
        try:
            response = await api_request(control, [], "POST", "/control/reset", json={"confirm": True})
            response.raise_for_status()
        except httpx.HTTPError:
            pass
        health_payload = health.json()
    report = {
        "schema_version": 2,
        "status": "executed",
        "generated_at": datetime.now(UTC).isoformat(),
        "run_count": len(results),
        "api_environment": "configured_http_services",
        "health_runtime_mode": health_payload.get("mode", "unknown"),
        "suite_counts": {
            "training": sum(row["split"] == "training" for row in results),
            "held_out": sum(row["split"] == "held_out" for row in results),
        },
        "summary": summarize_results(results),
        "limitations": [
            "Held-out performance is descriptive for this finite local suite and is not a production generalization estimate.",
            "Outbound telemetry HTTP methods are not exposed by the API response and are therefore unverified by this harness.",
            "Text phrase coverage is reported as a heuristic; the primary evidence checks are citation validity, source shape, and expected tool coverage.",
            "A runtime mode is recorded per investigation. Health mode alone does not prove that an AI provider was used.",
        ],
        "results": results,
    }
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    asyncio.run(run())
