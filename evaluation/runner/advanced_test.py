"""Sanity checks for the evaluator. These tests never run a held-out diagnosis."""

from __future__ import annotations

import asyncio
from collections import Counter
from copy import deepcopy

from advanced_cases import SEEDS, cases, telemetry
from advanced_evaluate import (
    audit_fields,
    audit_simulation,
    evaluate_case,
    expected,
    predicted,
)


def test_split_exclusivity_and_telemetry_boundary():
    planned = {key: cases(key) for key in SEEDS}
    assert len(planned["held-out"]) >= 40
    seeds = [case.seed for subset in planned.values() for case in subset]
    assert len(set(seeds)) == len(seeds)
    forbidden = {
        "family",
        "seed",
        "faults",
        "expected",
        "ground_truth",
        "scenario",
        "split",
    }

    def check(value):
        if isinstance(value, dict):
            assert not (value.keys() & forbidden)
            for sub in value.values():
                check(sub)
        if isinstance(value, list):
            for sub in value:
                check(sub)

    for case in planned["development"]:
        public = telemetry(case)
        assert all(path.startswith("/api/v1/") for path in public)
        check(public)


def test_exact_tag_sets_require_all_interacting_causes():
    case = next(c for c in cases("development") if c.family == "multi-stage")
    assert expected(case) == {"filter", "route"}
    inv = {
        "status": "completed",
        "diagnosis": {"root_cause": "Filter excluded eligible shipments."},
        "intelligence": {},
    }
    assert predicted(inv) == {"filter"}
    assert predicted(inv) != expected(case)


def test_semantic_support_requires_a_cited_correct_count():
    case = next(c for c in cases("development") if c.family == "route")
    raw = telemetry(case)["/api/v1/shipments/snapshot"]
    assert Counter(r["shipment_id"] for r in raw["source_records"]) == Counter(
        r["shipment_id"] for r in raw["processed_records"]
    )
    finding = {
        "field": "destination",
        "affected_records": case.affected,
        "evidence_ids": ["current"],
    }
    inv = {
        "evidence": [{"id": "current", "tool": "get_record_snapshot", "raw": raw}],
        "diagnosis": {"supporting_evidence_ids": ["current"]},
        "intelligence": {"semantic_integrity": {"findings": [finding]}},
    }
    assert audit_fields(inv)["supported_field_findings"] == 1
    finding["affected_records"] += 1
    assert audit_fields(inv)["supported_field_findings"] == 0
    finding.update(affected_records=case.affected, evidence_ids=["prior"])
    assert audit_fields(inv)["supported_field_findings"] == 0


def test_oracle_rejects_identity_only_success():
    case = next(c for c in cases("development") if c.family == "route")
    raw = telemetry(case)["/api/v1/shipments/snapshot"]
    baseline = {
        "expected_records": case.count,
        "output_records": case.count,
        "duplicate_records": 0,
        "remaining_missing": 0,
        "corrupted_records": case.affected,
        "incorrect_field_values": case.affected,
    }
    result = {
        "status": "completed",
        "operation": "idempotent_replay",
        "validation_passed": True,
        "baseline": baseline,
        "simulated": {
            **deepcopy(baseline),
            "introduced_corruption": 0,
            "field_recoveries": 0,
        },
    }
    assert not audit_simulation(result, raw)
    result["validation_passed"] = False
    assert audit_simulation(result, raw)


def test_development_chain_and_isolated_approval_probes():
    case = next(c for c in cases("development") if c.family == "route")
    row = asyncio.run(evaluate_case(case))
    assert row["package"] == "pending"
    assert row["fields_observed"] == row["fields_expected"]
    assert row["count_error"] == 0
    assert row["invalid_accepts"] == []
    assert row["critic_rejections"] == row["critic_probes"]
    assert row["model_calls"] == 0
    assert not row["target_changed"]
