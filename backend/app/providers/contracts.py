from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConfidenceBand = Literal["high", "medium", "low", "insufficient_evidence"]
HypothesisStatus = Literal[
    "PROPOSED", "INVESTIGATING", "SUPPORTED", "CONTRADICTED", "INCONCLUSIVE", "SELECTED"
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class HypothesisProposal(StrictModel):
    id: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=1200)
    expected_observations: list[str] = Field(default_factory=list, max_length=8)
    supporting_evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    contradicting_evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    missing_evidence: list[str] = Field(default_factory=list, max_length=8)
    related_services: list[str] = Field(default_factory=list, max_length=12)
    status: HypothesisStatus = "PROPOSED"
    decision_explanation: str = Field(default="", max_length=800)


class HypothesisBatch(StrictModel):
    hypotheses: list[HypothesisProposal] = Field(min_length=1, max_length=8)


class ActionDecision(StrictModel):
    decision: Literal["investigate", "stop"]
    tool_name: str | None = Field(default=None, max_length=120)
    arguments: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(min_length=1, max_length=800)
    hypothesis_id: str | None = Field(default=None, max_length=100)

    @field_validator("tool_name")
    @classmethod
    def tool_name_matches_decision(cls, value: str | None, info):
        decision = info.data.get("decision")
        if decision == "investigate" and not value:
            raise ValueError("investigate decisions require a tool name")
        if decision == "stop" and value:
            raise ValueError("stop decisions cannot name a tool")
        return value


class HypothesisUpdate(StrictModel):
    hypothesis_id: str = Field(min_length=1, max_length=100)
    status: HypothesisStatus
    supporting_evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    contradicting_evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    missing_evidence: list[str] = Field(default_factory=list, max_length=8)
    explanation: str = Field(min_length=1, max_length=800)


class EvidenceEvaluation(StrictModel):
    updates: list[HypothesisUpdate] = Field(default_factory=list, max_length=8)


class CausalLink(StrictModel):
    step: Literal[
        "initiating_event",
        "failure_mechanism",
        "affected_component",
        "downstream_impact",
        "observed_signal",
        "uncertain",
    ]
    claim: str = Field(min_length=1, max_length=800)
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    status: Literal["supported", "contradicted", "uncertain"]


class DiagnosisOutput(StrictModel):
    root_cause: str = Field(min_length=1, max_length=1600)
    confidence_band: ConfidenceBand
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    affected_services: list[str] = Field(default_factory=list, max_length=20)
    supporting_evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    contradicting_evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    missing_information: list[str] = Field(default_factory=list, max_length=12)
    causal_chain: list[CausalLink] = Field(default_factory=list, max_length=8)


class ProviderUsage(StrictModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    requests: int = Field(default=0, ge=0)
    failed_requests: int = Field(default=0, ge=0)
    latency_ms_total: float = Field(default=0, ge=0)
    latency_samples: int = Field(default=0, ge=0)
    last_latency_ms: float | None = Field(default=None, ge=0)
    last_request_success: bool | None = None


class ProviderHealth(StrictModel):
    state: Literal["live_ai", "local_diagnostic", "hybrid", "provider_unavailable"]
    provider: str
    model: str | None = None
    configured: bool
    reachable: bool | None = None
    reason: str | None = None
    verification_status: Literal[
        "unconfigured",
        "configured",
        "connected",
        "inference_verified",
        "degraded",
        "unavailable",
        "verification_expired",
    ] | None = None
    last_verified_at: str | None = None
    last_inference_at: str | None = None
    last_latency_ms: float | None = None
    last_error: str | None = None


T = TypeVar("T")


class ProviderResult(StrictModel, Generic[T]):
    value: T
    usage: ProviderUsage
    provider: str
    model: str | None = None
