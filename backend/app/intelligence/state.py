"""Typed descriptions and persisted execution state for investigation specialists."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal[
    "detection",
    "log_investigation",
    "data_quality",
    "dependency_impact",
    "root_cause",
    "remediation_planning",
    "simulation",
    "independent_critic",
    "approval_package",
    "semantic_integrity",
    "incident_memory",
]
Status = Literal[
    "waiting",
    "running",
    "collecting_evidence",
    "completed",
    "blocked",
    "failed",
    "skipped",
    "cancelled",
]


class SpecialistSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    input_schema: str
    output_schema: str
    permissions: tuple[str, ...] = ("evidence.read",)
    tools: tuple[str, ...] = ()
    max_tool_calls: int = Field(default=0, ge=0)
    max_model_calls: int = Field(default=0, ge=0)


SPECS: dict[Role, SpecialistSpec] = {
    "semantic_integrity": SpecialistSpec(
        input_schema="Complete, bounded snapshot",
        output_schema="SemanticReport",
        permissions=("target.read", "evidence.read"),
        tools=("get_record_snapshot",),
        max_tool_calls=1,
    ),
    "incident_memory": SpecialistSpec(
        input_schema="Sanitized diagnosis and supported options",
        output_schema="Reviewed historical leads",
        permissions=("memory.read",),
        tools=("lookup_leads",),
        max_tool_calls=1,
    ),
    "detection": SpecialistSpec(
        input_schema="Signal and scoped telemetry", output_schema="Incident classification"
    ),
    "log_investigation": SpecialistSpec(
        input_schema="Retrieved log and deployment evidence",
        output_schema="Log observations",
        tools=(
            "read_application_logs",
            "get_pipeline_errors",
            "get_recent_deployments",
            "get_pipeline_runs",
        ),
        max_tool_calls=20,
    ),
    "data_quality": SpecialistSpec(
        input_schema="Retrieved data observations",
        output_schema="Data mismatches",
        tools=(
            "reconcile_records",
            "get_record_counts",
            "get_record_snapshot",
            "inspect_data_quality",
            "check_data_freshness",
            "inspect_database_schema",
            "compare_schema_versions",
            "compare_time_windows",
        ),
        max_tool_calls=20,
    ),
    "dependency_impact": SpecialistSpec(
        input_schema="Retrieved dependencies and counts",
        output_schema="Impact categories",
        tools=("get_service_dependencies", "get_service_health"),
        max_tool_calls=20,
    ),
    "root_cause": SpecialistSpec(
        input_schema="Signal, hypotheses and evidence",
        output_schema="Diagnosis",
        tools=("registered target.read tools",),
        permissions=("target.read", "evidence.read"),
        max_tool_calls=20,
        max_model_calls=10,
    ),
    "remediation_planning": SpecialistSpec(
        input_schema="Diagnosis and evidence", output_schema="Remediation options"
    ),
    "simulation": SpecialistSpec(
        input_schema="Snapshot and registered operation",
        output_schema="SimulationResult",
        permissions=("evidence.read", "simulation.isolated"),
        tools=("duckdb_simulate",),
        max_tool_calls=8,
    ),
    "independent_critic": SpecialistSpec(
        input_schema="Diagnosis, evidence and simulation",
        output_schema="CriticReview",
        permissions=("evidence.read",),
        max_model_calls=1,
    ),
    "approval_package": SpecialistSpec(
        input_schema="Reviewed advisory",
        output_schema="ApprovalPackage",
        permissions=("evidence.read", "advisory.persist"),
    ),
}


class AgentExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role
    status: Status = "waiting"
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: float | None = None
    tools: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    tool_calls: int = 0
    llm_calls: int = 0
    retries: int = 0
    summary: str = "Awaiting input."
    model: str | None = None
    token_usage: dict[str, int | None] = Field(default_factory=dict)
    model_latency_ms: float | None = None
    output: dict[str, Any] = Field(default_factory=dict)
    spec: SpecialistSpec


class IntelligenceState(BaseModel):
    investigation_id: str
    status: Literal["running", "investigated", "reviewing", "review_ready", "blocked"]
    agents: list[AgentExecution]
    events: list[dict[str, Any]] = Field(default_factory=list)
    impact: dict[str, Any] = Field(default_factory=dict)
