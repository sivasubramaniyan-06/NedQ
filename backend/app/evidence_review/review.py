"""Compare observations only when their scopes and measurement methods agree."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from itertools import combinations
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvidenceState(StrEnum):
    VERIFIED = "verified"
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    INCOMPLETE = "incomplete"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    INCOMPARABLE = "incomparable"


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    id: str = Field(min_length=1, max_length=160)
    metric: str = Field(min_length=1, max_length=120)
    value: str | int | float | bool | None = None
    source: str | None = Field(default=None, max_length=200)
    stage: str | None = Field(default=None, max_length=120)
    unit: str | None = Field(default=None, max_length=60)
    aggregation: str | None = Field(default=None, max_length=120)
    sampling: str | None = Field(default=None, max_length=120)
    eligibility: str | None = Field(default=None, max_length=300)
    window_start: datetime | None = None
    window_end: datetime | None = None
    observed_at: datetime | None = None
    record_ids: list[str] | None = Field(default=None, max_length=10_000)
    identities_complete: bool = False
    status: Literal["available", "unavailable"] = "available"
    critical: bool = True

    @model_validator(mode="after")
    def check_timestamps(self) -> Observation:
        for value in (self.window_start, self.window_end, self.observed_at):
            if value is not None and value.tzinfo is None:
                raise ValueError("Evidence timestamps require an explicit timezone")
        if self.window_start and self.window_end and self.window_start >= self.window_end:
            raise ValueError("Evidence window must have a positive duration")
        if self.identities_complete and self.record_ids is None:
            raise ValueError("Complete identities require a record ID list")
        return self


class Finding(BaseModel):
    evidence_ids: list[str]
    state: EvidenceState
    reason: str
    blocks_approval: bool


class ReviewResult(BaseModel):
    findings: list[Finding]
    evidence_states: dict[str, EvidenceState]
    blocks_approval: bool
    requested_evidence: list[str]


SCOPE = (
    "source",
    "stage",
    "unit",
    "aggregation",
    "sampling",
    "eligibility",
    "window_start",
    "window_end",
)


def verify_evidence(
    observations: list[Observation], *, now: datetime | None = None, max_age_seconds: float = 900
) -> ReviewResult:
    """Review comparable observations without assuming distinct windows conflict.

    Only observations with matching scope and measurement methods are compared.
    Unknown metadata and incomplete identities are never treated as proof of agreement.
    """
    if len(observations) > 100:
        raise ValueError("At most 100 observations may be reviewed")
    if len({item.id for item in observations}) != len(observations):
        raise ValueError("Evidence IDs must be unique")
    if max_age_seconds <= 0:
        raise ValueError("Maximum evidence age must be positive")
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("Review time requires an explicit timezone")
    findings: list[Finding] = []
    states: dict[str, EvidenceState] = {}
    valid: list[Observation] = []
    requested: list[str] = []

    def add(ids: list[str], state: EvidenceState, reason: str, block: bool) -> None:
        findings.append(
            Finding(evidence_ids=ids, state=state, reason=reason, blocks_approval=block)
        )
        priority = {
            EvidenceState.SUPPORTED: 0,
            EvidenceState.VERIFIED: 1,
            EvidenceState.INCOMPARABLE: 2,
            EvidenceState.INCOMPLETE: 3,
            EvidenceState.STALE: 4,
            EvidenceState.UNAVAILABLE: 5,
            EvidenceState.CONTRADICTED: 6,
        }
        for identifier in ids:
            if identifier not in states or priority[state] > priority[states[identifier]]:
                states[identifier] = state
        if block:
            requested.append(reason)

    for item in observations:
        if item.status == "unavailable":
            add(
                [item.id],
                EvidenceState.UNAVAILABLE,
                f"Evidence {item.id} was unavailable.",
                item.critical,
            )
            continue
        if item.observed_at is not None and (
            (now - item.observed_at).total_seconds() > max_age_seconds or item.observed_at > now
        ):
            add(
                [item.id],
                EvidenceState.STALE,
                f"Evidence {item.id} is outside the accepted freshness range.",
                item.critical,
            )
            continue
        if (
            item.value is None
            or item.observed_at is None
            or any(getattr(item, key) is None or getattr(item, key) == "" for key in SCOPE)
        ):
            add(
                [item.id],
                EvidenceState.INCOMPLETE,
                f"Evidence {item.id} lacks a value or measurement scope.",
                item.critical,
            )
            continue
        valid.append(item)
        add(
            [item.id],
            EvidenceState.SUPPORTED,
            f"Evidence {item.id} has a complete measurement scope.",
            False,
        )

    for left, right in combinations(valid, 2):
        if left.metric != right.metric:
            continue
        differing = [key for key in SCOPE if getattr(left, key) != getattr(right, key)]
        ids = [left.id, right.id]
        if differing:
            add(
                ids,
                EvidenceState.INCOMPARABLE,
                "Observations use different " + ", ".join(differing) + ".",
                left.critical or right.critical,
            )
            continue
        identity_conflict = (
            left.identities_complete
            and right.identities_complete
            and set(left.record_ids or []) != set(right.record_ids or [])
        )
        if left.value != right.value or identity_conflict:
            add(
                ids,
                EvidenceState.CONTRADICTED,
                "Comparable observations disagree in value or complete record identities.",
                True,
            )
        else:
            add(
                ids,
                EvidenceState.VERIFIED,
                "Comparable observations agree within the same measurement scope.",
                False,
            )

    if not observations:
        requested.append("Provide at least one scoped, recent observation.")
    return ReviewResult(
        findings=findings,
        evidence_states=states,
        blocks_approval=not observations or any(item.blocks_approval for item in findings),
        requested_evidence=list(dict.fromkeys(requested)),
    )
