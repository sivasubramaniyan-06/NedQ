import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.connectors.reference import ReferenceConnector, redact
from app.monitoring import AutonomousMonitor, RollingCountBaseline
from app.providers.factory import provider_health, validate_provider_connection
from app.runtime import cancel, fetch, recent, start
from app.storage import connection


@asynccontextmanager
async def lifespan(_app: FastAPI):
    connection().close()
    monitor.set_mode(settings.monitoring_mode)
    monitor.start()
    yield
    await monitor.stop()


app = FastAPI(
    title="NEDQ",
    description="Read-only evidence-backed platform incident investigation",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class SignalInput(BaseModel):
    service: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1000)
    observed_at: str | None = None


class InvestigationInput(BaseModel):
    signal_id: str | None = None
    signal: SignalInput | None = None


class MonitoringModeInput(BaseModel):
    mode: str = Field(pattern="^(manual|autonomous)$")


async def get_data(path: str) -> dict[str, Any] | None:
    try:
        return (await ReferenceConnector().get(path))["data"]
    except (httpx.HTTPError, ValueError):
        return None


def items(value: dict[str, Any] | None) -> list[dict[str, Any]]:
    data = (value or {}).get("items", [])
    return data if isinstance(data, list) else []


async def current_signals() -> list[dict[str, Any]]:
    paths = [
        "/api/v1/services",
        "/api/v1/dependencies",
        "/api/v1/pipelines",
        "/api/v1/metrics",
        "/api/v1/shipments/reconciliation",
        "/api/v1/data-quality",
    ]
    (
        service_data,
        dependency_data,
        pipeline_data,
        metrics_data,
        recon_data,
        quality,
    ) = await asyncio.gather(*(get_data(p) for p in paths))
    found: list[dict[str, Any]] = []
    unhealthy: dict[str, dict[str, Any]] = {}
    for service in items(service_data):
        status = str(service.get("status", "")).lower()
        if status in {"degraded", "failed", "unavailable", "offline", "down"}:
            service_id = str(service.get("id", service.get("name", "unknown")))
            unhealthy[service_id] = service
            found.append(
                _signal(
                    service_id,
                    "service_health",
                    f"Service {service_id} reports {status} availability.",
                    "high" if status in {"failed", "unavailable", "offline", "down"} else "medium",
                )
            )
    for edge in items(dependency_data):
        source = str(edge.get("source", "unknown"))
        target = str(edge.get("target", "unknown"))
        if target in unhealthy:
            found.append(
                _signal(
                    source,
                    "dependency",
                    f"Dependency {target} for {source} reports degraded service health.",
                    "high",
                )
            )
    for pipeline in items(pipeline_data):
        if str(pipeline.get("status", "")).lower() in {"failed", "error", "stalled"}:
            found.append(
                _signal(
                    pipeline.get("service", "analytics"),
                    "pipeline",
                    f"Pipeline {pipeline.get('name', pipeline.get('id', 'unknown'))} reports {pipeline.get('status')}.",
                    "high",
                )
            )
    for metric in items(metrics_data):
        freshness = float(metric.get("data_freshness_seconds", 0) or 0)
        error_rate = float(metric.get("error_rate", 0) or 0)
        if freshness > 900:
            found.append(
                _signal(
                    metric.get("service", "analytics"),
                    "freshness",
                    f"Data freshness is {int(freshness)} seconds.",
                    "high" if freshness > 3600 else "medium",
                )
            )
        elif error_rate >= 0.05:
            found.append(
                _signal(
                    metric.get("service", "api"),
                    "availability",
                    f"Observed API error rate is {error_rate:.1%}.",
                    "high",
                )
            )
        elif float(metric.get("latency_ms", 0) or 0) >= 2000:
            found.append(
                _signal(
                    metric.get("service", "api"),
                    "latency",
                    f"Observed response latency is {int(metric.get('latency_ms', 0))} milliseconds.",
                    "medium",
                )
            )
    reconciliation_rows = items(recon_data) or (
        [recon_data] if isinstance(recon_data, dict) else []
    )
    for row in reconciliation_rows:
        missing, duplicates = int(row.get("missing", 0) or 0), int(row.get("duplicates", 0) or 0)
        difference = int(row.get("difference", 0) or 0)
        if missing or duplicates or difference != 0 or row.get("match") is False:
            found.append(
                _signal(
                    row.get("service", "analytics"),
                    "reconciliation",
                    f"Record reconciliation reports {missing} missing, {duplicates} duplicates, and a count difference of {difference}.",
                    "high",
                )
            )
    if quality and (
        str(quality.get("status", quality.get("freshness_status", ""))).lower()
        in {"degraded", "failed", "critical", "stale"}
        or quality.get("issues")
        or float(quality.get("completeness_ratio", 1) or 0) < 0.99
    ):
        found.append(
            _signal(
                "analytics",
                "data_quality",
                "The platform reports a data quality concern.",
                "medium",
            )
        )
    priority = {
        "reconciliation": 0,
        "freshness": 1,
        "pipeline": 2,
        "data_quality": 3,
        "dependency": 4,
        "availability": 5,
        "service_health": 6,
        "latency": 7,
        "shipment_volume": 8,
    }
    return sorted(found, key=lambda signal: priority.get(str(signal.get("domain", "")), 99))


volume_baseline = RollingCountBaseline(window_size=8, minimum_samples=3, drop_ratio=0.5)
known_schema_version: str | None = None


async def monitoring_signals() -> list[dict[str, Any]]:
    global known_schema_version
    if await get_data("/api/v1/health") is None:
        raise ConnectionError("configured reference platform is unreachable")
    found = await current_signals()
    reconciliation = await get_data("/api/v1/shipments/reconciliation")
    if reconciliation is not None:
        source_count = reconciliation.get("source_count")
        if isinstance(source_count, int):
            anomaly = volume_baseline.observe(source_count)
            if anomaly:
                found.append(
                    _signal(
                        "analytics-pipeline",
                        "shipment_volume",
                        "Source shipment count growth fell below the recent rolling baseline "
                        f"({anomaly['observed_delta']} new records; baseline "
                        f"{anomaly['baseline_delta']}).",
                        "medium",
                    )
                )
    schema_history = await get_data("/api/v1/schema/history?limit=10")
    versions = items(schema_history)
    if versions:
        newest = str(versions[0].get("version", "unknown"))
        if known_schema_version is None:
            known_schema_version = newest
        elif newest != known_schema_version:
            known_schema_version = newest
            found.append(
                _signal(
                    str(versions[0].get("service", "platform")),
                    "schema_change",
                    f"A new schema version {newest} was observed; downstream compatibility is unverified.",
                    "medium",
                )
            )
    return found


monitor = AutonomousMonitor(
    monitoring_signals,
    start,
    interval_seconds=settings.monitoring_interval_seconds,
    minimum_samples=settings.monitoring_minimum_samples,
)


def _signal(service: str, domain: str, summary: str, severity: str) -> dict[str, Any]:
    return {
        "id": f"sig-{domain}-{service}",
        "source": "reference-platform",
        "severity": severity,
        "service": str(service),
        "domain": domain,
        "summary": summary,
        "observed_at": datetime.now(UTC).isoformat(),
        "status": "active",
    }


@app.get("/api/v1/health")
async def health() -> dict[str, Any]:
    remote = await get_data("/health")
    provider = provider_health()
    return {
        "status": "ok",
        "mode": provider.state,
        "provider": provider.model_dump(mode="json"),
        "reference_connected": remote is not None,
        "time": datetime.now(UTC).isoformat(),
    }


@app.get("/api/v1/provider")
async def provider_status() -> dict[str, Any]:
    return provider_health().model_dump(mode="json")


@app.post("/api/v1/provider/validate")
async def provider_validate() -> dict[str, Any]:
    return (await validate_provider_connection()).model_dump(mode="json")


@app.get("/api/v1/monitor")
async def monitoring_status() -> dict[str, Any]:
    return monitor.snapshot()


@app.post("/api/v1/monitor/mode")
async def monitoring_mode(body: MonitoringModeInput) -> dict[str, Any]:
    settings.monitoring_mode = body.mode
    return monitor.set_mode(body.mode)


@app.get("/api/v1/services")
async def services() -> list[dict[str, Any]]:
    return items(await get_data("/api/v1/services"))


@app.get("/api/v1/metrics")
async def metrics() -> list[dict[str, Any]]:
    return items(await get_data("/api/v1/metrics"))


@app.get("/api/v1/signals")
async def signals() -> list[dict[str, Any]]:
    return await current_signals()


@app.get("/api/v1/incidents")
async def incidents() -> list[dict[str, Any]]:
    return await current_signals()


@app.get("/api/v1/dependencies")
async def dependencies() -> dict[str, Any]:
    raw = items(await get_data("/api/v1/dependencies"))
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    states = {x.get("id", x.get("name")): x.get("status", "healthy") for x in await services()}
    for edge in raw:
        source, target = str(edge.get("source", "unknown")), str(edge.get("target", "unknown"))
        nodes[source] = {"id": source, "label": source, "status": states.get(source, "healthy")}
        nodes[target] = {"id": target, "label": target, "status": states.get(target, "healthy")}
        edges.append({"source": source, "target": target})
    return {"nodes": list(nodes.values()), "edges": edges}


@app.get("/api/v1/overview")
async def overview() -> dict[str, Any]:
    svc, sig, met = await asyncio.gather(services(), current_signals(), metrics())
    investigations = recent()[:8]
    healthy = sum(1 for row in svc if str(row.get("status", "")).lower() in {"healthy", "ok", "up"})
    return {
        "mode": provider_health().state,
        "connected_systems": 1 if svc else 0,
        "healthy_services": healthy,
        "active_incidents": len(sig),
        "critical_incidents": sum(1 for x in sig if x["severity"] == "critical"),
        "services": svc,
        "signals": sig,
        "investigations": [_summary(x) for x in investigations],
        "metric_series": [
            {
                "label": str(x.get("timestamp", ""))[-8:],
                "latency_ms": float(x.get("latency_ms", 0) or 0),
                "error_rate": float(x.get("error_rate", 0) or 0),
            }
            for x in met[-20:]
        ],
    }


def _summary(inv: dict[str, Any]) -> dict[str, Any]:
    diagnosis = inv.get("diagnosis") or {}
    return {
        "id": inv["id"],
        "status": inv["status"],
        "created_at": inv["created_at"],
        "service": (inv.get("signal") or {}).get("service", "unknown"),
        "confidence": diagnosis.get("confidence"),
        "root_cause": diagnosis.get("root_cause"),
    }


@app.post("/api/v1/investigations", status_code=202)
async def create_investigation(body: InvestigationInput) -> dict[str, Any]:
    signal = body.signal.model_dump() if body.signal else None
    if body.signal_id:
        signal = next((x for x in await current_signals() if x["id"] == body.signal_id), None)
        if signal is None:
            raise HTTPException(404, "Signal is no longer available")
    return await start(
        signal
        or {
            "service": "reference-platform",
            "summary": "Operator requested investigation",
            "observed_at": datetime.now(UTC).isoformat(),
        }
    )


@app.get("/api/v1/investigations/{identifier}")
async def investigation(identifier: str) -> dict[str, Any]:
    inv = fetch(identifier)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return inv


@app.get("/api/v1/investigations/{identifier}/events")
async def investigation_events(identifier: str) -> list[dict[str, Any]]:
    inv = fetch(identifier)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return inv["events"]


@app.get("/api/v1/investigations/{identifier}/evidence")
async def investigation_evidence(identifier: str) -> list[dict[str, Any]]:
    inv = fetch(identifier)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return inv["evidence"]


@app.get("/api/v1/investigations/{identifier}/diagnosis")
async def investigation_diagnosis(identifier: str) -> dict[str, Any] | None:
    inv = fetch(identifier)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return inv.get("diagnosis")


@app.post("/api/v1/investigations/{identifier}/cancel")
async def cancel_investigation(identifier: str) -> dict[str, str]:
    result = cancel(identifier)
    if result is None:
        raise HTTPException(404, "Investigation not found")
    return {"status": result}


@app.get("/api/v1/investigations/{identifier}/stream")
async def investigation_stream(identifier: str) -> StreamingResponse:
    if not fetch(identifier):
        raise HTTPException(404, "Investigation not found")

    async def stream():
        sent = 0
        while True:
            inv = fetch(identifier)
            if not inv:
                break
            while sent < len(inv["events"]):
                yield f"data: {json.dumps(inv['events'][sent])}\n\n"
                sent += 1
            if inv["status"] in {
                "completed",
                "insufficient_evidence",
                "provider_unavailable",
                "cancelled",
                "failed",
            }:
                yield "event: done\ndata: {}\n\n"
                break
            await asyncio.sleep(0.25)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/v1/usage")
async def usage() -> dict[str, Any]:
    runs = recent()
    live = next((x for x in runs if x.get("mode") in {"live_ai", "hybrid"}), None)
    health = provider_health()
    return {
        "mode": health.state,
        "provider": health.provider,
        "model": health.model,
        "fallback_status": (
            "degraded"
            if any(x.get("fallback_status") == "degraded" for x in runs)
            else "active"
            if health.state in {"live_ai", "hybrid"}
            else "inactive"
        ),
        "mean_latency_seconds": (
            round(
                sum(
                    float(x["duration_seconds"])
                    for x in runs
                    if isinstance(x.get("duration_seconds"), (int, float))
                )
                / max(
                    1,
                    sum(
                        1
                        for x in runs
                        if isinstance(x.get("duration_seconds"), (int, float))
                    ),
                ),
                3,
            )
        ),
        "input_tokens": sum((x.get("token_usage") or {}).get("input") or 0 for x in runs)
        if live
        else None,
        "output_tokens": sum((x.get("token_usage") or {}).get("output") or 0 for x in runs)
        if live
        else None,
        "tool_calls": sum(x.get("tool_calls", 0) for x in runs),
    }


@app.get("/api/v1/evaluations")
async def evaluations() -> list[dict[str, Any]]:
    return []


@app.get("/api/v1/reports/{identifier}")
async def report(identifier: str) -> dict[str, Any]:
    inv = fetch(identifier)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return redact(inv)


@app.get("/api/v1/systems")
async def systems() -> list[dict[str, Any]]:
    health_data = await get_data("/api/v1/health")
    return [
        {
            "id": "reference-platform",
            "name": "Reference Platform",
            "base_url": settings.reference_url,
            "status": "connected" if health_data is not None else "offline",
            "read_only": True,
            "capabilities": health_data.get("capabilities", []) if health_data else [],
        }
    ]


@app.get("/api/v1/systems/validate")
async def validate_system() -> dict[str, Any]:
    checked_at = datetime.now(UTC).isoformat()
    health_data = await get_data("/api/v1/health")
    if health_data is None:
        return {
            "reachable": False,
            "read_only": True,
            "base_url": settings.reference_url,
            "capabilities": [],
            "checked_at": checked_at,
            "reason": "The configured telemetry health endpoint did not respond.",
        }
    capabilities = health_data.get("capabilities")
    return {
        "reachable": True,
        "read_only": True,
        "base_url": settings.reference_url,
        "capabilities": capabilities if isinstance(capabilities, list) else [],
        "capability_discovery": "advertised" if isinstance(capabilities, list) else "missing",
        "checked_at": checked_at,
    }


@app.get("/api/v1/openapi")
async def openapi_alias() -> dict[str, Any]:
    return app.openapi()
