import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx

from app.config import settings
from app.connectors.reference import ReferenceConnector, redact
from app.storage import get_investigation, list_investigations, save_investigation

ACTIVE: dict[str, dict[str, Any]] = {}
LOCKS: dict[str, asyncio.Lock] = {}


def now() -> str:
    return datetime.now(UTC).isoformat()


def event(inv: dict[str, Any], kind: str, message: str, evidence_id: str | None = None) -> None:
    inv["events"].append(
        {
            "id": str(uuid.uuid4()),
            "kind": kind,
            "message": message,
            "created_at": now(),
            "evidence_id": evidence_id,
        }
    )
    save_investigation(inv)


def evidence(
    inv: dict[str, Any], source: str, kind: str, summary: str, payload: Any
) -> dict[str, Any]:
    serial = json.dumps(payload, sort_keys=True, default=str)
    identifier = "ev-" + hashlib.sha256((source + serial).encode()).hexdigest()[:12]
    item = {
        "id": identifier,
        "source": source,
        "kind": kind,
        "summary": summary[:500],
        "retrieved_at": now(),
        "supports": [],
        "raw": redact(payload),
    }
    if not any(x["id"] == identifier for x in inv["evidence"]):
        inv["evidence"].append(item)
    return item


async def run_investigation(inv: dict[str, Any]) -> None:
    lock = LOCKS.setdefault(inv["id"], asyncio.Lock())
    async with lock:
        inv["status"] = "investigating"
        save_investigation(inv)
        started = asyncio.get_running_loop().time()
        connector = ReferenceConnector()
        inv["tool_calls"] = 0
        results: dict[str, Any] = {}
        calls = [
            ("services", "/api/v1/services"),
            ("metrics", "/api/v1/metrics"),
            ("pipelines", "/api/v1/pipelines"),
            ("logs", "/api/v1/logs"),
            ("dependencies", "/api/v1/dependencies"),
            ("reconciliation", "/api/v1/shipments/reconciliation"),
            ("data_quality", "/api/v1/data-quality"),
            ("deployments", "/api/v1/deployments"),
        ][: settings.max_tool_calls]
        event(inv, "plan", f"Collecting {len(calls)} allowlisted read-only telemetry sources.")
        async with httpx.AsyncClient(
            base_url=connector.base_url, timeout=4.0, follow_redirects=False
        ) as client:
            for name, path in calls:
                if inv["status"] == "cancelled":
                    return
                if asyncio.get_running_loop().time() - started > settings.max_investigation_seconds:
                    break
                inv["tool_calls"] += 1
                try:
                    headers = (
                        {"Authorization": f"Bearer {settings.reference_read_only_token}"}
                        if settings.reference_read_only_token
                        else {}
                    )
                    response = await client.get(path, headers=headers)
                    response.raise_for_status()
                    data = redact(response.json())
                    results[name] = data
                    item = evidence(
                        inv,
                        connector.base_url + path,
                        name,
                        f"Retrieved {name.replace('_', ' ')} observations.",
                        data,
                    )
                    event(
                        inv,
                        "tool_result",
                        f"Read {name.replace('_', ' ')} from the configured system.",
                        item["id"],
                    )
                except (httpx.HTTPError, ValueError) as exc:
                    results[name] = None
                    event(
                        inv,
                        "tool_error",
                        f"{name.replace('_', ' ').capitalize()} unavailable: {type(exc).__name__}.",
                    )

        if inv["status"] == "cancelled":
            return
        inv["hypotheses"] = []
        observations: list[tuple[str, bool, str]] = []
        reconciliation_data = results.get("reconciliation") or {}
        reconciliation = (
            reconciliation_data.get("items", []) if isinstance(reconciliation_data, dict) else []
        )
        if not reconciliation and isinstance(reconciliation_data, dict):
            reconciliation = [reconciliation_data]
        quality = results.get("data_quality") or {}
        pipelines = (results.get("pipelines") or {}).get("items", [])
        errors = []
        logs = (results.get("logs") or {}).get("items", [])
        metrics = (results.get("metrics") or {}).get("items", [])
        bad_reconcile = any(
            float(row.get("missing", 0) or 0) > 0
            or float(row.get("duplicates", 0) or 0) > 0
            or float(row.get("difference", 0) or 0) != 0
            or row.get("match") is False
            for row in reconciliation
            if isinstance(row, dict)
        )
        failed_pipeline = any(
            str(row.get("status", "")).lower() in {"failed", "error", "stalled"}
            for row in pipelines
            if isinstance(row, dict)
        )
        stale = any(
            float(row.get("data_freshness_seconds", 0) or 0) > 900
            for row in metrics
            if isinstance(row, dict)
        )
        quality_bad = str(quality.get("status", "")).lower() in {
            "degraded",
            "failed",
            "critical",
        } or bool(quality.get("issues"))
        for row in logs:
            if isinstance(row, dict) and str(row.get("severity", "")).lower() in {
                "error",
                "critical",
                "fatal",
            }:
                errors.append(row)
        checks = [
            (
                "Data reconciliation mismatch",
                bad_reconcile,
                "The retrieved reconciliation response reports missing or duplicate records.",
                "reconciliation",
            ),
            (
                "Pipeline execution failure",
                failed_pipeline,
                "A retrieved pipeline status is failed, errored, or stalled.",
                "pipelines",
            ),
            (
                "Data freshness degradation",
                stale,
                "Retrieved metrics show data freshness above the 15-minute diagnostic threshold.",
                "metrics",
            ),
            (
                "Data quality degradation",
                quality_bad,
                "The retrieved data-quality response reports a degraded status or issues.",
                "data_quality",
            ),
            (
                "Application error activity",
                bool(errors),
                "Retrieved structured logs contain error-severity events.",
                "logs",
            ),
        ]
        for title, found, detail, source_kind in checks:
            linked = [e["id"] for e in inv["evidence"] if e["kind"] == source_kind] if found else []
            inv["hypotheses"].append(
                {
                    "id": "hyp-" + str(len(inv["hypotheses"]) + 1),
                    "claim": title,
                    "status": "supported" if found else "not_observed",
                    "confidence": 0.75 if found else 0.2,
                    "evidence_ids": linked,
                }
            )
            observations.append((title, found, detail))
        inv["signal"] = inv.get("signal") or {
            "service": "reference-platform",
            "summary": "Scheduled platform observation",
        }
        found = [(title, detail) for title, yes, detail in observations if yes]
        if found:
            primary, detail = found[0]
            root_cause = f"{primary}: {detail}"
            confidence = min(0.91, 0.62 + 0.08 * len(found))
            primary_kind = next(kind for title, yes, _, kind in checks if yes and title == primary)
            supporting = [e for e in inv["evidence"] if e["kind"] == primary_kind]
            inv["diagnosis"] = {
                "root_cause": root_cause,
                "confidence": round(confidence, 2),
                "affected_services": [inv["signal"].get("service", "reference-platform")],
                "supporting_evidence_ids": [e["id"] for e in supporting],
                "contradicting_evidence_ids": [],
                "missing_information": [
                    "The local diagnostic mode uses deterministic rules; causal confirmation may require platform-specific context."
                ],
            }
            for item in supporting:
                item["supports"] = [primary]
            event(
                inv,
                "diagnosis",
                "A rule-based diagnosis was assembled from retrieved observations and linked to evidence.",
            )
        else:
            inv["diagnosis"] = {
                "root_cause": "No abnormal condition was established from the available observations.",
                "confidence": 0.55,
                "affected_services": [],
                "supporting_evidence_ids": [],
                "contradicting_evidence_ids": [e["id"] for e in inv["evidence"]],
                "missing_information": [
                    "No configured detection threshold or retrieved telemetry established an incident."
                ],
            }
            event(
                inv,
                "diagnosis",
                "Available telemetry did not establish an incident; the result is explicitly uncertain.",
            )
        if settings.llm_provider.lower() == "openai":
            try:
                from app.providers import LiveDiagnosisError, synthesize_diagnosis

                diagnosis, usage = await synthesize_diagnosis(inv["signal"], inv["evidence"])
                inv["diagnosis"] = diagnosis
                inv["hypotheses"] = [
                    {"id": f"llm-hyp-{i}", **hypothesis}
                    for i, hypothesis in enumerate(diagnosis.pop("hypotheses", []), 1)
                ]
                inv["mode"] = "live_ai"
                inv["token_usage"] = {"input": usage["input"], "output": usage["output"]}
                event(
                    inv,
                    "provider",
                    "OpenAI returned a structured diagnosis validated against retrieved evidence references.",
                )
            except LiveDiagnosisError as exc:
                inv["mode"] = "local_diagnostic"
                event(
                    inv,
                    "provider_error",
                    f"Live AI unavailable; retained transparent local diagnostic result ({type(exc).__name__}).",
                )
        inv["status"] = "completed"
        save_investigation(inv)


async def start(signal: dict[str, Any]) -> dict[str, Any]:
    inv = {
        "id": "inv-" + str(uuid.uuid4())[:8],
        "status": "queued",
        "mode": "local_diagnostic",
        "created_at": now(),
        "signal": signal,
        "hypotheses": [],
        "events": [],
        "evidence": [],
        "diagnosis": None,
        "tool_calls": 0,
        "token_usage": {"input": None, "output": None},
    }
    ACTIVE[inv["id"]] = inv
    save_investigation(inv)
    event(inv, "accepted", "Investigation accepted; source access is read-only.")
    asyncio.create_task(run_investigation(inv))
    return inv


def fetch(identifier: str) -> dict[str, Any] | None:
    return ACTIVE.get(identifier) or get_investigation(identifier)


def recent() -> list[dict[str, Any]]:
    return sorted(
        [
            *list_investigations(),
            *[
                v
                for k, v in ACTIVE.items()
                if k not in {x.get("id") for x in list_investigations()}
            ],
        ],
        key=lambda x: x["created_at"],
        reverse=True,
    )
