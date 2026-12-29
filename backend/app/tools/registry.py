"""Typed allowlisted read-only investigation tools.

Tool arguments never contain a destination URL. Every HTTP request is delegated to
the configured ReferenceConnector and each tool is mapped to a fixed GET route.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.config import settings
from app.connectors.reference import ReferenceConnector, redact

ToolStatus = Literal["ok", "unavailable", "error"]
MAX_OUTPUT_BYTES = 24_000
MAX_LIMIT = 100
PIPELINE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServiceArgs(ToolInput):
    service: str | None = Field(default=None, min_length=1, max_length=120)


class WindowArgs(ServiceArgs):
    start: datetime | None = None
    end: datetime | None = None
    limit: int = Field(default=100, ge=1, le=MAX_LIMIT)
    cursor: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def check_window(self) -> WindowArgs:
        if self.start and self.end and self.start > self.end:
            raise ValueError("start must be earlier than or equal to end")
        return self


class SnapshotArgs(ToolInput):
    start: datetime | None = None
    end: datetime | None = None
    limit: int = Field(default=500, ge=1, le=1000)

    @model_validator(mode="after")
    def check_window(self) -> SnapshotArgs:
        if self.start and self.end and self.start >= self.end:
            raise ValueError("start must precede end")
        return self


class PipelineArgs(ToolInput):
    pipeline_id: str = Field(default="shipment-analytics", min_length=1, max_length=128)
    start: datetime | None = None
    end: datetime | None = None
    limit: int = Field(default=100, ge=1, le=MAX_LIMIT)
    cursor: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def check_window_and_id(self) -> PipelineArgs:
        if not PIPELINE_ID_RE.fullmatch(self.pipeline_id):
            raise ValueError("pipeline_id contains unsupported characters")
        if self.start and self.end and self.start > self.end:
            raise ValueError("start must be earlier than or equal to end")
        return self


class EvidenceConsistencyArgs(ToolInput):
    evidence_ids: list[str] = Field(min_length=1, max_length=100)
    claim: str = Field(min_length=1, max_length=1000)


class ToolEvidence(BaseModel):
    id: str
    source: str
    tool: str
    kind: str
    retrieved_at: str
    query: dict[str, Any] = Field(default_factory=dict)
    summary: str
    raw: Any


class ToolResult(BaseModel):
    tool_name: str
    status: ToolStatus
    data: dict[str, Any] | list[Any] | None = None
    evidence: ToolEvidence | None = None
    duration_ms: int = 0
    error_code: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[ToolInput]
    output_model: type[ToolResult]
    capabilities: tuple[str, ...]
    timeout_seconds: float = 4.0
    max_output_bytes: int = MAX_OUTPUT_BYTES
    required_permissions: tuple[str, ...] = ("target.read",)
    supported_connectors: tuple[str, ...] = ("reference_http",)

    def provider_schema(self) -> dict[str, Any]:
        """Return OpenAI Chat Completions function-tool JSON for structured calling."""
        schema = self.input_model.model_json_schema()
        schema.pop("title", None)

        def make_strict(node: Any) -> None:
            if not isinstance(node, dict):
                return
            node.pop("title", None)
            node.pop("default", None)
            node.pop("examples", None)
            properties = node.get("properties")
            if isinstance(properties, dict):
                node["required"] = list(properties)
                node["additionalProperties"] = False
                for value in properties.values():
                    make_strict(value)
            for key in ("items", "anyOf", "allOf", "oneOf"):
                child = node.get(key)
                if isinstance(child, dict):
                    make_strict(child)
                elif isinstance(child, list):
                    for entry in child:
                        make_strict(entry)

        make_strict(schema)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
                "strict": True,
            },
        }


SPECS: dict[str, ToolSpec] = {
    "get_record_snapshot": ToolSpec(
        "get_record_snapshot",
        "Read a bounded authorised synthetic source and processed record snapshot with identical eligibility.",
        SnapshotArgs,
        ToolResult,
        ("record_snapshot",),
        max_output_bytes=2_097_152,
    ),
    "get_service_health": ToolSpec(
        "get_service_health",
        "Read health for the configured service or all services.",
        ServiceArgs,
        ToolResult,
        ("service_health",),
    ),
    "get_service_dependencies": ToolSpec(
        "get_service_dependencies",
        "Read configured service dependency edges.",
        ServiceArgs,
        ToolResult,
        ("service_dependencies",),
    ),
    "get_service_metrics": ToolSpec(
        "get_service_metrics",
        "Read latency, availability, error rate, and freshness metrics.",
        WindowArgs,
        ToolResult,
        ("service_metrics",),
    ),
    "get_error_rates": ToolSpec(
        "get_error_rates",
        "Read service error-rate metrics for the requested window.",
        WindowArgs,
        ToolResult,
        ("service_metrics",),
    ),
    "read_application_logs": ToolSpec(
        "read_application_logs",
        "Read sanitised structured application logs for a service and time window.",
        WindowArgs,
        ToolResult,
        ("application_logs",),
    ),
    "get_pipeline_status": ToolSpec(
        "get_pipeline_status",
        "Read pipeline state for the configured system.",
        ServiceArgs,
        ToolResult,
        ("pipeline_status",),
    ),
    "get_pipeline_runs": ToolSpec(
        "get_pipeline_runs",
        "Read pipeline run history for an approved pipeline ID.",
        PipelineArgs,
        ToolResult,
        ("pipeline_runs",),
    ),
    "get_pipeline_errors": ToolSpec(
        "get_pipeline_errors",
        "Read structured errors from an approved pipeline's runs.",
        PipelineArgs,
        ToolResult,
        ("pipeline_errors",),
    ),
    "inspect_database_schema": ToolSpec(
        "inspect_database_schema",
        "Read the current schema description exposed by the target.",
        ServiceArgs,
        ToolResult,
        ("database_schema",),
    ),
    "compare_schema_versions": ToolSpec(
        "compare_schema_versions",
        "Read schema version history for the requested time window.",
        WindowArgs,
        ToolResult,
        ("schema_history",),
    ),
    "get_record_counts": ToolSpec(
        "get_record_counts",
        "Read source and processed record counts and reconciliation totals.",
        WindowArgs,
        ToolResult,
        ("record_reconciliation",),
    ),
    "reconcile_records": ToolSpec(
        "reconcile_records",
        "Read source-to-analytics record reconciliation for an equivalent time window.",
        WindowArgs,
        ToolResult,
        ("record_reconciliation",),
    ),
    "check_data_freshness": ToolSpec(
        "check_data_freshness",
        "Read observed data freshness and last successful processing metadata.",
        ServiceArgs,
        ToolResult,
        ("data_quality",),
    ),
    "inspect_data_quality": ToolSpec(
        "inspect_data_quality",
        "Read platform data quality and completeness observations.",
        WindowArgs,
        ToolResult,
        ("data_quality",),
    ),
    "get_recent_deployments": ToolSpec(
        "get_recent_deployments",
        "Read recent deployment metadata for an optional service.",
        WindowArgs,
        ToolResult,
        ("deployments",),
    ),
    "compare_time_windows": ToolSpec(
        "compare_time_windows",
        "Compare analytics summary counts across two explicitly bounded time windows.",
        ToolInput,
        ToolResult,
        ("analytics_summary",),
    ),
    "verify_evidence_consistency": ToolSpec(
        "verify_evidence_consistency",
        "Check that cited evidence IDs exist in this investigation and compare their source/time coverage.",
        EvidenceConsistencyArgs,
        ToolResult,
        ("local_evidence_context",),
        supported_connectors=("local",),
    ),
}

DEFAULT_CAPABILITIES = frozenset(
    capability for spec in SPECS.values() for capability in spec.capabilities
)


def available_tools(capabilities: set[str] | frozenset[str] | None = None) -> list[ToolSpec]:
    """Return only registered tools whose required capabilities are available.

    `None` represents the built-in reference connector contract. A connected system
    should pass its discovered capability set to omit unsupported tools.
    """
    available = DEFAULT_CAPABILITIES if capabilities is None else frozenset(capabilities)
    return [spec for spec in SPECS.values() if set(spec.capabilities).issubset(available)]


def _params(arguments: BaseModel, *, omit: set[str] | None = None) -> dict[str, Any]:
    omitted = omit or set()
    values = arguments.model_dump(mode="json", exclude_none=True)
    return {key: value for key, value in values.items() if key not in omitted}


def _window_params(arguments: WindowArgs) -> dict[str, Any]:
    result = _params(arguments)
    if arguments.start:
        result["start"] = _utc(arguments.start)
    if arguments.end:
        result["end"] = _utc(arguments.end)
    return result


def _utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _safe_payload(data: Any, max_bytes: int) -> tuple[Any, bool]:
    clean = redact(data)
    encoded = json.dumps(clean, ensure_ascii=True, default=str)
    if len(encoded.encode("utf-8")) <= max_bytes:
        return clean, False
    return {"truncated": True, "sanitised_json_preview": encoded[: max_bytes // 2]}, True


def _history_repeats(name: str, args: dict[str, Any], history: Any) -> int:
    if not isinstance(history, list):
        return 0
    spec = SPECS[name]
    canonical = json.dumps(
        spec.input_model.model_validate(args).model_dump(mode="json", exclude_none=True),
        sort_keys=True,
    )
    repeats = 0
    for entry in history:
        if not isinstance(entry, dict) or entry.get("tool_name", entry.get("name")) != name:
            continue
        try:
            previous = spec.input_model.model_validate(entry.get("arguments", {})).model_dump(
                mode="json", exclude_none=True
            )
        except ValidationError:
            continue
        if json.dumps(previous, sort_keys=True) == canonical:
            repeats += 1
    return repeats


async def _fetch(
    connector: ReferenceConnector, path: str, query: dict[str, Any], spec: ToolSpec
) -> ToolResult:
    started = time.perf_counter()
    try:
        async with asyncio.timeout(spec.timeout_seconds):
            response = await connector.get(path, params=query)
    except TimeoutError:
        return ToolResult(
            tool_name=spec.name,
            status="error",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code="timeout",
            message="The approved telemetry source did not respond before the tool timeout.",
        )
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        unavailable = status in {404, 405, 501}
        return ToolResult(
            tool_name=spec.name,
            status="unavailable" if unavailable else "error",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code=f"http_{status}",
            message="The approved telemetry endpoint is unavailable."
            if unavailable
            else "The approved telemetry request failed.",
        )
    except (httpx.HTTPError, ValueError) as exc:
        return ToolResult(
            tool_name=spec.name,
            status="error",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code=type(exc).__name__,
            message="The approved telemetry source could not be reached.",
        )
    data, truncated = _safe_payload(response["data"], spec.max_output_bytes)
    source = response["source"]
    retrieved_at = response["retrieved_at"]
    serial = json.dumps(data, sort_keys=True, default=str)
    evidence_id = "ev-" + hashlib.sha256((spec.name + source + serial).encode()).hexdigest()[:16]
    query_summary = (
        ", ".join(f"{key}={value}" for key, value in sorted(query.items())) or "unfiltered read"
    )
    evidence = ToolEvidence(
        id=evidence_id,
        source=source,
        tool=spec.name,
        kind=spec.name,
        retrieved_at=retrieved_at,
        query=query,
        summary=f"Retrieved {spec.name.replace('_', ' ')} ({query_summary})."
        + (" Output was truncated to the configured size limit." if truncated else ""),
        raw=data,
    )
    return ToolResult(
        tool_name=spec.name,
        status="ok",
        data=data,
        evidence=evidence,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def _local_evidence_consistency(
    spec: ToolSpec, args: EvidenceConsistencyArgs, context: dict[str, Any], duration_ms: int
) -> ToolResult:
    evidence_rows = context.get("evidence", [])
    if not isinstance(evidence_rows, list):
        evidence_rows = []
    by_id = {
        row.get("id"): row
        for row in evidence_rows
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    found = [identifier for identifier in args.evidence_ids if identifier in by_id]
    missing = [identifier for identifier in args.evidence_ids if identifier not in by_id]
    sources = sorted({str(by_id[item].get("source", "unknown")) for item in found})
    times = sorted(
        str(by_id[item].get("retrieved_at", ""))
        for item in found
        if by_id[item].get("retrieved_at")
    )
    data = {
        "claim": args.claim,
        "valid": bool(found) and not missing,
        "found_evidence_ids": found,
        "unknown_evidence_ids": missing,
        "distinct_sources": len(sources),
        "sources": sources,
        "earliest_retrieved_at": times[0] if times else None,
        "latest_retrieved_at": times[-1] if times else None,
        "claim_support_assessment": "Evidence membership and source/time coverage were checked; semantic support still requires hypothesis-level evaluation.",
    }
    serial = json.dumps(data, sort_keys=True)
    ev = ToolEvidence(
        id="ev-" + hashlib.sha256((spec.name + serial).encode()).hexdigest()[:16],
        source="nedq://current-investigation",
        tool=spec.name,
        kind="evidence_consistency",
        retrieved_at=datetime.now(UTC).isoformat(),
        query={"evidence_ids": args.evidence_ids},
        summary="Checked the existence and source/time coverage of cited evidence in this investigation.",
        raw=redact(data),
    )
    return ToolResult(
        tool_name=spec.name, status="ok", data=data, evidence=ev, duration_ms=duration_ms
    )


async def execute(name: str, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
    """Validate, budget and run one named tool. Only static allowlisted GET routes are callable."""
    spec = SPECS.get(name)
    if spec is None:
        return ToolResult(
            tool_name=str(name)[:120],
            status="unavailable",
            error_code="unknown_tool",
            message="Tool is not registered.",
        )
    started = time.perf_counter()
    try:
        args = spec.input_model.model_validate(arguments)
    except ValidationError:
        return ToolResult(
            tool_name=name,
            status="error",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code="invalid_arguments",
            message="Tool arguments did not match the registered input schema.",
        )
    target_capabilities = context.get("capabilities")
    if target_capabilities is not None and not set(spec.capabilities).issubset(
        set(target_capabilities)
    ):
        return ToolResult(
            tool_name=name,
            status="unavailable",
            error_code="unsupported_capability",
            message="The configured target does not advertise this tool capability.",
        )
    supplied_permissions = context.get("permissions")
    permissions = {"target.read"} if supplied_permissions is None else set(supplied_permissions)
    if not set(spec.required_permissions).issubset(permissions):
        return ToolResult(
            tool_name=name,
            status="error",
            error_code="permission_denied",
            message="The current target permission set does not allow this read operation.",
        )
    repeat_count = _history_repeats(
        name, args.model_dump(mode="json", exclude_none=True), context.get("tool_history")
    )
    repeat_limit = int(context.get("max_repeated_tool_calls", settings.max_repeated_tool_calls))
    if repeat_count >= repeat_limit:
        return ToolResult(
            tool_name=name,
            status="error",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code="duplicate_call_limit",
            message="This identical read-only tool call has already been made twice in the current investigation.",
        )
    if name == "verify_evidence_consistency":
        return _local_evidence_consistency(
            spec, args, context, int((time.perf_counter() - started) * 1000)
        )  # type: ignore[arg-type]
    connector = context.get("connector")
    if connector is None:
        connector = ReferenceConnector()
    if not isinstance(connector, ReferenceConnector):
        return ToolResult(
            tool_name=name,
            status="error",
            error_code="invalid_connector",
            message="The target connector was not an approved ReferenceConnector.",
        )

    if name == "get_record_snapshot":
        query = _params(args)
        path = "/api/v1/shipments/snapshot"
    elif name == "get_service_health":
        query = _params(args)
        path = "/api/v1/services"
    elif name == "get_service_dependencies":
        query = _params(args)
        path = "/api/v1/dependencies"
    elif name in {"get_service_metrics", "get_error_rates"}:
        query = _window_params(args)
        path = "/api/v1/metrics"
    elif name == "read_application_logs":
        query = _window_params(args)
        path = "/api/v1/logs"
    elif name == "get_pipeline_status":
        query = _params(args)
        path = "/api/v1/pipelines"
    elif name in {"get_pipeline_runs", "get_pipeline_errors"}:
        query = _params(args, omit={"pipeline_id"})
        path = f"/api/v1/pipelines/{args.pipeline_id}/{'runs' if name == 'get_pipeline_runs' else 'errors'}"
    elif name == "inspect_database_schema":
        query = _params(args)
        path = "/api/v1/schema"
    elif name == "compare_schema_versions":
        query = _window_params(args)
        path = "/api/v1/schema/history"
    elif name in {"get_record_counts", "reconcile_records"}:
        query = _params(args, omit={"service", "limit", "cursor"})
        path = "/api/v1/shipments/reconciliation"
    elif name in {"check_data_freshness", "inspect_data_quality"}:
        query = _params(args) if name == "check_data_freshness" else _window_params(args)
        path = "/api/v1/data-quality"
    elif name == "get_recent_deployments":
        query = _window_params(args)
        path = "/api/v1/deployments"
    elif name == "compare_time_windows":
        # This tool has a special typed window input defined below.
        query = {}
        path = "/api/v1/analytics/summary"
    else:
        return ToolResult(
            tool_name=name,
            status="unavailable",
            error_code="unsupported_tool",
            message="This tool is registered without an executable connector mapping.",
        )

    if name == "compare_time_windows":
        try:
            compare_args = CompareTimeWindowsArgs.model_validate(arguments)
        except ValidationError:
            return ToolResult(
                tool_name=name,
                status="error",
                error_code="invalid_arguments",
                message="Tool arguments did not match the registered input schema.",
            )
        left = await _fetch(
            connector,
            path,
            {"start": _utc(compare_args.start), "end": _utc(compare_args.end)},
            spec,
        )
        if left.status != "ok":
            return left
        right = await _fetch(
            connector,
            path,
            {"start": _utc(compare_args.compare_start), "end": _utc(compare_args.compare_end)},
            spec,
        )
        if right.status != "ok":
            return right
        data = {
            "current_window": left.data,
            "comparison_window": right.data,
            "current": {"start": _utc(compare_args.start), "end": _utc(compare_args.end)},
            "comparison": {
                "start": _utc(compare_args.compare_start),
                "end": _utc(compare_args.compare_end),
            },
        }
        evidence = ToolEvidence(
            id="ev-"
            + hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[
                :16
            ],
            source=f"{connector.base_url}/api/v1/analytics/summary",
            tool=name,
            kind=name,
            retrieved_at=datetime.now(UTC).isoformat(),
            query={"current": data["current"], "comparison": data["comparison"]},
            summary="Compared retrieved analytics summaries over the two requested windows.",
            raw=data,
        )
        return ToolResult(
            tool_name=name,
            status="ok",
            data=data,
            evidence=evidence,
            duration_ms=left.duration_ms + right.duration_ms,
        )
    return await _fetch(connector, path, query, spec)


class CompareTimeWindowsArgs(ToolInput):
    start: datetime
    end: datetime
    compare_start: datetime
    compare_end: datetime

    @model_validator(mode="after")
    def check_windows(self) -> CompareTimeWindowsArgs:
        if self.start > self.end or self.compare_start > self.compare_end:
            raise ValueError("each time window start must be before its end")
        if self.start < self.compare_end and self.compare_start < self.end:
            raise ValueError("time windows must not overlap")
        return self


# Use a real schema for provider calls rather than an untyped object.
SPECS["compare_time_windows"] = ToolSpec(
    "compare_time_windows",
    "Compare two non-overlapping analytics time windows using the same aggregate endpoint.",
    CompareTimeWindowsArgs,
    ToolResult,
    ("analytics_summary",),
)
