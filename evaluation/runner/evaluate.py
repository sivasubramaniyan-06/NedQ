"""Small blind smoke evaluator; ground truth is local to this runner and never sent to NEDQ."""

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
SCENARIOS = json.loads((ROOT / "evaluation/scenarios/level1-smoke.json").read_text())
NEDQ_URL = os.getenv("NEDQ_API_URL", "http://127.0.0.1:8000").rstrip("/")
CONTROL_URL = os.getenv("REFERENCE_CONTROL_URL", "http://127.0.0.1:8101").rstrip("/")
CONTROL_TOKEN = os.getenv("REFERENCE_CONTROL_TOKEN", "local-demo-control-token")


async def wait_for_signal(client: httpx.AsyncClient, domain: str, timeout: float = 25) -> dict[str, Any] | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = await client.get("/api/v1/signals")
        response.raise_for_status()
        signal = next((row for row in response.json() if row.get("domain") == domain), None)
        if signal:
            return signal
        await asyncio.sleep(0.5)
    return None


async def wait_for_investigation(client: httpx.AsyncClient, identifier: str, timeout: float = 30) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = await client.get(f"/api/v1/investigations/{identifier}")
        response.raise_for_status()
        body = response.json()
        if body.get("status") in {"completed", "failed", "cancelled"}:
            return body
        await asyncio.sleep(0.25)
    raise TimeoutError(f"Investigation {identifier} did not terminate within the evaluator budget")


async def run_scenario(scenario: dict[str, Any], nedq: httpx.AsyncClient, control: httpx.AsyncClient) -> dict[str, Any]:
    started = time.monotonic()
    control_response = await control.post("/control/fault", json={"name": scenario["fault"]})
    control_response.raise_for_status()
    if scenario["expected_signal_domain"] is None:
        await asyncio.sleep(1)
        response = await nedq.get("/api/v1/signals")
        response.raise_for_status()
        observed = response.json()
        return {"scenario_id": scenario["id"], "expected_incident": False, "observed_incident": bool(observed), "detection_correct": not bool(observed), "investigation_status": None, "evidence_valid": None, "duration_seconds": round(time.monotonic() - started, 3), "tool_calls": 0, "confidence": None, "mode": "local_diagnostic"}

    signal = await wait_for_signal(nedq, scenario["expected_signal_domain"])
    if signal is None:
        return {"scenario_id": scenario["id"], "expected_incident": True, "observed_incident": False, "detection_correct": False, "investigation_status": "not_started", "evidence_valid": False, "duration_seconds": round(time.monotonic() - started, 3), "tool_calls": 0, "confidence": None, "mode": "local_diagnostic"}
    response = await nedq.post("/api/v1/investigations", json={"signal_id": signal["id"]})
    response.raise_for_status()
    investigation = await wait_for_investigation(nedq, response.json()["id"])
    diagnosis = investigation.get("diagnosis") or {}
    known_ids = {item.get("id") for item in investigation.get("evidence", [])}
    support = diagnosis.get("supporting_evidence_ids", [])
    evidence_valid = bool(support) and set(support).issubset(known_ids)
    expected = scenario["expected_cause_keyword"].lower()
    cause_correct = expected in diagnosis.get("root_cause", "").lower()
    return {"scenario_id": scenario["id"], "expected_incident": True, "observed_incident": True, "detection_correct": True, "investigation_status": investigation.get("status"), "cause_correct": cause_correct, "evidence_valid": evidence_valid, "duration_seconds": round(time.monotonic() - started, 3), "tool_calls": investigation.get("tool_calls", 0), "confidence": diagnosis.get("confidence"), "mode": investigation.get("mode", "local_diagnostic")}


async def main() -> None:
    timeout = httpx.Timeout(5)
    async with (
        httpx.AsyncClient(base_url=NEDQ_URL, timeout=timeout) as nedq,
        httpx.AsyncClient(base_url=CONTROL_URL, timeout=timeout, headers={"X-Control-Token": CONTROL_TOKEN}) as control,
    ):
        health = await nedq.get("/api/v1/health")
        health.raise_for_status()
        results: list[dict[str, Any]] = []
        try:
            for scenario in SCENARIOS:
                results.append(await run_scenario(scenario, nedq, control))
        finally:
            reset = await control.post("/control/reset", json={"confirm": True})
            reset.raise_for_status()
    detected = sum(1 for row in results if row.get("detection_correct"))
    diagnosed = [row for row in results if row.get("expected_incident")]
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": health.json().get("mode", "unknown"),
        "sample_count": len(results),
        "incident_case_count": len(diagnosed),
        "detection_accuracy": detected / len(results) if results else None,
        "root_cause_correct_count": sum(bool(row.get("cause_correct")) for row in diagnosed),
        "valid_evidence_count": sum(bool(row.get("evidence_valid")) for row in diagnosed),
        "limitations": ["Three local scenarios only; not a held-out benchmark.", "Rule-based local diagnostic mode; confidence is not calibrated."],
        "results": results,
    }
    output = ROOT / "evaluation/reports/latest.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
