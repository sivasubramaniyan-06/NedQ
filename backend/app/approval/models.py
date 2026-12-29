"""Typed records for advisory planning and human decisions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.connectors.reference import redact


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RemediationOption(Record):
    id: str
    title: str
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    side_effects: list[str] = Field(default_factory=list)
    validation: list[str] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)
    rollback_triggers: list[str] = Field(default_factory=list)
    rollback_considerations: list[str] = Field(default_factory=list)
    simulation_operation: str | None = None


class CriticFinding(Record):
    severity: Literal["info", "warning", "critical"]
    description: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list)


class CriticReview(Record):
    status: Literal["accepted", "rejected", "needs_evidence", "unavailable"] = "unavailable"
    findings: list[CriticFinding] = Field(default_factory=list)
    critical_contradictions: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    mode: str = "unavailable"
    model: str | None = None


class ApprovalDecision(Record):
    action: Literal["approve", "reject", "request_revision"]
    reviewer: str = Field(min_length=1, max_length=120)
    comment: str = Field(default="", max_length=2000)
    created_at: str = Field(default_factory=utc_now)


class DecisionInput(Record):
    version: int = Field(ge=1)
    action: Literal["approve", "reject", "request_revision"]
    reviewer: str = Field(min_length=1, max_length=120)
    comment: str = Field(default="", max_length=2000)

    @field_validator("reviewer", "comment")
    @classmethod
    def mask_secrets(cls, value: str) -> str:
        return redact(value)


class PackageInput(Record):
    investigation_id: str = Field(min_length=1, max_length=120)


class ApprovalPackage(Record):
    id: str
    version: int = Field(ge=1)
    created_at: str = Field(default_factory=utc_now)
    incident_id: str
    investigation_id: str
    source_digest: str
    summary: str
    severity: str
    failure_domain: str
    affected_services: list[str]
    timeline: list[dict[str, Any]]
    root_cause: str
    causal_chain: list[dict[str, Any]]
    confidence: str
    supporting_evidence: list[dict[str, Any]]
    contradicting_evidence: list[dict[str, Any]]
    missing_information: list[str]
    hypotheses: list[dict[str, Any]]
    options: list[RemediationOption]
    recommended_option_id: str | None
    recommendation_justification: str
    business_impact: dict[str, Any]
    simulations: list[dict[str, Any]]
    critic: CriticReview
    usage: dict[str, Any]
    semantic_integrity: dict[str, Any] | None = None
    historical_incidents: list[dict[str, Any]] = Field(default_factory=list)
    counterevidence: list[dict[str, Any]] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    investigation_trace: list[dict[str, Any]] = Field(default_factory=list)
    usage_declaration: str = "NEDQ is advisory only. Model and tool use are reported from the investigation record. Approval does not execute changes."
    status: Literal["pending", "blocked", "approved", "rejected", "revision_requested"]
    blockers: list[str]
    decisions: list[ApprovalDecision] = Field(default_factory=list)
    revision_feedback: str | None = None


class RevisionInput(Record):
    version: int = Field(ge=1)
    reviewer: str = Field(min_length=1, max_length=120)
    comment: str = Field(min_length=1, max_length=2000)

    @field_validator("reviewer", "comment")
    @classmethod
    def mask_secrets(cls, value: str) -> str:
        return redact(value)
