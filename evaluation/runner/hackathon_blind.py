"""Independent blind suite: truth stays in the harness, never in NEDQ requests."""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
SUITE_NAME = os.getenv("NEDQ_BLIND_SUITE", "hackathon-blind")
SUITES = ROOT / "evaluation" / SUITE_NAME
REPORT_SUFFIX = os.getenv("NEDQ_BLIND_REPORT", "hackathon-blind")
REPORT_JSON = ROOT / "evaluation/reports" / f"{REPORT_SUFFIX}.json"
REPORT_MD = ROOT / "evaluation/reports" / f"{REPORT_SUFFIX}.md"
NEDQ_URL = os.getenv("NEDQ_API_URL", "http://127.0.0.1:8000").rstrip("/")
CONTROL_URL = os.getenv("REFERENCE_CONTROL_URL", "http://127.0.0.1:8101").rstrip("/")
CONTROL_TOKEN = os.getenv("REFERENCE_CONTROL_TOKEN", "local-demo-control-token")


async def request(client: httpx.AsyncClient, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    response = await client.request(method, path, **kwargs)
    response.raise_for_status()
    return response.json()


async def poll(client: httpx.AsyncClient, identifier: str) -> dict[str, Any]:
    deadline = time.monotonic() + 90
    terminal = {"completed", "insufficient_evidence", "failed", "cancelled", "provider_unavailable"}
    while time.monotonic() < deadline:
        body = await request(client, "GET", f"/api/v1/investigations/{identifier}")
        if body.get("status") in terminal:
            return body
        await asyncio.sleep(0.2)
    raise TimeoutError(f"Investigation {identifier} did not finish")


def diagnosis_text(investigation: dict[str, Any] | None) -> str:
    diagnosis = (investigation or {}).get("diagnosis") or {}
    parts = [diagnosis.get("root_cause", ""), diagnosis.get("symptom", ""), diagnosis.get("explanation", "")]
    for step in diagnosis.get("causal_chain", []) or []:
        if isinstance(step, dict):
            parts.append(str(step.get("claim", "")))
    return " ".join(str(part) for part in parts).lower()


def mechanism_match(mechanism: str, text: str) -> bool:
    terms = {
        "missing_records": ("missing", "reconciliation"),
        "duplicate_records": ("duplicate", "reconciliation"),
        "incorrect_filter": ("filter", "excluded"),
        "pipeline_failure": ("pipeline", "failed"),
        "delayed_ingestion": ("delayed", "ingestion"),
        "schema_mismatch": ("schema", "shipment_status"),
        "dependency_unavailable": ("dependency", "availability"),
        "stale_analytics": ("stale", "freshness"),
    }
    if mechanism == "healthy" or mechanism == "business_volume":
        negative = ("missing", "duplicate", "failed pipeline", "schema mismatch", "delayed ingestion")
        return not any(term in text for term in negative)
    return all(term in text for term in terms[mechanism])


async def run_scenario(
    scenario: dict[str, Any],
    expected: dict[str, Any],
    nedq: httpx.AsyncClient,
    control: httpx.AsyncClient,
) -> dict[str, Any]:
    await request(control, "POST", "/control/reset", json={"confirm": True})
    if scenario["fault"]:
        await request(control, "POST", "/control/fault", json={
            "name": scenario["fault"], "options": scenario["options"],
        })
    await asyncio.sleep(0.4)

    started = time.monotonic()
    investigation = None
    signal = None
    error = None
    try:
        if scenario["investigation"] == "automatic":
            signals = await request(nedq, "GET", "/api/v1/signals")
            signals = signals if isinstance(signals, list) else []
            if signals:
                signal = signals[0]
                created = await request(nedq, "POST", "/api/v1/investigations", json={"signal_id": signal["id"]})
                investigation = await poll(nedq, created["id"])
        else:
            created = await request(nedq, "POST", "/api/v1/investigations", json={"signal": scenario["signal"]})
            investigation = await poll(nedq, created["id"])
    except Exception as exc:  # noqa: BLE001 - preserve failed runs in the report
        error = f"{type(exc).__name__}: {str(exc)[:240]}"
    latency = time.monotonic() - started

    evidence = ((investigation or {}).get("evidence") or [])
    evidence_ids = {item.get("id") for item in evidence if isinstance(item, dict)}
    diagnosis = (investigation or {}).get("diagnosis") or {}
    refs = list(diagnosis.get("supporting_evidence_ids") or [])
    for step in diagnosis.get("causal_chain", []) or []:
        if isinstance(step, dict):
            refs.extend(step.get("evidence_ids") or [])
    evidence_valid = (
        bool(refs) and all(ref in evidence_ids for ref in refs)
        if bool(expected["incident"])
        else True
    )

    detected = bool(signal)
    if scenario["investigation"] != "automatic" and investigation:
        root = str(diagnosis.get("root_cause", "")).lower()
        detected = "insufficient evidence" not in root
    detection_correct = detected == bool(expected["incident"])

    text = diagnosis_text(investigation)
    root_correct = None
    if bool(expected["incident"]) and detected:
        root_correct = mechanism_match(expected["mechanism"], text)
    elif not bool(expected["incident"]) and not detected:
        root_correct = True

    await request(control, "POST", "/control/reset", json={"confirm": True})
    return {
        "scenario_id": scenario["id"],
        "fault": scenario["fault"],
        "options": scenario["options"],
        "detected": detected,
        "detection_correct": detection_correct,
        "root_cause_correct": root_correct,
        "evidence_valid": evidence_valid,
        "expected_incident": bool(expected["incident"]),
        "latency_seconds": round(latency, 3),
        "tool_calls": (investigation or {}).get("tool_calls", 0),
        "runtime_mode": (investigation or {}).get("mode", "unknown"),
        "investigation_status": (investigation or {}).get("status"),
        "token_usage": (investigation or {}).get("token_usage", {}),
        "error": error,
    }


def ratio(values: list[bool | None]) -> float | None:
    applicable = [value for value in values if value is not None]
    return sum(applicable) / len(applicable) if applicable else None


async def main() -> dict[str, Any]:
    scenarios = json.loads((SUITES / "scenarios.json").read_text(encoding="utf-8"))
    answers = json.loads((SUITES / "answers.json").read_text(encoding="utf-8"))
    results = []
    async with (
        httpx.AsyncClient(base_url=NEDQ_URL, timeout=5) as nedq,
        httpx.AsyncClient(
            base_url=CONTROL_URL,
            timeout=5,
            headers={"X-Control-Token": CONTROL_TOKEN},
        ) as control,
    ):
        health = await request(nedq, "GET", "/api/v1/health")
        for scenario in scenarios:
            results.append(await run_scenario(scenario, answers[scenario["id"]], nedq, control))

    detections = [row["detection_correct"] for row in results]
    roots = [row["root_cause_correct"] for row in results]
    evidence = [row["evidence_valid"] for row in results]
    report = {
        "schema_version": 1,
        "status": "executed",
        "generated_at": datetime.now(UTC).isoformat(),
        "engine_commit": "1c76508",
        "engine_tag": "nedq-engine-frozen-gemini-ready",
        "scenario_count": len(results),
        "runtime_modes": sorted({row["runtime_mode"] for row in results}),
        "metrics": {
            "detection_accuracy": ratio(detections),
            "root_cause_accuracy": ratio(roots),
            "false_positive_count": sum(
                row["detected"] and not row["expected_incident"]
                for row in results
            ),
            "evidence_validity_rate": ratio(evidence),
            "mean_latency_seconds": round(
                sum(row["latency_seconds"] for row in results) / len(results), 3
            ),
            "token_usage": {
                "input_tokens": sum(
                    (row["token_usage"] or {}).get("input") or 0 for row in results
                ),
                "output_tokens": sum(
                    (row["token_usage"] or {}).get("output") or 0 for row in results
                ),
                "requests": sum(
                    (row["token_usage"] or {}).get("requests") or 0 for row in results
                ),
            },
        },
        "limitations": [
            "Finite local synthetic scenarios; no claim of production generalization.",
            "Root-cause correctness is a keyword-mechanism heuristic, not independent expert grading.",
            "Live provider status is reported only for investigations that completed under the configured runtime.",
            f"Health runtime mode: {health.get('mode', 'unknown')}.",
        ],
        "results": results,
    }
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md = [
        "# NEDQ hackathon independent blind evaluation",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Engine: `{report['engine_tag']}` at `{report['engine_commit']}`",
        f"Scenarios: **{report['scenario_count']}**",
        "",
        "| Detection accuracy | Root-cause accuracy | False positives | Evidence validity | Mean latency |",
        "|---:|---:|---:|---:|---:|",
        (
            f"| {report['metrics']['detection_accuracy']:.1%} | "
            f"{report['metrics']['root_cause_accuracy']:.1%} | "
            f"{report['metrics']['false_positive_count']} | "
            f"{report['metrics']['evidence_validity_rate']:.1%} | "
            f"{report['metrics']['mean_latency_seconds']:.3f}s |"
        ),
        "",
        "## Scenario results",
        "",
        "| Scenario | Detected | Detection correct | Root-cause correct | Evidence valid | Latency | Calls | Mode |",
        "|---|---|---|---|---|---:|---:|---|",
    ]
    for row in results:
        md.append(
            f"| {row['scenario_id']} | {row['detected']} | {row['detection_correct']} | "
            f"{row['root_cause_correct']} | {row['evidence_valid']} | "
            f"{row['latency_seconds']}s | {row['tool_calls']} | {row['runtime_mode']} |"
        )
    md.extend([
        "",
        "## Limitations",
        "",
        "- Finite local synthetic scenarios; no production generalization claim.",
        "- Root-cause correctness uses mechanism terms, not expert semantic grading.",
        f"- Health runtime mode: {health.get('mode', 'unknown')}.",
        "- Provider failures are preserved as provider_unavailable; they are not converted to local fallback.",
        "",
    ])
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    asyncio.run(main())
