"""Read-only telemetry API plus a separately bound demo fault controller."""

from __future__ import annotations

import asyncio
import os
import secrets
import sqlite3
import sys
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from .control import (
    authorize_control,
    read_controller_command,
    write_controller_command,
)
from .judge import judge, router
from .shipments import SNAPSHOT_FIELDS, iso, now_utc
from .state import ReferenceState

state = ReferenceState()


def paged(
    items: list[dict[str, Any]], limit: int, cursor: str | None
) -> dict[str, Any]:
    try:
        offset = max(0, int(cursor or "0"))
    except ValueError as exc:
        raise HTTPException(400, "cursor must be an integer offset") from exc
    batch = items[offset : offset + limit]
    next_cursor = str(offset + limit) if offset + limit < len(items) else None
    return {"items": batch, "next_cursor": next_cursor}


def parse_time(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def time_filtered(
    items: list[dict[str, Any]], start: datetime | None, end: datetime | None
) -> list[dict[str, Any]]:
    lower, upper = parse_time(start), parse_time(end)
    if lower is None and upper is None:
        return items
    result: list[dict[str, Any]] = []
    for item in items:
        raw = (
            item.get("timestamp")
            or item.get("started_at")
            or item.get("deployed_at")
            or item.get("observed_at")
        )
        if not raw:
            continue
        value = datetime.fromisoformat(str(raw))
        if lower is not None and value < lower:
            continue
        if upper is not None and value >= upper:
            continue
        result.append(item)
    return result


async def pipeline_loop() -> None:
    while True:
        await asyncio.sleep(8)
        state.tick()


@asynccontextmanager
async def telemetry_lifespan(_: FastAPI):
    task = asyncio.create_task(pipeline_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


telemetry_app = FastAPI(
    title="Reference Logistics Platform API",
    version="1.0.0",
    description="Read-only SwiftShip-compatible telemetry endpoints for NEDQ local integration.",
    lifespan=telemetry_lifespan,
)
controller_app = FastAPI(
    title="Reference Platform Demo Controller", docs_url=None, redoc_url=None, openapi_url=None
)
controller_app.include_router(router)
CONTROLLER_FAULTS = {
    "schema_mismatch",
    "missing_records",
    "duplicate_records",
    "delayed_ingestion",
    "failed_pipeline",
    "dependency_unavailable",
    "log_injection",
    "incorrect_filter",
    "low_demand",
    "stale_analytics",
    "telemetry_unavailable",
    "incomplete_evidence",
}
CONTROLLER_CONSOLE = Path(__file__).with_name("console.html")


@telemetry_app.exception_handler(HTTPException)
async def telemetry_http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": str(exc.detail),
                "request_id": f"req-{uuid.uuid4().hex[:12]}",
            }
        },
    )


@telemetry_app.exception_handler(RequestValidationError)
async def telemetry_validation_error(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    # Do not echo invalid user data into the service error response.
    fields = sorted(
        {".".join(str(part) for part in error.get("loc", ())) for error in exc.errors()}
    )
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_REQUEST",
                "message": "Invalid request parameters: " + ", ".join(fields),
                "request_id": f"req-{uuid.uuid4().hex[:12]}",
            }
        },
    )


@telemetry_app.middleware("http")
async def count_requests(request, call_next):
    state.sync_controller_command()
    if request.url.path.startswith("/api/v1/") or request.url.path == "/health":
        state.api_requests += 1
    return await call_next(request)


@telemetry_app.get("/health")
@telemetry_app.get("/api/v1/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "reference-platform",
        "timestamp": iso(now_utc()),
        "services": len(state.service_items()),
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
            "record_snapshot",
        ],
    }


@telemetry_app.get("/api/v1/services")
def services(service: str | None = None) -> dict[str, Any]:
    items = state.service_items()
    if service:
        items = [
            item
            for item in items
            if item["id"] == service or item["name"].lower() == service.lower()
        ]
    return {"items": items}


@telemetry_app.get("/api/v1/dependencies")
def dependencies(service: str | None = None) -> dict[str, Any]:
    items = [
        {
            "source": "shipment-api",
            "target": "postgres",
            "relationship": "reads and writes shipment records",
        },
        {
            "source": "ingestion-worker",
            "target": "shipment-api",
            "relationship": "consumes shipment events",
        },
        {
            "source": "analytics-pipeline",
            "target": "ingestion-worker",
            "relationship": "transforms ingested events",
        },
        {
            "source": "analytics-pipeline",
            "target": "postgres",
            "relationship": "publishes analytics aggregates",
        },
    ]
    if service:
        items = [
            item
            for item in items
            if item["source"] == service or item["target"] == service
        ]
    return {"items": items}


@telemetry_app.get("/api/v1/metrics")
def metrics(
    service: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    cursor: str | None = None,
) -> dict[str, Any]:
    items = state.metrics()
    if service:
        items = [item for item in items if item["service"] == service]
    for item in items:
        item.update(
            {
                "request_count": state.api_requests,
                "error_count": int(float(item["error_rate"]) * state.api_requests),
                "p50_latency_ms": item["latency_ms"],
                "p95_latency_ms": item["latency_ms"],
            }
        )
    return paged(time_filtered(items, start, end), limit, cursor)


@telemetry_app.get("/api/v1/logs")
def logs(
    service: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    severity: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    cursor: str | None = None,
) -> dict[str, Any]:
    if not state.logs_available:
        raise HTTPException(503, "structured log source is temporarily unavailable")
    items = list(reversed(state.logs))
    if service:
        items = [item for item in items if item["service"] == service]
    if severity:
        items = [
            item for item in items if str(item["severity"]).lower() == severity.lower()
        ]
    return paged(time_filtered(items, start, end), limit, cursor)


@telemetry_app.get("/api/v1/pipelines")
def pipelines(service: str | None = None) -> dict[str, Any]:
    latest = state.pipeline_runs[-1] if state.pipeline_runs else None
    items = [
        {
            "id": "shipment-analytics",
            "name": "Shipment Analytics Aggregation",
            "service": "analytics-pipeline",
            "status": state.pipeline_status,
            "last_run_at": latest.get("finished_at") if latest else None,
            "last_success_at": iso(state.last_success_at),
        }
    ]
    if service:
        items = [
            item
            for item in items
            if item["service"] == service or item["id"] == service
        ]
    return {"items": items}


def require_pipeline(pipeline_id: str) -> None:
    if pipeline_id != "shipment-analytics":
        raise HTTPException(404, "pipeline not found")


@telemetry_app.get("/api/v1/pipelines/{pipeline_id}/runs")
def pipeline_runs(
    pipeline_id: str,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    cursor: str | None = None,
) -> dict[str, Any]:
    require_pipeline(pipeline_id)
    return paged(
        time_filtered(list(reversed(state.pipeline_runs)), start, end), limit, cursor
    )


@telemetry_app.get("/api/v1/pipelines/{pipeline_id}/errors")
def pipeline_errors(
    pipeline_id: str,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    cursor: str | None = None,
) -> dict[str, Any]:
    require_pipeline(pipeline_id)
    items = [run for run in reversed(state.pipeline_runs) if run.get("error")]
    return paged(time_filtered(items, start, end), limit, cursor)


@telemetry_app.get("/api/v1/schema")
def schema(service: str | None = None) -> dict[str, Any]:
    if service and service not in {"shipment-api", "analytics-pipeline"}:
        raise HTTPException(
            404, "schema capability unavailable for the requested service"
        )
    current = state.schema_versions[-1]
    types = {name: "timestamp" for name in ("created_at", "updated_at", "dispatched_at", "delivered_at")}
    types.update({name: "number" for name in ("weight_kg", "weight_lb", "amount_usd", "amount_inr", "unit_price", "total_price")})
    types["quantity"] = "integer"
    return {
        "service": service or "shipment-api",
        "version": f"schema-{current['version']}",
        "columns": current["columns"],
        "fields": [
            {"name": name, "type": types.get(name, "string"), "nullable": name == "delivered_at"}
            for name in current["columns"]
        ],
        "observed_at": current["observed_at"],
    }


@telemetry_app.get("/api/v1/schema/history")
def schema_history(
    service: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    cursor: str | None = None,
) -> dict[str, Any]:
    if service and service not in {"shipment-api", "analytics-pipeline"}:
        raise HTTPException(
            404, "schema history capability unavailable for the requested service"
        )
    items = list(reversed(state.schema_versions))
    if service:
        items = [item for item in items if item.get("service") == service]
    return paged(time_filtered(items, start, end), limit, cursor)


@telemetry_app.get("/api/v1/deployments")
def deployments(
    service: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    cursor: str | None = None,
) -> dict[str, Any]:
    items = list(reversed(state.deployments))
    if service:
        items = [item for item in items if item["service"] == service]
    return paged(time_filtered(items, start, end), limit, cursor)


@telemetry_app.get("/api/v1/data-quality")
def data_quality(
    service: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    if service and service not in {"shipment-api", "analytics-pipeline"}:
        raise HTTPException(
            404, "data quality capability unavailable for the requested service"
        )
    recon = state.reconciliation(start, end)
    return {
        "service": service or "analytics-pipeline",
        "observed_at": iso(now_utc()),
        "freshness_seconds": state.freshness_seconds(),
        "freshness_status": "delayed" if state.freshness_seconds() > 90 else "current",
        "source_records": recon["source_records"],
        "analytics_records": recon["analytics_records"],
        "source_count": recon["source_count"],
        "analytics_count": recon["analytics_count"],
        "duplicate_count": recon["duplicate_count"],
        "missing_count": recon["missing_count"],
        "completeness_ratio": round(
            float(recon["analytics_records"]) / max(1, int(recon["source_records"])), 4
        ),
        "reconciliation_match": recon["match"],
        "pipeline_status": state.pipeline_status,
        "checked_at": iso(now_utc()),
    }


@telemetry_app.get("/api/v1/analytics/summary")
def analytics_summary(
    start: datetime | None = None, end: datetime | None = None
) -> dict[str, Any]:
    recon = state.reconciliation(start, end)
    return {
        "window_start": recon["window_start"],
        "window_end": recon["window_end"],
        "processed_through": iso(state.last_success_at),
        "record_count": recon["analytics_count"],
        "shipments": state.stats(start, end),
        "reconciliation": recon,
        "pipeline_status": state.pipeline_status,
    }


@telemetry_app.get("/api/v1/shipments/stats")
def shipment_stats(
    start: datetime | None = None, end: datetime | None = None
) -> dict[str, Any]:
    return state.stats(start, end)


@telemetry_app.get("/api/v1/shipments/reconciliation")
def shipment_reconciliation(
    start: datetime | None = None, end: datetime | None = None
) -> dict[str, Any]:
    return state.reconciliation(start, end)


@telemetry_app.get("/api/v1/shipments/snapshot")
def shipment_snapshot(
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """Read a bounded, synthetic snapshot using identical eligibility on both sides."""
    lower, upper = parse_time(start), parse_time(end)
    if lower and upper and lower >= upper:
        raise HTTPException(422, "start must precede end")
    observed_times = [
        datetime.fromisoformat(str(row["updated_at"]))
        for row in (*state.source_records, *state.analytics_records)
    ]
    if lower is None:
        # Keep the default snapshot representative of a recent, complete window
        # even when the reference platform has been running for a long time.
        unique_times = sorted(set(observed_times))
        lower = unique_times[-limit] if len(unique_times) > limit else min(
            observed_times, default=now_utc()
        )
    upper = upper or (max(observed_times, default=now_utc()) + timedelta(microseconds=1))

    def eligible(record: dict[str, Any]) -> bool:
        at = datetime.fromisoformat(str(record["updated_at"]))
        return (lower is None or at >= lower) and (upper is None or at < upper)

    def project(record: dict[str, Any]) -> dict[str, Any]:
        return {key: record.get(key) for key in SNAPSHOT_FIELDS}

    source = [project(row) for row in state.source_records if eligible(row)]
    processed = [project(row) for row in state.analytics_records if eligible(row)]
    return {
        "window_start": iso(lower) if lower else None,
        "window_end": iso(upper) if upper else None,
        "eligibility": "updated_at in [start,end); all shipments",
        "contract_version": "logistics-v1",
        "source_records": source[:limit],
        "processed_records": processed[:limit],
        "source_total": len(source),
        "processed_total": len(processed),
        "complete": len(source) <= limit and len(processed) <= limit,
        "observed_at": iso(now_utc()),
        "provenance": "synthetic_reference_platform",
    }


@telemetry_app.get("/api/v1/database/health")
def database_health() -> dict[str, Any]:
    try:
        count = state.database_record_count()
        status = "healthy"
    except sqlite3.Error:
        count = 0
        status = "unavailable"
    return {
        "status": status,
        "engine": "sqlite",
        "read_only": True,
        "record_count": count,
        "checked_at": iso(now_utc()),
    }


class FaultRequest(BaseModel):
    name: str | None = Field(
        default=None,
        description="Fault type; null resets the platform to normal operation",
    )
    options: dict[str, object] = Field(default_factory=dict)


class ResetRequest(BaseModel):
    confirm: bool = False


class RevealRequest(BaseModel):
    confirm_after_investigation: bool = False


@controller_app.get("/control/status")
def control_status(
    x_control_token: str | None = Header(default=None),
) -> dict[str, Any]:
    authorize_control(x_control_token)
    with judge.lock:
        judge.require_idle()
        command = read_controller_command()
        active = command.get("name") is not None and not command.get("reset", False)
        return {
            "platform_state": "fault_active" if active else "normal",
            "mode": command.get("mode", "healthy"),
            "command_id": command.get("command_id"),
            "ground_truth_available": active,
            "updated_at": command.get("updated_at"),
        }


@controller_app.get("/", response_class=HTMLResponse)
def challenge_console() -> HTMLResponse:
    return HTMLResponse(CONTROLLER_CONSOLE.with_name("challenge.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY",
                                 "Referrer-Policy": "no-referrer",
                                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"})


@controller_app.get("/legacy", response_class=HTMLResponse)
def controller_console() -> HTMLResponse:
    return HTMLResponse(CONTROLLER_CONSOLE.read_text(encoding="utf-8"))


@controller_app.post("/control/fault")
def control_fault(
    body: FaultRequest, x_control_token: str | None = Header(default=None)
) -> dict[str, Any]:
    authorize_control(x_control_token)
    with judge.lock:
        judge.require_idle()
        if body.name is not None and body.name not in CONTROLLER_FAULTS:
            raise HTTPException(400, "unsupported fault type")
        mode = "healthy" if body.name is None else "selected"
        write_controller_command(body.name, body.options, mode=mode)
        return {
            "accepted": True,
            "platform_state": "normal" if body.name is None else "fault_active",
            "mode": mode,
            "changed_at": iso(now_utc()),
        }


@controller_app.post("/control/random")
def control_random(
    x_control_token: str | None = Header(default=None),
) -> dict[str, Any]:
    authorize_control(x_control_token)
    with judge.lock:
        judge.require_idle()
        selected = secrets.choice(sorted(CONTROLLER_FAULTS))
        write_controller_command(selected, mode="random")
        return {
            "accepted": True,
            "platform_state": "fault_active",
            "mode": "random",
            "changed_at": iso(now_utc()),
        }


@controller_app.post("/control/reveal")
def control_reveal(
    body: RevealRequest,
    x_control_token: str | None = Header(default=None),
) -> dict[str, Any]:
    authorize_control(x_control_token)
    with judge.lock:
        judge.require_idle()
        if not body.confirm_after_investigation:
            raise HTTPException(
                400, "confirm that the NEDQ investigation is complete before reveal"
            )
        command = read_controller_command()
        if command.get("name") is None:
            raise HTTPException(409, "there is no active fault to reveal")
        return {
            "revealed": True,
            "selection_mode": command.get("mode", "selected"),
            "ground_truth": command.get("name"),
            "revealed_at": iso(now_utc()),
        }


@controller_app.post("/control/reset")
def control_reset(
    body: ResetRequest, x_control_token: str | None = Header(default=None)
) -> dict[str, Any]:
    authorize_control(x_control_token)
    with judge.lock:
        judge.require_idle()
        if not body.confirm:
            raise HTTPException(400, "set confirm=true to reset reference data")
        write_controller_command(None, reset=True, mode="reset")
        return {"reset": True, "timestamp": iso(now_utc())}


async def serve() -> None:
    control_path = Path(
        os.environ.get("REFERENCE_CONTROL_FILE", "/tmp/nedq-reference-control.json")
    )
    try:
        control_path.unlink()
    except FileNotFoundError:
        pass
    state._last_controller_command = None
    child_env = dict(os.environ)
    child_env["REFERENCE_CONTROLLER_PROCESS"] = "1"
    controller = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "reference_platform.controller", env=child_env
    )
    api_config = uvicorn.Config(
        telemetry_app,
        host=os.environ.get("REFERENCE_API_HOST", "127.0.0.1"),
        port=int(os.environ.get("REFERENCE_API_PORT", "8100")),
        log_level="info",
    )
    try:
        await uvicorn.Server(api_config).serve()
    finally:
        if controller.returncode is None:
            controller.terminate()
        try:
            await asyncio.wait_for(controller.wait(), timeout=5)
        except TimeoutError:
            controller.kill()
            await controller.wait()
        except asyncio.CancelledError:
            if controller.returncode is None:
                controller.kill()
            with suppress(asyncio.CancelledError):
                await controller.wait()
            raise


if __name__ == "__main__":
    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass
