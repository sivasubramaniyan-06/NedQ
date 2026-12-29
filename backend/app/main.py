import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.approval.api import router as approval_router
from app.config import settings
from app.connectors.reference import ReferenceConnector, redact
from app.intelligence.workflow import obtain_snapshot, run_simulation
from app.memory import router as memory_router
from app.monitoring import AutonomousMonitor, RollingCountBaseline
from app.providers.api import router as provider_control_router
from app.providers.control import record_connection_result, require_admin, verification_for
from app.providers.factory import get_provider, provider_health, validate_provider_connection
from app.runtime import cancel, fetch, recent, start
from app.semantic import REGISTRY, Rule, SemanticReport
from app.semantic import report as semantic_report
from app.simulation import SimulationRequest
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
    version="2.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:15174",
        "http://127.0.0.1:15174",
    ],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
app.include_router(approval_router)
app.include_router(memory_router)
app.include_router(provider_control_router)


@app.get("/api/v1/semantic-integrity")
async def semantic_integrity() -> SemanticReport:
    snapshot = await obtain_snapshot({"id": "monitor", "budget": {"max_tool_calls": 1}})
    return await asyncio.to_thread(semantic_report, snapshot)


@app.get("/api/v1/semantic-integrity/rules")
async def business_rules() -> dict[str, tuple[Rule, ...]]:
    return REGISTRY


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
        integrity,
    ) = await asyncio.gather(*(get_data(p) for p in paths), semantic_integrity())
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
        in {"degraded", "failed", "critical", "stale", "delayed"}
        or quality.get("issues")
        or float(quality.get("completeness_ratio", 1) or 0) < 0.99
    ):
        found.append(
            _signal(
                quality.get('service') or 'analytics-pipeline',
                "data_quality",
                "The platform reports a data quality concern.",
                "medium",
            )
        )
    if integrity.status == "violations":
        found.append(
            _signal(
                "analytics-pipeline",
                "semantic_integrity",
                f"Shipment field checks failed for {integrity.affected_records} records in the observed window.",
                "high",
            )
        )
    priority = {
        "semantic_integrity": -1,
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


volume_baseline = RollingCountBaseline(
    window_size=8, minimum_samples=3, drop_ratio=0.5, minimum_interval_seconds=8
)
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
    health = provider_health()
    result = health.model_dump(mode="json")
    result.update(verification_for(get_provider()))
    return result


@app.get("/api/v1/providers")
async def providers() -> list[dict[str, Any]]:
    modes = (
        ("local_diagnostic", "Local"),
        ("gemini", "Gemini"),
        ("openai", "OpenAI"),
        ("hybrid", "Hybrid"),
        ("ollama", "Ollama"),
    )
    result: list[dict[str, Any]] = []
    for mode, label in modes:
        health = provider_health(mode)
        result.append(
            {
                "mode": mode,
                "label": label,
                "provider": health.provider,
                "model": health.model,
                "configured": health.configured,
                "reachable": health.reachable,
                "reason": health.reason,
                "active": settings.llm_provider.strip().lower()
                in {
                    mode,
                    *{
                        "gemini": ("google_gemini", "google"),
                        "hybrid": ("hybrid_gemini",),
                        "local_diagnostic": ("local", "deterministic"),
                    }.get(mode, ()),
                },
            }
        )
        result[-1].update(verification_for(get_provider(mode)))
    return result


@app.post("/api/v1/provider/validate")
async def provider_validate(
    request: Request,
    response: Response,
    _: None = Depends(require_admin),
) -> dict[str, Any]:
    provider = get_provider()
    started = datetime.now(UTC)
    health = await validate_provider_connection()
    latency = (datetime.now(UTC) - started).total_seconds() * 1000
    record_connection_result(
        provider,
        health.reachable is True,
        latency,
        health.reason if health.reachable is not True else None,
    )
    result = health.model_dump(mode="json")
    result.update(verification_for(provider))
    response.headers["Cache-Control"] = "no-store"
    return result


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


@app.get("/api/v1/data-quality")
async def data_quality() -> dict[str, Any]:
    quality = await get_data("/api/v1/data-quality")
    recon = await get_data("/api/v1/shipments/reconciliation")
    return {
        "quality": quality or {},
        "reconciliation": recon or {},
        "reference_connected": bool(quality is not None or recon is not None),
    }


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
    svc, sig, met, dq = await asyncio.gather(
        services(), current_signals(), metrics(), data_quality()
    )
    investigations = recent()[:8]
    healthy = sum(1 for row in svc if str(row.get("status", "")).lower() in {"healthy", "ok", "up"})
    return {
        "mode": provider_health().state,
        "connected_systems": 1 if svc else 0,
        "healthy_services": healthy,
        "active_incidents": len(sig),
        "critical_incidents": sum(1 for x in sig if x["severity"] == "critical"),
        "data_quality": dq,
        "services": svc,
        "signals": sig,
        "investigations": [_summary(x) for x in investigations],
        "metric_series": [
            {
                "label": x.get("service") or x.get("name") or str(x.get("timestamp", ""))[11:19],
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
        "signal": redact(inv.get("signal") or {}),
        "mode": inv.get("mode"),
        "confidence_band": diagnosis.get("confidence_band"),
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


@app.get("/api/v1/intelligence")
async def intelligence_runs() -> list[dict[str, Any]]:
    return [inv["intelligence"] for inv in recent() if inv.get("intelligence")]


@app.get("/api/v1/intelligence/{identifier}")
async def intelligence_run(identifier: str) -> dict[str, Any]:
    inv = fetch(identifier)
    if not inv or not inv.get("intelligence"):
        raise HTTPException(404, "Intelligence record not found")
    return inv["intelligence"]


@app.get("/api/v1/intelligence/{identifier}/stream")
async def intelligence_stream(identifier: str) -> StreamingResponse:
    if not fetch(identifier):
        raise HTTPException(404, "Investigation not found")

    async def stream():
        sent = 0
        while True:
            inv = fetch(identifier)
            if not inv:
                break
            state = inv.get("intelligence") or {}
            events = state.get("events") or []
            for event in events[sent:]:
                yield f"data: {json.dumps(event)}\n\n"
            sent = len(events)
            if (
                state.get("status") in {"review_ready", "blocked"}
                or inv.get("status") in {"failed", "cancelled", "provider_unavailable"}
                or not state
            ):
                yield "event: done\ndata: {}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/v1/investigations/{identifier}/simulate")
async def simulate_investigation(identifier: str, body: SimulationRequest) -> dict[str, Any]:
    inv = fetch(identifier)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    if inv.get("status") not in {"completed", "insufficient_evidence"}:
        raise HTTPException(409, "Wait for the investigation to finish.")
    return await run_simulation(inv, body)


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
    health = provider_health()
    runs = [
        run for run in recent()
        if run.get("provider") == health.provider and run.get("model") == health.model
    ]
    latencies=[r["duration_seconds"] for r in runs if isinstance(r.get("duration_seconds"),(int,float))]
    def total(key: str) -> int | None:
        values=[(r.get("token_usage") or {}).get(key) for r in runs]
        measured=[n for n in values if isinstance(n,int)]
        return sum(measured) if measured else None
    return {
        "mode": health.state,
        "provider": health.provider,
        "model": health.model,
        "fallback_status": next((r.get("fallback_status","inactive") for r in runs if r.get("provider")==health.provider),"inactive"),
        "mean_latency_seconds": round(sum(latencies)/len(latencies),3) if latencies else None,
        "input_tokens":total("input"),
        "output_tokens":total("output"),
        "model_requests":sum((r.get("token_usage") or {}).get("requests") or 0 for r in runs),
        "tool_calls": sum(x.get("tool_calls", 0) for x in runs),
    }


@app.get("/api/v1/evaluations")
async def evaluations() -> list[dict[str, Any]]:
    report_dir = Path(__file__).resolve().parents[2] / "evaluation" / "reports"
    items: list[dict[str, Any]] = []
    if not report_dir.exists():
        return items
    for path in sorted(report_dir.glob("*.json")):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(report, dict):
            continue
        items.append(
            {
                "name": path.stem,
                "status": report.get("status", "unknown"),
                "generated_at": report.get("generated_at"),
                "scenario_count": report.get("scenario_count", report.get("run_count")),
                "metrics": report.get("metrics")
                or (report.get("summary") if isinstance(report.get("summary"), dict) else {}),
                "engine_commit": report.get("engine_commit"),
                "engine_tag": report.get("engine_tag"),
            }
        )
    return items


@app.get("/api/v1/evaluations/{name}")
async def evaluation_report(name: str) -> dict[str, Any]:
    if not all(part.replace('-', '').replace('_', '').isalnum() for part in name.split('.')):
        raise HTTPException(400, "Invalid evaluation report name")
    path = Path(__file__).resolve().parents[2] / "evaluation" / "reports" / f"{name}.json"
    if not path.is_file():
        raise HTTPException(404, "Evaluation report not found")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(500, "Evaluation report could not be read") from exc
    if not isinstance(report, dict):
        raise HTTPException(500, "Evaluation report is invalid")
    return report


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
