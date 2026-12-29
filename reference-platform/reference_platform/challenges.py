"""Operator-only generation. The reference process receives observations, never the answer."""

from __future__ import annotations

import random
import secrets
from collections import Counter
from datetime import timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .shipments import DESTINATIONS, SNAPSHOT_FIELDS, now_utc, shipment

Failure = Literal[
    "missing_records", "duplicate_records", "incorrect_filter", "schema_mismatch",
    "stale_analytics", "delayed_ingestion", "destination_mapping", "weight_conversion",
    "currency_conversion", "invalid_transition", "null_corruption", "incorrect_aggregation",
    "api_degradation", "healthy", "low_demand", "incomplete_evidence",
]
FIELDS = {
    "destination_mapping": "destination", "weight_conversion": "weight_lb",
    "currency_conversion": "amount_inr", "invalid_transition": "status",
    "null_corruption": "origin", "incorrect_aggregation": "total_price",
}
LOSS = {"missing_records", "incorrect_filter", "incomplete_evidence"}
ROW_FAULTS = LOSS | set(FIELDS) | {"duplicate_records"}
SERVICE_FAULTS = {"schema_mismatch", "stale_analytics", "delayed_ingestion", "api_degradation"}
RANDOM_POOL = sorted((ROW_FAULTS | SERVICE_FAULTS) - {"incomplete_evidence"})
BASELINES = {"healthy", "low_demand"}


class ChallengeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    records: int = Field(default=100, ge=10, le=1000, strict=True)
    affected_percent: int = Field(default=20, ge=1, le=100, strict=True)
    region: Literal["all", "north", "south", "east", "west"] = "all"
    severity: Literal["low", "medium", "high", "critical"] = "high"
    faults: list[Failure] = Field(default_factory=list, max_length=6)
    randomize: bool = False
    seed: int | None = Field(default=None, ge=0, le=2**53 - 1, strict=True)

    @model_validator(mode="after")
    def valid_mix(self) -> ChallengeInput:
        if self.randomize == bool(self.faults):
            raise ValueError("Choose specific failures or random generation.")
        faults = set(self.faults)
        if len(faults) != len(self.faults):
            raise ValueError("Each failure can be selected once.")
        if len(faults) > 1 and faults & (BASELINES | {"incomplete_evidence"}):
            raise ValueError("Use healthy, low demand or incomplete telemetry on its own.")
        if len(faults & ROW_FAULTS) > self.affected:
            raise ValueError("Increase affected percentage to include each record failure.")
        if "duplicate_records" in faults and self.records + self.counts()["duplicate_records"] > 1000:
            raise ValueError("Reduce the record count to fit 1,000 rows including duplicates.")
        return self

    @property
    def affected(self) -> int:
        return max(1, round(self.records * self.affected_percent / 100))

    def counts(self) -> dict[str, int]:
        # Divide distinct IDs across record failures so a dropped row cannot mask a changed field.
        selected = [fault for fault in self.faults if fault in ROW_FAULTS]
        return {name: len(range(i, self.affected, len(selected))) for i, name in enumerate(selected)}


def generate(request: ChallengeInput) -> tuple[dict[str, Any], dict[str, Any]]:
    seed = secrets.randbits(53) if request.seed is None else request.seed
    rng = random.Random(seed)
    pool = list(RANDOM_POOL)
    if request.records + request.affected > 1000:
        pool.remove("duplicate_records")
    faults = [rng.choice(pool)] if request.randomize else request.faults
    selected = request.model_copy(update={"faults": faults, "randomize": False})
    counts = selected.counts()
    magnitude = {"low": 1, "medium": 2, "high": 3, "critical": 4}[request.severity]
    stale = 600 * magnitude if "stale_analytics" in faults else 0
    delayed = 228 * magnitude if "delayed_ingestion" in faults else 0
    observed = now_utc() - timedelta(seconds=max(stale, delayed))
    n = request.records
    if "low_demand" in faults:
        n = max(1, round(n * (0.5 - 0.1 * magnitude)))
    assignments = [fault for fault, count in counts.items() for _ in range(count)]
    rng.shuffle(assignments)
    targets = dict(zip(rng.sample(range(n), len(assignments)), assignments, strict=True))
    source, processed = [], []
    impacted_regions: Counter[str] = Counter()
    for index, number in enumerate(rng.sample(range(10000000, 99999999), n)):
        fault = targets.get(index)
        forced = request.region if fault and request.region != "all" else None
        row = shipment(rng, f"SHP-{number}", observed, forced)
        source.append(row)
        if fault:
            impacted_regions[row["region"]] += 1
        if fault in LOSS:
            continue
        output = dict(row)
        if fault == "destination_mapping":
            output["destination"] = rng.choice(
                [city for city in DESTINATIONS.values() if city not in (row["origin"], row["destination"])]
            )
        elif fault == "weight_conversion":
            output["weight_lb"] = round(row["weight_kg"] * (2.20 - 0.1 * magnitude), 2)
        elif fault == "currency_conversion":
            output["amount_inr"] = round(row["amount_usd"] * (83 + magnitude), 2)
        elif fault == "invalid_transition":
            output["status"] = "pending" if row["status"] == "delivered" else "delivered"
        elif fault == "null_corruption":
            output["origin"] = None
        elif fault == "incorrect_aggregation":
            output["total_price"] = round((row["quantity"] + magnitude) * row["unit_price"], 2)
        processed.append(output)
        if fault == "duplicate_records":
            processed.append(dict(output))

    telemetry: dict[str, Any] = {
        "source": source, "processed": processed, "freshness_seconds": max(stale, delayed),
        "ingestion_lag": delayed, "logs_available": "incomplete_evidence" not in faults,
        "metrics": {}, "events": [], "error": None,
    }
    if "schema_mismatch" in faults:
        telemetry["columns"] = [("shipment_status" if c == "status" else c)
                                for c in (*SNAPSHOT_FIELDS, "created_at")]
        telemetry["error"] = "Input field validation failed: required status field is absent."
    if "incorrect_filter" in faults:
        telemetry["events"].append({
            "service": "analytics-pipeline", "severity": "WARN",
            "message": "Transformation filter excluded eligible shipment records.",
            "excluded_records": counts["incorrect_filter"], "records_in": n,
            "records_out": len(processed),
        })
    if delayed:
        telemetry["events"].append({
            "service": "ingestion-worker", "severity": "WARN",
            "message": "Shipment events are waiting in the ingestion queue.",
            "queued_records": 10 * magnitude,
        })
    if "low_demand" in faults:
        telemetry["events"].append({
            "service": "shipment-api", "severity": "INFO",
            "message": "New shipment bookings are below the preceding window.",
            "bookings": n, "prior_bookings": request.records,
        })
    for failure, service in (("delayed_ingestion", "ingestion-worker"),
                             ("api_degradation", "shipment-api")):
        if failure in faults:
            telemetry["metrics"][service] = {
                "status": "degraded", "availability": round(100 - 1.2 * magnitude, 2),
                "latency_ms": 300 * magnitude, "error_rate": 0.035 * magnitude,
            }
    truth = {
        "configuration": request.model_dump() | {"seed": seed}, "faults": faults,
        "source_records": n, "processed_records": len(processed), "counts_by_failure": counts,
        "affected_records": len(targets) if counts or set(faults) <= BASELINES else None,
        "affected_fields": sorted(FIELDS[f] for f in faults if f in FIELDS),
        "affected_by_region": dict(impacted_regions),
    }
    return telemetry, truth
