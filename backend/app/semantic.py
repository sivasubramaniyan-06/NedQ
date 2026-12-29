"""Versioned, exact checks for a bounded shipment snapshot. No I/O or model calls."""

from __future__ import annotations

import hashlib
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from app.simulation.twin import Snapshot

VERSION = "logistics-v1"
CITIES = {"north": "Delhi", "south": "Chennai", "east": "Kolkata", "west": "Mumbai"}
TRANSITIONS = {"pending": "in_transit", "in_transit": "delivered"}
Row = dict[str, Any]


class Rule(BaseModel):
    model_config = ConfigDict(frozen=True)
    rule_id: str
    description: str
    required_fields: tuple[str, ...]
    applicability: str = VERSION
    comparison: str = "exact"
    threshold: float = 0
    severity: str = "high"
    evidence: str = "Complete time-aligned snapshot with unique matched shipment IDs"
    validation: str = "Recompute the expected value independently from source columns"


def rule(identifier: str, description: str, *fields: str, method: str = "exact") -> Rule:
    return Rule(
        rule_id=identifier, description=description, required_fields=fields, comparison=method
    )


RULES = {
    "region": rule("R01", "Regional assignment changed", "region"),
    "destination": rule(
        "R02",
        "Destination mapping differs from the source region",
        "region",
        "destination",
        method="region lookup",
    ),
    "origin": rule(
        "R03", "Origin changed or route endpoints were swapped", "origin", "destination"
    ),
    "amount_inr": rule(
        "R04",
        "Currency conversion differs from the contracted INR amount",
        "amount_usd",
        method="USD × 83 rounded to cents",
    ),
    "weight_lb": rule(
        "R05",
        "Weight conversion differs from contracted pounds",
        "weight_kg",
        method="kg × 2.2046226218 rounded to hundredths",
    ),
    "weight_kg": rule(
        "R06", "Invalid weight or change in kilograms", "weight_kg", method="positive and equal"
    ),
    "status": rule(
        "R07",
        "Status violates the shipment transition contract",
        "previous_status",
        "status",
        method="successor lookup",
    ),
    "unit_price": rule("R08", "Unexpected unit price", "unit_price"),
    "delivered_at": rule(
        "R09",
        "Delivery timestamp changed or violates shipment chronology",
        "status",
        "dispatched_at",
        "delivered_at",
        method="UTC instant or null",
    ),
    "total_price": rule(
        "R10",
        "Incorrect aggregation of line total",
        "quantity",
        "unit_price",
        method="quantity × price rounded to cents",
    ),
    "quantity": rule("R11", "Unexpected quantity", "quantity"),
    "amount_usd": rule("R12", "Unexpected base currency amount", "amount_usd"),
    "previous_status": rule("R13", "Unexpected previous shipment state", "previous_status"),
    "dispatched_at": rule(
        "R14", "Incorrect dispatch timestamp", "dispatched_at", method="UTC instant"
    ),
}
DRIFT = Rule(
    rule_id="D01",
    description="Categorical distribution changed",
    required_fields=("region", "destination", "status"),
    comparison="absolute percentage point shift",
    threshold=5,
    severity="warning",
    validation="Compare category counts across the full cohorts. Drift alone does not establish corruption.",
)
REGISTRY = {VERSION: (*RULES.values(), DRIFT)}


class Example(BaseModel):
    record: str
    expected: Any
    observed: Any


class Finding(BaseModel):
    rule_id: str
    description: str
    field: str
    severity: str
    affected_records: int
    examples: list[Example]
    evidence_ids: list[str]


class Distribution(BaseModel):
    field: str
    category: str
    source_count: int
    processed_count: int
    change_pp: float


class SemanticReport(BaseModel):
    status: Literal["violations", "verified", "suspicious", "unavailable"] = "unavailable"
    contract_version: str | None = None
    source_count: int | None = None
    processed_count: int | None = None
    count_match: bool | None = None
    identity_match: bool | None = None
    affected_records: int | None = None
    affected_percent: float | None = None
    affected_fields: list[str] = Field(default_factory=list)
    affected_regions: dict[str, int] = Field(default_factory=dict)
    distribution: list[Distribution] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: str = "insufficient_evidence"
    uncertainty: list[str] = Field(default_factory=list)
    observed_at: datetime | None = None


def instant(value: Any) -> datetime | None:
    try:
        result = datetime.fromisoformat(str(value))
        return result if result.tzinfo else None
    except (ValueError, OverflowError):
        return None


def aligned(snapshot: Snapshot) -> bool:
    return (
        snapshot.complete
        and bool(snapshot.source_records)
        and len(snapshot.source_records) == snapshot.source_total
        and len(snapshot.processed_records) == snapshot.processed_total
        and all(
            (stamp := instant(r.updated_at))
            and snapshot.window_start <= stamp < snapshot.window_end
            for r in (*snapshot.source_records, *snapshot.processed_records)
        )
    )


def number(value: Any) -> bool:
    return type(value) in (float, int) and 0 <= value <= 1e12 and math.isfinite(value)


def expected_values(row: Row) -> Row | None:
    """Reject ambiguous input. Derived output columns need not exist upstream."""
    region, prior, status = row.get("region"), row.get("previous_status"), row.get("status")
    weight, usd, price, qty = (
        row.get(k) for k in ("weight_kg", "amount_usd", "unit_price", "quantity")
    )
    dispatched, delivered = instant(row.get("dispatched_at")), instant(row.get("delivered_at"))
    if (
        region not in CITIES
        or CITIES[region] != row.get("destination")
        or row.get("origin") not in CITIES.values()
        or row.get("origin") == row["destination"]
        or not all(map(number, (weight, usd, price, qty)))
        or weight <= 0
        or type(qty) != int
        or qty <= 0
        or prior not in TRANSITIONS
        or TRANSITIONS[prior] != status
        or not dispatched
        or "delivered_at" not in row
        or (status == "delivered" and (not delivered or delivered < dispatched))
        or (status != "delivered" and row.get("delivered_at") is not None)
    ):
        return None
    return {
        **{name: row.get(name) for name in RULES},
        "weight_lb": round(weight * 2.2046226218, 2),
        "amount_inr": round(usd * 83, 2),
        "total_price": round(qty * price, 2),
    }


def safe_value(value: Any) -> Any:
    if value is None or type(value) in (float, int):
        return value
    if value in (*CITIES, *CITIES.values(), *TRANSITIONS, "delivered", "cancelled"):
        return value
    stamp = instant(value)
    return stamp.isoformat() if stamp else "[redacted]"


@dataclass
class Comparison:
    # Keys stay internal. Only pseudonyms are used for examples in the report.
    errors: dict[tuple[str, str], tuple[Any, Any]] = field(default_factory=dict)
    unknown: set[str] = field(default_factory=set)
    regions: dict[str, str] = field(default_factory=dict)

    @property
    def affected(self) -> set[str]:
        return {key for key, _ in self.errors}


def compare(source: list[Row], output: list[Row]) -> Comparison:
    result = Comparison()
    a, b = (Counter(r.get("shipment_id") for r in rows) for rows in (source, output))
    by_id = {r.get("shipment_id"): r for r in output}
    for row in source:
        key = row.get("shipment_id")
        if not key or a[key] != 1 or b[key] > 1:
            result.unknown.add(key or "")
            continue
        expected = expected_values(row)
        if expected is None:
            result.unknown.add(key)
            continue
        if not b[key]:
            continue
        target = by_id[key]
        result.regions[key] = row["region"]
        for name, value in expected.items():
            observed = target.get(name)
            equal = observed == value and type(observed) is not bool
            if name.endswith("_at") and value is not None:
                equal = instant(observed) == instant(value)
            if not equal or name not in target:
                result.errors[key, name] = (value, observed if name in target else "[absent]")
    return result


def report(snapshot: Snapshot | None) -> SemanticReport:
    if snapshot is None:
        return SemanticReport(uncertainty=["No valid registered shipment snapshot is available."])
    result = SemanticReport(
        contract_version=snapshot.contract_version,
        source_count=snapshot.source_total,
        processed_count=snapshot.processed_total,
        count_match=snapshot.source_total == snapshot.processed_total,
        evidence_ids=snapshot.evidence_ids,
        observed_at=snapshot.observed_at,
    )
    if not aligned(snapshot):
        result.uncertainty.append(
            "Incomplete or empty snapshot, inconsistent totals or timestamps outside the query window."
        )
        return result
    source, output = (
        [r.model_dump() for r in rows]
        for rows in (snapshot.source_records, snapshot.processed_records)
    )
    a, b = (Counter(r["shipment_id"] for r in rows) for rows in (source, output))
    result.identity_match = bool(a == b and all(k and v == 1 for k, v in a.items()))
    result.status = "suspicious"
    for name in DRIFT.required_fields:
        left, right = (
            Counter(str(safe_value(r.get(name))) for r in rows) for rows in (source, output)
        )
        for category in sorted(left.keys() | right.keys()):
            delta = 100 * (right[category] / max(1, len(output)) - left[category] / len(source))
            result.distribution.append(
                Distribution(
                    field=name,
                    category=category,
                    source_count=left[category],
                    processed_count=right[category],
                    change_pp=round(delta, 3),
                )
            )
    if snapshot.contract_version != VERSION:
        result.uncertainty.append(
            "No authoritative business contract for this version. Field differences are unverified."
        )
        return result
    audit = compare(source, output)
    if not result.identity_match or audit.unknown:
        result.uncertainty.append(
            "Only unique matched IDs with authoritative source fields were compared. Some records remain unverified."
        )
    if not audit.regions:
        return result
    result.affected_records = len(audit.affected)
    result.affected_percent = round(100 * len(audit.affected) / len(source), 4)
    result.affected_regions = dict(Counter(audit.regions[k] for k in audit.affected))
    groups: dict[str, list[Example]] = defaultdict(list)
    counts: Counter[str] = Counter()
    for (key, name), (want, got) in audit.errors.items():
        counts[name] += 1
        if counts[name] <= 3:
            groups[name].append(
                Example(
                    record=hashlib.sha256(key.encode()).hexdigest()[:12],
                    expected=safe_value(want),
                    observed=safe_value(got),
                )
            )
    result.affected_fields = sorted(groups)
    for name in result.affected_fields:
        rule = RULES[name]
        result.findings.append(
            Finding(
                rule_id=rule.rule_id,
                description=rule.description,
                field=name,
                severity=rule.severity,
                affected_records=counts[name],
                examples=groups[name],
                evidence_ids=snapshot.evidence_ids,
            )
        )
    if groups:
        result.status = "violations"
        result.confidence = "medium" if result.uncertainty else "high"
        result.uncertainty.append(
            "The snapshot establishes field divergence. It cannot identify a code change or an operator."
        )
    elif not result.uncertainty:
        result.status = "verified"
        result.confidence = "high"
    return result
