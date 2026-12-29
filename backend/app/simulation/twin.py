"""Run registered transformations in an ephemeral, network-free DuckDB database.

Inputs are explicit snapshots obtained from approved read-only evidence. No SQL,
file paths, commands or network destinations are accepted from callers.
"""

from __future__ import annotations

import time
from collections import Counter
from datetime import datetime
from enum import StrEnum
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.semantic import RULES, VERSION, compare, expected_values

MAX_RECORDS = 10_000
Scalar = str | int | float | bool | None


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SnapshotRecord(BaseModel):
    # Additional data columns are bounded scalars, never executable expressions.
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    shipment_id: str | None = Field(default=None, max_length=128)
    region: str | None = Field(default=None, max_length=120)
    status: str | None = Field(default=None, max_length=120)
    updated_at: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def bound_extra_fields(self) -> SnapshotRecord:
        extra = self.model_extra or {}
        if len(extra) > 24:
            raise ValueError("Too many additional columns")
        for key, value in extra.items():
            if not key.isidentifier() or len(key) > 64:
                raise ValueError("Invalid column name")
            if value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError("Additional columns must contain scalar values")
            if isinstance(value, str) and len(value) > 1024:
                raise ValueError("Additional column exceeds size limit")
        return self


class Snapshot(StrictModel):
    contract_version: str | None = Field(default=None, max_length=80)
    window_start: datetime
    window_end: datetime
    eligibility: str = Field(min_length=1, max_length=300)
    source_records: list[SnapshotRecord] = Field(max_length=MAX_RECORDS)
    processed_records: list[SnapshotRecord] = Field(max_length=MAX_RECORDS)
    source_total: int = Field(ge=0)
    processed_total: int = Field(ge=0)
    complete: bool
    observed_at: datetime
    evidence_ids: list[str] = Field(min_length=1, max_length=50)
    provenance: Literal["synthetic_reference_platform", "authorized_historical_snapshot"] = (
        "authorized_historical_snapshot"
    )
    required_fields: list[str] = Field(
        default_factory=lambda: ["shipment_id", "status"], max_length=24
    )
    field_types: dict[str, Literal["string", "integer", "number", "boolean"]] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_window(self) -> Snapshot:
        if (
            self.window_start.tzinfo is None
            or self.window_end.tzinfo is None
            or self.observed_at.tzinfo is None
        ):
            raise ValueError("Snapshot timestamps require an explicit timezone")
        if self.window_start >= self.window_end:
            raise ValueError("Snapshot window must have a positive duration")
        if len(self.field_types) > 24:
            raise ValueError("Too many field constraints")
        return self


class Operation(StrEnum):
    FILTER = "transformation_filter_correction"
    SCHEMA = "schema_mapping_compatibility"
    DEDUPLICATE = "duplicate_record_handling"
    RECONCILE = "missing_record_reconciliation"
    REPLAY = "idempotent_replay"
    FRESHNESS = "freshness_replay"
    CONVERT = "type_conversion_validation"
    NULLS = "null_handling"
    DESTINATION = "destination_mapping_correction"
    WEIGHT = "unit_conversion_correction"
    CURRENCY = "currency_conversion_correction"
    MAPPING = "field_mapping_restoration"
    BUSINESS = "business_rule_correction"
    AGGREGATE = "aggregation_correction"


CORRECTIONS = {
    Operation.DESTINATION: ("region", "destination"),
    Operation.WEIGHT: ("weight_kg", "weight_lb"),
    Operation.CURRENCY: ("amount_usd", "amount_inr"),
    Operation.MAPPING: (
        "region",
        "origin",
        "destination",
        "status",
        "previous_status",
        "dispatched_at",
        "delivered_at",
    ),
    Operation.BUSINESS: tuple(RULES),
    Operation.AGGREGATE: ("quantity", "unit_price", "total_price"),
}


class SimulationRequest(StrictModel):
    operation: Operation
    field: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    allowed_values: list[Scalar] = Field(default_factory=list, max_length=100)
    source_field: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    target_field: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    target_type: Literal["string", "integer", "number", "boolean"] | None = None
    null_strategy: Literal["drop", "fill"] | None = None
    fill_value: Scalar = None


class Measurements(StrictModel):
    expected_records: int
    output_records: int
    recovered_records: int
    remaining_missing: int
    duplicate_records: int
    unexpected_records: int
    invalid_records: int
    contract_violations: int
    correctness_ratio: float | None
    corrupted_records: int | None = None
    incorrect_field_values: int | None = None
    business_rule_violations: int | None = None
    error_rate: float | None = None
    field_recoveries: int = 0
    introduced_corruption: int = 0
    unverified_records: int = 0
    latest_updated_at: str | None = None
    freshness_seconds: float | None = None


class SimulationResult(StrictModel):
    status: Literal["completed", "unavailable", "rejected"]
    operation: Operation
    baseline: Measurements | None = None
    simulated: Measurements | None = None
    validation_passed: bool = False
    duration_ms: float = 0
    evidence_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    message: str = ""
    provenance: str = "isolated_simulation"
    coverage: str = "none"


def _convert(value: Scalar, target: str) -> Scalar:
    if value is None:
        raise ValueError("null")
    if target == "string":
        return str(value)
    if target == "integer":
        if isinstance(value, bool) or isinstance(value, float) and not value.is_integer():
            raise ValueError("not an integer")
        return int(value)
    if target == "number":
        if isinstance(value, bool):
            raise ValueError("not a number")
        import math

        result = float(value)
        if not math.isfinite(result):
            raise ValueError("not finite")
        return result
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    raise ValueError("not a boolean")


def _type_matches(value: Scalar, expected: str) -> bool:
    return {
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
    }[expected]


def _measure(
    source: list[dict[str, Scalar]], output: list[dict[str, Scalar]], snapshot: Snapshot
) -> Measurements:
    """Use fixed SQL against an in-memory database to compare record identities."""
    connection = duckdb.connect(
        ":memory:",
        config={"threads": "1", "memory_limit": "64MB", "enable_external_access": "false"},
    )
    try:
        connection.execute("CREATE TABLE source_ids (id VARCHAR)")
        connection.execute(
            "CREATE TABLE output_ids (id VARCHAR, invalid BOOLEAN, violations INTEGER)"
        )
        if source:
            connection.executemany(
                "INSERT INTO source_ids VALUES (?)", [(r.get("shipment_id"),) for r in source]
            )
        rows = []
        for row in output:
            violations = sum(row.get(name) is None for name in snapshot.required_fields)
            violations += sum(
                not _type_matches(row.get(name), expected)
                for name, expected in snapshot.field_types.items()
            )
            rows.append((row.get("shipment_id"), bool(violations), violations))
        if rows:
            connection.executemany("INSERT INTO output_ids VALUES (?, ?, ?)", rows)
        expected = connection.execute(
            "SELECT count(DISTINCT id) FROM source_ids WHERE id IS NOT NULL AND id != ''"
        ).fetchone()[0]
        missing = connection.execute(
            "SELECT count(DISTINCT s.id) FROM source_ids s WHERE s.id IS NOT NULL AND s.id != '' AND NOT EXISTS (SELECT 1 FROM output_ids o WHERE o.id = s.id)"
        ).fetchone()[0]
        duplicates = connection.execute(
            "SELECT coalesce(sum(n - 1), 0) FROM (SELECT count(*) n FROM output_ids WHERE id IS NOT NULL AND id != '' GROUP BY id HAVING count(*) > 1)"
        ).fetchone()[0]
        unexpected = connection.execute(
            "SELECT count(DISTINCT o.id) FROM output_ids o WHERE o.id IS NOT NULL AND o.id != '' AND NOT EXISTS (SELECT 1 FROM source_ids s WHERE s.id = o.id)"
        ).fetchone()[0]
        invalid, violations = connection.execute(
            "SELECT count(*) FILTER (WHERE invalid OR id IS NULL OR id = ''), coalesce(sum(violations), 0) FROM output_ids"
        ).fetchone()
        correct = max(0, expected - missing - invalid)
        timestamps = []
        for row in output:
            try:
                timestamp = datetime.fromisoformat(str(row.get("updated_at")))
                if timestamp.tzinfo is not None:
                    timestamps.append(timestamp)
            except ValueError:
                continue
        latest = max(timestamps, default=None)
        return Measurements(
            expected_records=expected,
            output_records=len(output),
            recovered_records=0,
            remaining_missing=missing,
            duplicate_records=duplicates,
            unexpected_records=unexpected,
            invalid_records=invalid,
            contract_violations=violations,
            correctness_ratio=correct / expected if expected else None,
            latest_updated_at=latest.isoformat() if latest else None,
            freshness_seconds=max(0, (snapshot.observed_at - latest).total_seconds())
            if latest
            else None,
        )
    finally:
        connection.close()


def simulate(snapshot: Snapshot | None, request: SimulationRequest) -> SimulationResult:
    started = time.perf_counter()
    if snapshot is None or not snapshot.complete or not snapshot.source_records:
        return SimulationResult(
            status="unavailable",
            operation=request.operation,
            message="Simulation unavailable — insufficient representative data.",
        )
    if (
        len(snapshot.source_records) != snapshot.source_total
        or len(snapshot.processed_records) != snapshot.processed_total
    ):
        return SimulationResult(
            status="unavailable",
            operation=request.operation,
            evidence_ids=snapshot.evidence_ids,
            message="Simulation unavailable — snapshot totals do not match the supplied records.",
        )
    source = [r.model_dump() for r in snapshot.source_records]
    processed = [r.model_dump() for r in snapshot.processed_records]
    for row in [*source, *processed]:
        try:
            timestamp = datetime.fromisoformat(str(row.get("updated_at")))
            in_window = (
                timestamp.tzinfo is not None
                and snapshot.window_start <= timestamp < snapshot.window_end
            )
        except ValueError:
            in_window = False
        if not in_window:
            return SimulationResult(
                status="unavailable",
                operation=request.operation,
                evidence_ids=snapshot.evidence_ids,
                message="Simulation unavailable — record timestamps do not establish a common query window.",
            )
    if any(not row.get("shipment_id") for row in source):
        return SimulationResult(
            status="unavailable",
            operation=request.operation,
            evidence_ids=snapshot.evidence_ids,
            message="Simulation unavailable — source record identities are incomplete.",
        )
    output = [dict(row) for row in processed]
    operation = request.operation
    message = ""
    if (
        len({r["shipment_id"] for r in source}) != len(source)
        or snapshot.contract_version not in (None, VERSION)
        or (operation in CORRECTIONS and snapshot.contract_version != VERSION)
    ):
        return SimulationResult(
            status="unavailable",
            operation=operation,
            evidence_ids=snapshot.evidence_ids,
            message="Unique source identities and a supported contract are required for this operation.",
        )
    if operation in CORRECTIONS:
        expected = {r["shipment_id"]: expected_values(r) for r in source}
        if None in expected.values():
            return SimulationResult(
                status="unavailable",
                operation=operation,
                evidence_ids=snapshot.evidence_ids,
                message="Authoritative source fields are incomplete or invalid.",
            )
        for row in output:
            values = expected.get(row["shipment_id"])
            if values:
                for name in CORRECTIONS[operation]:
                    row[name] = values[name]
    elif operation == Operation.FILTER:
        if (
            not request.field
            or not request.allowed_values
            or not any(request.field in row for row in source)
        ):
            message = "Filter correction requires an observed field and explicit eligible values."
        else:
            output = [
                dict(row) for row in source if row.get(request.field) in request.allowed_values
            ]
    elif operation == Operation.SCHEMA:
        if (
            not request.source_field
            or not request.target_field
            or not any(
                request.source_field in row and row[request.source_field] is not None
                for row in source
            )
        ):
            message = "Schema mapping requires observed source and target fields."
        else:
            output = [
                {**row, request.target_field: row.get(request.source_field)} for row in source
            ]
    elif operation == Operation.DEDUPLICATE:
        seen: set[Scalar] = set()
        output = []
        for row in processed:
            key = row.get("shipment_id")
            if key is None or key not in seen:
                output.append(dict(row))
                seen.add(key)
    elif operation in {Operation.RECONCILE, Operation.REPLAY}:
        seen = {row.get("shipment_id") for row in processed}
        output = [dict(row) for row in processed]
        for row in source:
            key = row.get("shipment_id")
            if key is not None and key not in seen:
                output.append(dict(row))
                seen.add(key)
    elif operation == Operation.FRESHNESS:
        # Model a bounded replay using only supplied records and their timestamps.
        by_id = {row.get("shipment_id"): dict(row) for row in processed if row.get("shipment_id")}
        for row in source:
            key = row.get("shipment_id")
            if not key:
                continue
            previous = by_id.get(key)
            if previous is None or str(row.get("updated_at") or "") > str(
                previous.get("updated_at") or ""
            ):
                by_id[key] = dict(row)
        output = list(by_id.values())
    elif operation == Operation.CONVERT:
        if (
            not request.field
            or not request.target_type
            or not any(request.field in row for row in source)
        ):
            message = "Type conversion requires an observed field and a target type."
        else:
            output = [dict(row) for row in source]
            for row in output:
                try:
                    row[request.field] = _convert(row.get(request.field), request.target_type)
                except (TypeError, ValueError, OverflowError):
                    # Preserve the invalid value so contract validation can report it.
                    pass
    elif operation == Operation.NULLS:
        if (
            not request.field
            or not request.null_strategy
            or not any(request.field in row for row in source)
            or (request.null_strategy == "fill" and request.fill_value is None)
        ):
            message = (
                "Null handling requires an observed field and an explicit strategy or fill value."
            )
        else:
            output = []
            for row in source:
                if row.get(request.field) is None and request.null_strategy == "drop":
                    continue
                updated = dict(row)
                if updated.get(request.field) is None:
                    updated[request.field] = request.fill_value
                output.append(updated)
    if message:
        return SimulationResult(
            status="rejected",
            operation=operation,
            evidence_ids=snapshot.evidence_ids,
            message=message,
        )
    baseline = _measure(source, processed, snapshot)
    validation_snapshot = snapshot
    if operation == Operation.CONVERT and request.field and request.target_type:
        validation_snapshot = snapshot.model_copy(
            update={"field_types": {**snapshot.field_types, request.field: request.target_type}}
        )
    if operation == Operation.SCHEMA and request.target_field:
        validation_snapshot = snapshot.model_copy(
            update={
                "required_fields": list(
                    dict.fromkeys([*snapshot.required_fields, request.target_field])
                )
            }
        )
    if operation == Operation.NULLS and request.field:
        validation_snapshot = snapshot.model_copy(
            update={
                "required_fields": list(dict.fromkeys([*snapshot.required_fields, request.field]))
            }
        )
    simulated = _measure(source, output, validation_snapshot)
    before_ids = {row.get("shipment_id") for row in processed}
    after_ids = {row.get("shipment_id") for row in output}
    source_ids = {row.get("shipment_id") for row in source if row.get("shipment_id")}
    simulated.recovered_records = len((after_ids - before_ids) & source_ids)
    if snapshot.contract_version == VERSION:
        before, after = compare(source, processed), compare(source, output)
        for measurement, check, rows in [(baseline, before, processed), (simulated, after, output)]:
            measurement.incorrect_field_values = len(check.errors)
            measurement.business_rule_violations = len(check.errors)
            measurement.corrupted_records = len(check.affected)
            measurement.unverified_records = len(check.unknown)
            counts = Counter(r.get("shipment_id") for r in rows)
            invalid_ids = {
                r.get("shipment_id")
                for r in rows
                if any(r.get(k) is None for k in validation_snapshot.required_fields)
                or any(
                    not _type_matches(r.get(k), t)
                    for k, t in validation_snapshot.field_types.items()
                )
            }
            bad = (
                check.affected
                | check.unknown
                | invalid_ids
                | {key for key in source_ids if counts[key] != 1}
            )
            measurement.correctness_ratio = 1 - len(bad & source_ids) / len(source_ids)
            measurement.error_rate = 1 - measurement.correctness_ratio
        simulated.recovered_records += len(
            (before.affected - after.affected - after.unknown) & after_ids
        )
        simulated.field_recoveries = sum(
            key in after_ids and key not in after.unknown
            for key, _ in before.errors.keys() - after.errors.keys()
        )
        simulated.introduced_corruption = len(
            {key for key, _ in after.errors.keys() - before.errors.keys()}
        )
    else:
        for measurement in [baseline, simulated]:
            measurement.error_rate = (
                1 - measurement.correctness_ratio
                if measurement.correctness_ratio is not None
                else None
            )
    passed = not any(
        (
            simulated.remaining_missing,
            simulated.duplicate_records,
            simulated.unexpected_records,
            simulated.invalid_records,
            simulated.contract_violations,
            simulated.business_rule_violations,
            simulated.unverified_records,
            simulated.introduced_corruption,
        )
    )
    return SimulationResult(
        status="completed",
        operation=operation,
        baseline=baseline,
        simulated=simulated,
        validation_passed=passed,
        duration_ms=round((time.perf_counter() - started) * 1000, 3),
        evidence_ids=snapshot.evidence_ids,
        coverage="complete_snapshot_window",
        assumptions=[
            f"Eligibility: {snapshot.eligibility}",
            "Shipment ID is the comparison key.",
            f"Business contract {VERSION}."
            if snapshot.contract_version
            else "Legacy snapshot. Only identity and declared type/null constraints were validated.",
            "Only the supplied snapshot window is evaluated.",
        ],
        limitations=[
            "Simulated outcomes do not guarantee production recovery.",
            "Operational side effects and production performance are unknown.",
        ],
        message="Isolated snapshot simulation completed.",
    )
