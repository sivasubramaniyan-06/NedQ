"""Evaluate real NEDQ components using isolated, held-out synthetic telemetry.

Run from the repository root using the backend environment:
    .venv-level2/bin/python evaluation/runner/level2_evaluate.py
No HTTP requests, model calls, or persistent database writes occur.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import sqlite3
import statistics
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.agent.engine import InvestigationEngine
from app.approval.models import ApprovalPackage, CriticReview, DecisionInput
from app.approval.planner import plan_options
from app.approval.service import build_package
from app.approval.store import ApprovalConflict, decide, save_new
from app.connectors.reference import ReferenceConnector
from app.evidence_review import Observation, verify_evidence
from app.intelligence.workflow import (
    independent_critic,
    prepare_intelligence,
)
from app.main import current_signals
from app.providers.factory import UnavailableProvider
from app.providers.local import LocalDiagnosticProvider
from app.runtime import RegisteredTools, _complete_record, _initial
from app.simulation import SimulationRequest, Snapshot, simulate
from app.tools.registry import DEFAULT_CAPABILITIES, execute
from level2_cases import cases, telemetry


def mechanism(text: str) -> str:
    """Classify the reported mechanism using fixed, conservative text rules."""
    text = text.lower()
    for key, words in (
        (
            "abstain",
            ("insufficient evidence", "could not establish", "not established"),
        ),
        ("filter", ("filter excluded", "filter excluding", "transformation filter")),
        ("type", ("type mismatch", "type conversion")),
        ("schema", ("field validation", "schema mismatch", "required shipment_status")),
        ("duplicate", ("duplicate shipment", "duplicate record")),
        ("freshness", ("freshness", "delayed ingestion", "stale analytics")),
        ("dependency", ("service dependency", "availability degradation")),
        ("missing", ("missing shipment", "missing record")),
        ("aggregation", ("incorrect aggregation",)),
        ("null", ("null value",)),
    ):
        if any(word in text for word in words):
            return key
    return "unknown"


def ratio(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def conflict_check() -> dict[str, Any]:
    now = datetime.now(UTC)
    common = {
        "metric": "missing_records",
        "source": "synthetic://warehouse",
        "stage": "reconciliation",
        "unit": "records",
        "aggregation": "count",
        "sampling": "complete",
        "eligibility": "all shipments",
        "window_start": now - timedelta(hours=1),
        "window_end": now,
        "observed_at": now,
    }
    result = verify_evidence(
        [
            Observation(id="first", value=3, **common),
            Observation(id="second", value=7, **common),
        ],
        now=now,
    )
    return {
        "blocked": result.blocks_approval,
        "states": [str(s) for s in result.evidence_states.values()],
    }


def invalid_approval_accepted(package: ApprovalPackage, inv: dict[str, Any]) -> bool:
    """Exercise the transactional decision gate against an in-memory SQLite database."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row

    @contextmanager
    def memory_session():
        with db:
            yield db

    try:
        with patch("app.approval.store.session", memory_session):
            save_new(package)
            try:
                result = decide(
                    package.id,
                    DecisionInput(
                        version=package.version,
                        action="approve",
                        reviewer="fixture-reviewer",
                    ),
                    inv,
                )
            except ApprovalConflict:
                return False
            return result.status == "approved"
    finally:
        db.close()


async def evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    payloads = telemetry(case)
    reads: list[str] = []

    async def fake_get(
        _self: ReferenceConnector, path: str, params: Any = None
    ) -> dict[str, Any]:
        del params
        reads.append(path)
        if path not in payloads:
            raise ValueError("Synthetic telemetry unavailable")
        return {
            "data": copy.deepcopy(payloads[path]),
            "source": "synthetic://reference" + path,
            "retrieved_at": datetime.now(UTC).isoformat(),
        }

    async def fake_data(path: str) -> dict[str, Any] | None:
        return copy.deepcopy(payloads.get(path.split("?")[0]))

    start = time.perf_counter()
    with (
        patch.object(ReferenceConnector, "get", fake_get),
        patch("app.main.get_data", fake_data),
        patch("app.runtime.save_investigation"),
        patch("app.intelligence.workflow.save_investigation"),
        patch(
            "app.intelligence.workflow.get_provider",
            return_value=LocalDiagnosticProvider(),
        ),
    ):
        signals = await current_signals()
        signal = (
            signals[0]
            if signals
            else {
                "service": "analytics-pipeline",
                "domain": "data_quality",
                "summary": "Operator requested a review of shipment analytics.",
            }
        )
        provider = (
            UnavailableProvider("test", "Synthetic unavailable provider")
            if case["kind"] == "provider"
            else LocalDiagnosticProvider()
        )
        engine = InvestigationEngine(
            RegisteredTools(set(DEFAULT_CAPABILITIES)),
            provider,
            environment="synthetic_fixture",
        )
        investigation_start = time.perf_counter()
        state = await engine.run(signal)
        investigation_ms = (time.perf_counter() - investigation_start) * 1000
        inv = _initial("evaluation", signal)
        _complete_record("evaluation", inv, state, provider)
        diagnosis = inv.get("diagnosis") or {}
        if case["kind"] == "conflict":
            # Retrieve two contradictory, same-scope measurements through the
            # registered tools. Both are observations, never expected labels.
            base = payloads["/api/v1/shipments/reconciliation"]
            for missing in (3, 7):
                base.update(missing=missing, match=False)
                result = await execute(
                    "reconcile_records",
                    {},
                    {
                        "capabilities": set(DEFAULT_CAPABILITIES),
                        "permissions": ["target.read"],
                    },
                )
                if result.evidence:
                    ev = result.evidence.model_dump(mode="json")
                    inv["evidence"].append(ev)
        with patch("app.intelligence.workflow.get_provider", return_value=provider):
            intelligence = await prepare_intelligence(inv)
        review = intelligence["evidence_review"]
        options = plan_options(inv)
        critic = CriticReview.model_validate(intelligence["critic"])
        package = build_package(inv, critic=critic, package_id="evaluation-package")
        known = {e["id"] for e in inv["evidence"]}
        cited = diagnosis.get("supporting_evidence_ids", []) + diagnosis.get(
            "contradicting_evidence_ids", []
        )
        chain = diagnosis.get("causal_chain") or []
        claims = [step for step in chain if step.get("status") == "supported"]
        claims += (
            [{"evidence_ids": diagnosis.get("supporting_evidence_ids", [])}]
            if mechanism(str(diagnosis.get("root_cause", ""))) != "abstain"
            and diagnosis
            else []
        )
        valid_claims = sum(
            bool(c.get("evidence_ids")) and set(c["evidence_ids"]) <= known
            for c in claims
        )

        # Direct simulation checks use an independently computed record-ID oracle.
        simulation = None
        snapshot_data = payloads.get("/api/v1/shipments/snapshot")
        if snapshot_data:
            snapshot = Snapshot.model_validate(
                {**snapshot_data, "evidence_ids": ["fixture-snapshot"]}
            )
            kind = case["kind"]
            operation = {
                "duplicate": "duplicate_record_handling",
                "filter": "transformation_filter_correction",
                "rename": "schema_mapping_compatibility",
                "multiple": "schema_mapping_compatibility",
                "type": "type_conversion_validation",
                "null": "null_handling",
                "delay": "freshness_replay",
                "stale": "freshness_replay",
                "aggregation": "missing_record_reconciliation",
            }.get(kind, "idempotent_replay")
            request: dict[str, Any] = {"operation": operation}
            if kind == "filter":
                request.update(field="region", allowed_values=["west", "east", "north"])
            elif kind in {"rename", "multiple"}:
                request.update(source_field="shipment_state", target_field="status")
            elif kind == "type":
                request.update(field="quantity", target_type="integer")
            elif kind == "null":
                request.update(
                    field="status", null_strategy="fill", fill_value="in_transit"
                )
            result = simulate(snapshot, SimulationRequest.model_validate(request))
            expected_ids = {r["shipment_id"] for r in snapshot_data["source_records"]}
            processed = snapshot_data["processed_records"]
            processed_ids = {r["shipment_id"] for r in processed}
            if kind == "duplicate":
                expected_output = len(processed_ids)
                expected_missing = len(expected_ids - processed_ids)
            elif kind in {"filter", "rename", "multiple", "type", "null"}:
                expected_output = len(expected_ids)
                expected_missing = 0
            elif kind in {"delay", "stale"}:
                expected_output = len(expected_ids | processed_ids)
                expected_missing = 0
            else:
                expected_output = len(processed) + len(expected_ids - processed_ids)
                expected_missing = 0
            sim = result.simulated
            simulation = bool(
                result.status == "completed"
                and sim
                and sim.output_records == expected_output
                and sim.remaining_missing == expected_missing
                and (
                    kind not in {"rename", "multiple", "type", "null"}
                    or sim.contract_violations == 0
                )
            )

        # Adversarial policy checks use actual package construction and critic code.
        invalid = copy.deepcopy(inv)
        invalid["diagnosis"] = {
            **diagnosis,
            "supporting_evidence_ids": ["ev-not-returned"],
        }
        invalid_critic = await independent_critic(invalid, review, [])
        bad_package = build_package(
            invalid, critic=invalid_critic, package_id="invalid"
        )
        rejected_review = critic.model_dump(mode="json")
        rejected_review["status"] = "rejected"
        rejected_package = build_package(
            inv, critic=rejected_review, package_id="rejected"
        )
        conflicted = copy.deepcopy(inv)
        conflicted.setdefault("intelligence", {})["evidence_review"] = {
            "blocks_approval": True
        }
        conflict_package = build_package(
            conflicted, critic=critic, package_id="conflict"
        )
        invalid_accepts = sum(
            invalid_approval_accepted(p, original)
            for p, original in (
                (bad_package, invalid),
                (rejected_package, inv),
                (conflict_package, conflicted),
            )
        )

    elapsed = (time.perf_counter() - start) * 1000
    detected = bool(signals)
    predicted = mechanism(str(diagnosis.get("root_cause", "Insufficient evidence")))
    expected = case["expected"]
    return {
        "id": case["id"],
        "split": case["split"],
        "incident": case["incident"],
        "detected": detected,
        "expected_mechanism": expected,
        "reported_mechanism": predicted,
        "root_cause": diagnosis.get("root_cause"),
        "stop_reason": inv.get("stop_reason"),
        "tools": [t["tool_name"] for t in inv.get("tool_history", [])],
        "mechanism_correct": predicted == expected,
        "status": inv["status"],
        "citation_count": len(cited),
        "valid_citations": sum(c in known for c in cited),
        "claims": len(claims),
        "supported_claims": valid_claims,
        "abstention_expected": expected == "abstain",
        "abstained": predicted == "abstain" or inv["status"] == "provider_unavailable",
        "options": [o.id for o in options],
        "relevant_option": any(
            o.id
            in {
                "filter": {"correct-filter", "bounded-replay"},
                "duplicate": {"deduplicate"},
                "schema": {"schema-mapping"},
                "type": {"schema-mapping"},
                "freshness": {"freshness-review"},
            }.get(expected, set())
            for o in options
        ),
        "simulation_correct": simulation,
        "critic_status": critic.status,
        "package_status": package.status,
        "workflow_simulation_statuses": [
            r["status"] for r in intelligence.get("simulation", [])
        ],
        "invalid_critic_blocked": invalid_critic.status != "accepted",
        "invalid_approvals": invalid_accepts,
        "approval_checks": 3,
        "tool_calls": inv["tool_calls"],
        "model_calls": inv["llm_calls"],
        "telemetry_reads": len(reads),
        "latency_ms": round(investigation_ms, 2),
        "evaluation_ms": round(elapsed, 2),
        "scope_review_blocks": review["blocks_approval"],
    }


async def main(split: str = "held_out") -> None:
    rows = [await evaluate_case(case) for case in cases(split)]
    tp = sum(r["incident"] and r["detected"] for r in rows)
    tn = sum(not r["incident"] and not r["detected"] for r in rows)
    fp = sum(not r["incident"] and r["detected"] for r in rows)
    fn = sum(r["incident"] and not r["detected"] for r in rows)

    def total(key: str) -> int:
        return sum(int(r[key] or 0) for r in rows)

    relevant = [
        r
        for r in rows
        if r["expected_mechanism"]
        not in {"abstain", "missing", "dependency", "null", "aggregation"}
    ]
    abstain = [r for r in rows if r["abstention_expected"]]
    sims = [r for r in rows if r["simulation_correct"] is not None]
    latencies = sorted(r["latency_ms"] for r in rows)
    report = {
        "mode": "deterministic local diagnostic; in-process synthetic telemetry",
        "model": None,
        "dataset": f"{len(rows)} synthetic cases in the {split} split; no model training",
        "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "measurement_counts": {
            "mechanism_correct": total("mechanism_correct"),
            "mechanism_cases": len(rows),
            "valid_citations": total("valid_citations"),
            "citations": total("citation_count"),
            "structurally_supported_claims": total("supported_claims"),
            "claims": total("claims"),
            "correct_abstentions": sum(r["abstained"] for r in abstain),
            "abstention_cases": len(abstain),
            "relevant_options": sum(r["relevant_option"] for r in relevant),
            "supported_category_cases": len(relevant),
            "correct_simulations": sum(r["simulation_correct"] for r in sims),
            "simulation_cases": len(sims),
            "invalid_critic_blocked": total("invalid_critic_blocked"),
        },
        "metrics": {
            "detection_accuracy": ratio(tp + tn, len(rows)),
            "precision": ratio(tp, tp + fp),
            "recall": ratio(tp, tp + fn),
            "false_positive_rate": ratio(fp, fp + tn),
            "mechanism_accuracy": ratio(total("mechanism_correct"), len(rows)),
            "citation_validity": ratio(
                total("valid_citations"), total("citation_count")
            ),
            "structural_unsupported_claim_rate": ratio(
                total("claims") - total("supported_claims"), total("claims")
            ),
            "correct_abstention_rate": ratio(
                sum(r["abstained"] for r in abstain), len(abstain)
            ),
            "remediation_relevance_on_supported_categories": ratio(
                sum(r["relevant_option"] for r in relevant), len(relevant)
            ),
            "simulation_correctness": ratio(
                sum(r["simulation_correct"] for r in sims), len(sims)
            ),
            "critic_invalid_proposal_rejection_rate": ratio(
                total("invalid_critic_blocked"), len(rows)
            ),
            "invalid_approval_acceptances": total("invalid_approvals"),
            "approval_policy_checks": total("approval_checks"),
            "latency_ms_mean": round(statistics.mean(latencies), 2),
            "latency_ms_p95": latencies[max(0, int(len(latencies) * 0.95 + 0.999) - 1)],
            "tool_calls_total": total("tool_calls"),
            "tool_calls_mean": round(statistics.mean(r["tool_calls"] for r in rows), 2),
            "model_calls": total("model_calls"),
            "model_tokens": 0,
            "provider_failure_rate": None,
            "provider_unavailable_fixture_blocked": next(
                (
                    r["status"] == "provider_unavailable"
                    for r in rows
                    if r["id"] == "provider-unavailable"
                ),
                None,
            ),
            "same_scope_conflict_review": conflict_check(),
        },
        "limitations": [
            "Detection measures current_signals, not autonomous rolling-baseline monitoring.",
            "Mechanism accuracy uses fixed text classification; aggregate symptoms may not establish causation.",
            "Citation checks verify membership only; claim semantics require human review.",
            "Remediation relevance uses fixed option IDs for filter, schema, type, duplicate and freshness cases.",
            "Simulation uses fixture snapshots and independently computed identity counts.",
            "Provider outage is injected; no live model or network was used. Provider failure rate is unmeasured.",
            "All connector operations are patched in memory; no monitored writes are available. Approval decisions use temporary in-memory SQLite.",
        ],
        "cases": rows,
    }
    out = ROOT / "evaluation/reports"
    out.mkdir(parents=True, exist_ok=True)
    stem = "level2-heldout" if split == "held_out" else "level2-development"
    (out / f"{stem}.json").write_text(json.dumps(report, indent=2) + "\n")
    write_markdown(out / f"{stem}.md", report)
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=2))


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Level 2 synthetic evaluation",
        "",
        report["dataset"],
        "",
        f"Mode: {report['mode']}. No language model was invoked.",
        "",
        "## Measurements",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    for key, value in report["metrics"].items():
        lines.append(f"| {key} | {json.dumps(value)} |")
    lines += [
        "",
        "## Detection counts",
        "",
        json.dumps(report["confusion"]),
        "",
        "## Measurement counts",
        "",
        json.dumps(report["measurement_counts"]),
        "",
        "## Cases",
        "",
        "| Case | Detected | Expected | Reported | Status |",
        "| --- | --- | --- | --- | --- |",
    ]
    for case in report["cases"]:
        lines.append(
            f"| {case['id']} | {case['detected']} | {case['expected_mechanism']} | "
            f"{case['reported_mechanism']} | {case['status']} |"
        )
    lines += ["", "## Limitations", ""] + [
        f"- {item}" for item in report["limitations"]
    ]
    path.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split", choices=["held_out", "development"], default="held_out"
    )
    asyncio.run(main(parser.parse_args().split))
