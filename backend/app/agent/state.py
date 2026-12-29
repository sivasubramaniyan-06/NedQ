from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


class Stage(StrEnum):
    QUEUED = "queued"
    VALIDATE_SIGNAL = "validate_signal"
    CLASSIFY_INCIDENT = "classify_incident"
    GATHER_INITIAL_CONTEXT = "gather_initial_context"
    GENERATE_HYPOTHESES = "generate_hypotheses"
    PLAN_NEXT_ACTION = "plan_next_action"
    SELECT_TOOL = "select_tool"
    EXECUTE_TOOL = "execute_tool"
    VERIFY_EVIDENCE = "verify_evidence"
    UPDATE_HYPOTHESES = "update_hypotheses"
    RECONSTRUCT_TIMELINE = "reconstruct_timeline"
    EVALUATE_SUFFICIENCY = "evaluate_sufficiency"
    DIAGNOSE = "diagnose"
    GENERATE_REPORT = "generate_report"
    COMPLETED = "completed"


class RuntimeMode(StrEnum):
    LIVE_AI = "live_ai"
    LOCAL_DIAGNOSTIC = "local_diagnostic"
    HYBRID = "hybrid"
    PROVIDER_UNAVAILABLE = "provider_unavailable"


class HypothesisStatus(StrEnum):
    PROPOSED = "proposed"
    INVESTIGATING = "investigating"
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    INCONCLUSIVE = "inconclusive"
    SELECTED = "selected"


class ConfidenceBand(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class AgentBudget(BaseModel):
    max_tool_calls: int = Field(default=20, ge=1, le=100)
    max_llm_calls: int = Field(default=10, ge=1, le=50)
    max_provider_requests: int = Field(default=20, ge=1, le=100)
    max_model_tokens: int = Field(default=1_000_000, ge=1)
    max_model_input_tokens: int = Field(default=500_000, ge=1)
    max_model_output_tokens: int = Field(default=4096, ge=1, le=32768)
    max_model_cost_usd: float | None = Field(default=None, gt=0)
    model_input_usd_per_million: float | None = Field(default=None, ge=0)
    model_output_usd_per_million: float | None = Field(default=None, ge=0)
    reserved_model_tokens: int = Field(default=0, ge=0)
    reserved_provider_requests: int = Field(default=0, ge=0)
    reserved_model_input_tokens: int = Field(default=0, ge=0)
    reserved_model_cost_usd: float | None = Field(default=None, ge=0)
    provider_retry_count: int = Field(default=2, ge=0, le=3)
    max_duration_seconds: float = Field(default=120, gt=0, le=900)
    max_identical_tool_calls: int = Field(default=2, ge=1, le=10)
    tool_calls: int = Field(default=0, ge=0)
    llm_calls: int = Field(default=0, ge=0)

    @property
    def remaining_tool_calls(self) -> int:
        return max(0, self.max_tool_calls - self.tool_calls)

    @property
    def remaining_llm_calls(self) -> int:
        return max(0, self.max_llm_calls - self.llm_calls)


class Hypothesis(BaseModel):
    id: str = Field(default_factory=lambda: f"hyp-{uuid.uuid4().hex[:10]}")
    description: str = Field(min_length=1, max_length=1000)
    expected_observations: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    related_services: list[str] = Field(default_factory=list)
    status: HypothesisStatus = HypothesisStatus.PROPOSED
    explanation: str = ""


class EvidenceRecord(BaseModel):
    id: str = Field(min_length=1, max_length=160)
    source: str = Field(min_length=1, max_length=500)
    tool: str = Field(min_length=1, max_length=100)
    kind: str = Field(default="observation", max_length=100)
    retrieved_at: str
    observed_at: str | None = None
    summary: str = Field(min_length=1, max_length=2000)
    raw: Any = None
    reliability: float | None = Field(default=None, ge=0, le=1)


class ToolExecution(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""
    hypothesis_id: str | None = None
    status: str = "pending"
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    duration_ms: float | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    error: str | None = None


class InvestigationEvent(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    stage: Stage
    kind: str
    message: str
    created_at: datetime = Field(default_factory=utc_now)
    evidence_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class Diagnosis(BaseModel):
    status: str = "completed"
    symptom: str = ""
    root_cause: str = ""
    confidence_band: ConfidenceBand = ConfidenceBand.INSUFFICIENT_EVIDENCE
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    affected_services: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    causal_chain: list[dict[str, Any]] = Field(default_factory=list)
    explanation: str = ""


class InvestigationState(BaseModel):
    id: str = Field(default_factory=lambda: f"inv-{uuid.uuid4().hex[:8]}")
    signal: dict[str, Any]
    environment: str = "unknown"
    status: str = "queued"
    mode: RuntimeMode = RuntimeMode.LOCAL_DIAGNOSTIC
    service_context: dict[str, Any] = Field(default_factory=dict)
    local_assessment: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[dict[str, Any]] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    tool_history: list[ToolExecution] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    budget: AgentBudget = Field(default_factory=AgentBudget)
    stage: Stage = Stage.QUEUED
    current_question: str = ""
    stop_reason: str | None = None
    diagnosis: Diagnosis | None = None
    events: list[InvestigationEvent] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_evidence_references(self) -> InvestigationState:
        known = {item.id for item in self.evidence}
        for hypothesis in self.hypotheses:
            if (
                not set(hypothesis.supporting_evidence_ids + hypothesis.contradicting_evidence_ids)
                <= known
            ):
                raise ValueError(
                    f"hypothesis {hypothesis.id} references evidence outside the investigation"
                )
        if self.diagnosis:
            refs = set(
                self.diagnosis.supporting_evidence_ids + self.diagnosis.contradicting_evidence_ids
            )
            for step in self.diagnosis.causal_chain:
                refs.update(step.get("evidence_ids", []))
            if not refs <= known:
                raise ValueError("diagnosis references evidence outside the investigation")
        return self

    def context_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
