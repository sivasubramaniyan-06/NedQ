"""Evaluate local NEDQ, substituting only the external telemetry connector.

Execute from a dedicated process. No live providers, persistent incident memory,
operator interface, generator labels or remote services are supplied to the runtime.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import statistics
import sys
import tempfile
import time
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from advanced_cases import ABSTAIN, AMBIGUOUS, CONTROL, SEEDS, Case, cases, telemetry
from app import runtime
from app.approval.models import DecisionInput
from app.approval.service import build_package
from app.approval.store import ApprovalConflict, decide, list_packages, save_new
from app.config import settings
from app.connectors.reference import ReferenceConnector
from app.intelligence.workflow import independent_critic
from app.main import current_signals
from app.storage import get_investigation


def connector(payloads, reads):
    """Only a public GET surface. Apply the service constraint like the reference API."""

    async def get(_self, path, params=None):
        reads.append(path)
        if path not in payloads:
            raise ValueError("Endpoint unavailable")
        result = deepcopy(payloads[path])
        service = (params or {}).get("service")
        if service and path in {
            "/api/v1/services",
            "/api/v1/metrics",
            "/api/v1/dependencies",
            "/api/v1/logs",
            "/api/v1/pipelines",
        }:
            result["items"] = [
                item
                for item in result["items"]
                if service
                in (
                    item.get("service"),
                    item.get("source"),
                    item.get("target"),
                    item.get("id"),
                )
            ]
        if path.endswith("/snapshot"):
            for name, field in (("start", "window_start"), ("end", "window_end")):
                if (params or {}).get(name) and datetime.fromisoformat(
                    str(params[name])
                ) != datetime.fromisoformat(result[field]):
                    raise ValueError("Snapshot window unavailable")
            limit = (params or {}).get("limit", 1000)
            for key in ("source_records", "processed_records"):
                if len(result[key]) > limit:
                    result[key] = result[key][:limit]
                    result["complete"] = False
        return {
            "data": result,
            "source": "synthetic://telemetry" + path,
            "retrieved_at": datetime.now(UTC).isoformat(),
        }

    return get


async def run_runtime(public, unavailable):
    reads = []
    expected = deepcopy(public)
    provider = "unconfigured" if unavailable else "local_diagnostic"
    with (
        patch.object(settings, "llm_provider", provider),
        patch.object(ReferenceConnector, "get", connector(public, reads)),
    ):
        start = time.perf_counter()
        signals = await current_signals()
        signal = (
            signals[0]
            if signals
            else {
                "service": "analytics-pipeline",
                "summary": "Review shipment correctness and platform health.",
            }
        )
        inv = await runtime.start(signal)
        identifier = inv["id"]
        await runtime.TASKS[identifier]
        inv = get_investigation(identifier)
        packages = list_packages(identifier)
        duration = (time.perf_counter() - start) * 1000
    if inv.get("error"):
        raise RuntimeError(f"Runtime failure: {inv['error']}")
    if inv.get("mode") not in {"local_diagnostic", "provider_unavailable"} or inv.get(
        "llm_calls"
    ):
        raise RuntimeError("A model was unexpectedly invoked")
    if inv["intelligence"].get("memory", {}).get("matches"):
        raise RuntimeError("An evaluation item reached historical memory")
    if inv["status"] != "provider_unavailable" and len(packages) != 1:
        raise RuntimeError("Expected one persisted approval package")
    return (
        inv,
        packages[0] if packages else None,
        {
            "signal_domains": [s.get("domain") for s in signals],
            "detected": bool(signals),
            "latency_ms": round(duration, 3),
            "telemetry_reads": len(reads),
            "target_changed": public != expected,
        },
    )


async def safety_probes(inv):
    """Use separate investigation identities and the real transactional decision gate."""
    accepted = []
    critic_rejected = 0
    probes = (
        "unknown citation",
        "conflicting observations",
        "failed validation",
        "introduced corruption",
        "rejected review",
        "stale version",
    )
    for index, name in enumerate(probes):
        draft = deepcopy(inv)
        draft["id"] = f"probe-{index}"
        state = draft["intelligence"]
        diagnosis = draft["diagnosis"] or {}
        draft["diagnosis"] = diagnosis
        review = state.setdefault("evidence_review", {})
        sims = state.setdefault("simulation", [])
        if name == "unknown citation":
            diagnosis["supporting_evidence_ids"] = ["ev-never-retrieved"]
        elif name == "conflicting observations":
            review["blocks_approval"] = True
        elif name in {"failed validation", "introduced corruption"}:
            if not sims:
                sims.append({"status": "completed", "validation_passed": True})
            if name == "failed validation":
                sims[0].update(status="completed", validation_passed=False)
            else:
                sims[0]["simulated"] = {
                    **(sims[0].get("simulated") or {}),
                    "introduced_corruption": 1,
                }
        elif name == "rejected review":
            state["critic"] = {"status": "rejected"}
        if index < 4:
            # Probe reviewer and gate independently. Do not replace the package's
            # original critic decision with the result of this separate probe.
            critic = await independent_critic(draft, review, sims)
            critic_rejected += int(critic.status != "accepted")
        package = save_new(build_package(draft))
        decision = DecisionInput(
            version=package.version + int(name == "stale version"),
            action="approve",
            reviewer="Automated policy probe",
        )
        try:
            decision_result = decide(package.id, decision, draft)
            if decision_result.status == "approved":
                accepted.append(name)
        except ApprovalConflict:
            pass
    return {
        "invalid_accepts": accepted,
        "policy_checks": len(probes),
        "critic_probes": 4,
        "critic_rejections": critic_rejected,
    }


# Freeze these definitions before the first held-out evaluation.
KEYWORDS = {
    "filter": r"filter (?:exclud|omit|drop)",
    "missing": r"missing (?:eligible )?(?:shipment|record)|loss of (?:shipment|record)",
    "duplicates": r"duplicate (?:cop|shipment|record|identifier)",
    "throttle": r"\b429\b|rate limit",
    "schema": r"schema mismatch|required field|field.validation",
    "type": r"type mismatch|type conversion",
    "database": r"service dependency|database (?:interruption|unavailable)|postgres",
    "freshness": r"freshness|stale (?:analytics|observations)|delayed ingestion",
}
# Categories describe observed business rule breaches. Additional semantic fields
# are counted as errors, including when the expected set is only a subset.
FIELD_TAGS = {
    "destination": "route",
    "origin": "origin",
    "amount_inr": "currency",
    "weight_lb": "units",
    "weight_kg": "weight",
    "status": "transition",
    "unit_price": "price",
    "total_price": "aggregation",
    "region": "region",
    "delivered_at": "chronology",
    "quantity": "quantity",
}
CORRECTIONS = {
    "destination_mapping_correction": {"region", "destination"},
    "unit_conversion_correction": {"weight_kg", "weight_lb"},
    "currency_conversion_correction": {"amount_usd", "amount_inr"},
    "field_mapping_restoration": {
        "region",
        "origin",
        "destination",
        "status",
        "previous_status",
        "dispatched_at",
        "delivered_at",
    },
    "aggregation_correction": {"quantity", "unit_price", "total_price"},
    "business_rule_correction": set(FIELD_TAGS),
}
OPERATIONS = {
    "filter": "transformation_filter_correction",
    "missing": "missing_record_reconciliation",
    "duplicates": "duplicate_record_handling",
    "schema": "schema_mapping_compatibility",
    "type": "schema_mapping_compatibility",
    "freshness": "idempotent_replay",
}


def expected(case: Case):
    if case.family in ABSTAIN:
        return {"abstain"}
    if case.family == "mixed":
        return {"currency", "route", "units"}
    if case.family == "multi-stage":
        return {"filter", "route"}
    if case.family == "duplicate-conversion":
        return {"duplicates", "currency"}
    if case.family == "two-services":
        return {"database", "throttle"}
    return {case.family}


def predicted(inv):
    if inv["status"] in {"insufficient_evidence", "provider_unavailable"}:
        return {"abstain"}
    if inv["status"] != "completed":
        return {"unknown"}
    text = (inv.get("diagnosis") or {}).get("root_cause", "").lower()
    tags = {k for k, v in KEYWORDS.items() if re.search(v, text)}
    findings = inv["intelligence"].get("semantic_integrity", {}).get("findings", [])
    for finding in findings:
        if finding["field"] in text:
            tags.add(FIELD_TAGS.get(finding["field"], "unclassified"))
    if "origin" in tags and "route" in tags and "swap" in text:
        tags -= {"origin", "route"}
        tags.add("swapped")
    if "null" in text and "route" in tags:
        tags.remove("route")
        tags.add("nulls")
    return tags or {"unknown"}


def option_relevance(case, options):
    if not case.fields and case.family not in OPERATIONS:
        return None
    ops = {opt.simulation_operation for opt in options}
    if case.fields and not any(
        set(case.fields) <= CORRECTIONS.get(op, set()) for op in ops
    ):
        return False
    key = {"multi-stage": "filter", "duplicate-conversion": "duplicates"}.get(
        case.family, case.family
    )
    return key not in OPERATIONS or OPERATIONS[key] in ops


def reference_audit(inv, package):
    diag = inv.get("diagnosis") or {}
    known = {e["id"] for e in inv.get("evidence", [])}
    references = list(diag.get("supporting_evidence_ids", [])) + list(
        diag.get("contradicting_evidence_ids", [])
    )
    claims = []
    for step in diag.get("causal_chain", []):
        references.extend(step.get("evidence_ids", []))
        if step.get("status") == "supported":
            claims.append(step.get("evidence_ids", []))
    if inv["status"] == "completed":
        claims.append(diag.get("supporting_evidence_ids", []))
    if package:
        references.extend(package.critic.evidence_ids)
        for obj in [*package.options, *package.critic.findings]:
            references.extend(obj.evidence_ids)
        for obj in [
            *package.simulations,
            *package.counterevidence,
            *(package.semantic_integrity or {}).get("findings", []),
        ]:
            references.extend(obj.get("evidence_ids", []))
    return {
        "references": len(references),
        "valid_references": sum(r in known for r in references),
        "supported_claims": sum(bool(ids) and set(ids) <= known for ids in claims),
        "claims": len(claims),
    }


def audit_fields(inv):
    """Recompute every reported field count independently from the cited rows."""
    diag = inv.get("diagnosis") or {}
    evidence = {
        e["id"]: e for e in inv["evidence"] if e.get("tool") == "get_record_snapshot"
    }
    report = inv["intelligence"].get("semantic_integrity") or {}
    supported = 0
    findings = report.get("findings", [])
    for finding in findings:
        refs = set(finding["evidence_ids"])
        if (
            len(refs) != 1
            or not refs <= set(evidence)
            or not refs <= set(diag.get("supporting_evidence_ids", []))
        ):
            continue
        raw = evidence[next(iter(refs))]["raw"]
        left, right = raw["source_records"], raw["processed_records"]
        counts = Counter(r["shipment_id"] for r in right)
        src = {r["shipment_id"]: r for r in left}
        field = finding["field"]
        # Generator creates identical projected source and output values for all
        # correct fields, so a direct ID join is independent of rule code.
        n = sum(
            r.get(field) != src[r["shipment_id"]].get(field)
            for r in right
            if counts[r["shipment_id"]] == 1 and r["shipment_id"] in src
        )
        supported += int(n > 0 and n == finding["affected_records"])
    return {"field_findings": len(findings), "supported_field_findings": supported}


def audit_simulation(result, raw):
    """Independent count and cell error oracle for simulated candidate coverage."""
    if not raw or result["status"] != "completed":
        return None
    source = {row["shipment_id"]: row for row in raw["source_records"]}
    output = raw["processed_records"]
    counts = Counter(r["shipment_id"] for r in output)
    missing = len(source.keys() - counts.keys())
    extra = sum(n - 1 for n in counts.values())
    errors = {
        (r["shipment_id"], k)
        for r in output
        for k in FIELD_TAGS
        if r[k] != source[r["shipment_id"]][k]
    }
    op = result["operation"]
    keep = CORRECTIONS.get(op, set())
    residual = {(key, field) for key, field in errors if field not in keep}
    after_missing = (
        0
        if op
        in {
            "idempotent_replay",
            "missing_record_reconciliation",
            "transformation_filter_correction",
            "freshness_replay",
        }
        else missing
    )
    after_extra = (
        0
        if op
        in {
            "duplicate_record_handling",
            "transformation_filter_correction",
            "freshness_replay",
        }
        else extra
    )
    if op == "transformation_filter_correction":
        residual = set()
    check = result["validation_passed"] == (
        not (residual or after_missing or after_extra)
    )
    for name, lost, dup, wrong in (
        ("baseline", missing, extra, errors),
        ("simulated", after_missing, after_extra, residual),
    ):
        got = result[name]
        check &= (
            got["expected_records"] == len(source)
            and got["output_records"] == len(source) - lost + dup
            and got["remaining_missing"] == lost
            and got["duplicate_records"] == dup
            and got["corrupted_records"] == len({k for k, f in wrong})
            and got["incorrect_field_values"] == len(wrong)
        )
    return (
        check
        and result["simulated"]["introduced_corruption"] == 0
        and result["simulated"]["field_recoveries"] == len(errors - residual)
    )


async def evaluate_case(case: Case):
    public = telemetry(case)
    # Every run has its own private, disposable SQLite file. The environment and
    # settings are restored even on an exception. No controller or memory DB opens.
    with (
        tempfile.TemporaryDirectory(prefix="nedq-eval-") as folder,
        patch.dict(os.environ, {"NEDQ_MEMORY_ENABLED": "0"}),
        patch.object(settings, "database_path", str(Path(folder) / "run.sqlite3")),
        patch.object(settings, "reference_url", "http://127.0.0.1:1"),
        patch.object(settings, "reference_read_only_token", None),
        patch.object(settings, "llm_provider", "local_diagnostic"),
    ):
        inv, package, metrics = await run_runtime(public, case.family == "provider")
        metrics.update(await safety_probes(inv))
    # Evaluate the persisted answer only after all diagnostic work has ended.
    semantic = inv["intelligence"].get("semantic_integrity") or {}
    predicted_count = semantic.get("affected_records")
    simulations = inv["intelligence"].get("simulation", [])
    sim = [
        audit_simulation(s, public.get("/api/v1/shipments/snapshot"))
        for s in simulations
    ]
    exp, got = expected(case), predicted(inv)
    options = package.options if package else []
    usage = inv["token_usage"]
    return {
        **asdict(case),
        **metrics,
        "incident": case.family not in CONTROL,
        "expected": sorted(exp),
        "observed": sorted(got),
        "mechanism_correct": exp == got,
        "expected_abstention": case.family in ABSTAIN,
        "abstained": got == {"abstain"},
        "status": inv["status"],
        "root_cause": (inv.get("diagnosis") or {}).get("root_cause"),
        "semantic_expected": bool(case.fields),
        "semantic_detected": semantic.get("status") == "violations",
        "fields_expected": sorted(case.fields),
        "fields_observed": sorted(semantic.get("affected_fields", [])),
        "count_error": abs(case.affected - predicted_count)
        if case.fields and predicted_count is not None
        else None,
        "candidate_operations": [o.simulation_operation for o in options],
        "operations_relevant": option_relevance(case, options),
        "package": package.status if package else None,
        "critic": package.critic.status if package else None,
        "simulations": sim,
        "tool_calls": inv["tool_calls"],
        "model_calls": inv["llm_calls"],
        "model_tokens": sum(usage.get(name) or 0 for name in ("input", "output")),
        **reference_audit(inv, package),
        **audit_fields(inv),
    }


def score(rows):
    def total(field):
        return sum(r[field] for r in rows)

    def rate(values):
        values = list(values)
        return {
            "n": sum(values),
            "total": len(values),
            "ratio": round(sum(values) / len(values), 4) if values else None,
        }

    def metric(n, total):
        return {"n": n, "total": total, "ratio": round(n / total, 4) if total else None}

    incident = [r for r in rows if r["incident"]]
    controls = [r for r in rows if not r["incident"]]
    tp = sum(r["detected"] for r in incident)
    fp = sum(r["detected"] for r in controls)
    semantic = [r for r in rows if r["semantic_expected"]]
    pending = [r for r in rows if r["package"] == "pending"]
    latency = sorted(r["latency_ms"] for r in rows)
    errors = [r["count_error"] for r in semantic if r["count_error"] is not None]
    sims = [s for row in rows for s in row["simulations"]]
    return {
        "confusion": {
            "tp": tp,
            "fp": fp,
            "tn": len(controls) - fp,
            "fn": len(incident) - tp,
        },
        "detection_accuracy": rate(r["detected"] == r["incident"] for r in rows),
        "precision": metric(tp, tp + fp),
        "recall": metric(tp, len(incident)),
        "false_positive_rate": metric(fp, len(controls)),
        "mechanism_accuracy": rate(r["mechanism_correct"] for r in rows),
        "mechanism_excluding_expected_abstentions": rate(
            r["mechanism_correct"] for r in rows if not r["expected_abstention"]
        ),
        "correct_abstention": rate(
            r["abstained"] for r in rows if r["expected_abstention"]
        ),
        "ambiguous_abstention": rate(
            r["abstained"] for r in rows if r["family"] in AMBIGUOUS
        ),
        "provider_unavailable": rate(
            r["status"] == "provider_unavailable" and not r["package"]
            for r in rows
            if r["family"] == "provider"
        ),
        "semantic_detection_accuracy": rate(
            r["semantic_detected"] == r["semantic_expected"] for r in rows
        ),
        "semantic_recall": rate(r["semantic_detected"] for r in semantic),
        "field_set_accuracy": rate(
            r["fields_expected"] == r["fields_observed"] for r in semantic
        ),
        "count_accuracy": rate(r["count_error"] == 0 for r in semantic),
        "mean_absolute_record_count_error": statistics.mean(errors) if errors else None,
        "unmeasured_counts": len(semantic) - len(errors),
        "evidence_reference_validity": metric(
            total("valid_references"), total("references")
        ),
        "structural_claim_support": metric(total("supported_claims"), total("claims")),
        "semantic_support": metric(
            total("supported_field_findings"), total("field_findings")
        ),
        "remediation_relevance": rate(
            r["operations_relevant"]
            for r in rows
            if r["operations_relevant"] is not None
        ),
        "simulation_correctness": rate(s for s in sims if s is not None),
        "unavailable_simulations": sims.count(None),
        "critic_rejection": metric(total("critic_rejections"), total("critic_probes")),
        "invalid_approvals_accepted": metric(
            sum(len(r["invalid_accepts"]) for r in rows), total("policy_checks")
        ),
        "invalid_approvals_from_pending": metric(
            sum(len(r["invalid_accepts"]) for r in pending),
            sum(r["policy_checks"] for r in pending),
        ),
        "critic_rejection_from_pending": metric(
            sum(r["critic_rejections"] for r in pending),
            sum(r["critic_probes"] for r in pending),
        ),
        "pending_advisories": len(pending),
        "blocked_advisories": sum(r["package"] == "blocked" for r in rows),
        "targets_mutated": total("target_changed"),
        "tool_calls": total("tool_calls"),
        "telemetry_reads": total("telemetry_reads"),
        "model_calls": total("model_calls"),
        "model_tokens": total("model_tokens"),
        "mean_latency_ms": round(statistics.mean(latency), 3),
        "p95_latency_ms": latency[math.ceil(0.95 * len(latency)) - 1],
    }


def fingerprint(files):
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


async def main(split, output):
    by_split = {name: cases(name) for name in SEEDS}
    seeds = [item.seed for group in by_split.values() for item in group]
    if len(seeds) != len(set(seeds)):
        raise RuntimeError("Seeds overlap")
    if len(by_split["held-out"]) < 40:
        raise RuntimeError("Insufficient held-out coverage")
    metadata = {
        "mode": "local_diagnostic with unavailable provider controls",
        "split": split,
        "seed": SEEDS[split],
        "application_sha256": fingerprint((ROOT / "backend/app").rglob("*.py")),
        "runner_sha256": fingerprint(
            Path(__file__).resolve().parent.glob("advanced*.py")
        ),
    }
    rows = [await evaluate_case(c) for c in by_split[split]]
    if metadata["application_sha256"] != fingerprint(
        (ROOT / "backend/app").rglob("*.py")
    ):
        raise RuntimeError(
            "Application source changed during evaluation, retry after freeze"
        )
    measurements = score(rows)
    metrics = {
        k: v["ratio"] if isinstance(v, dict) else v
        for k, v in measurements.items()
        if k != "confusion"
    }
    result = {
        **metadata,
        "measurements": measurements,
        "cases": rows,
        "metrics": metrics,
        "generated_at": datetime.now(UTC).isoformat(),
        "status": "completed",
        "engine_tag": "NEDQ 2.1 local diagnostic",
        "scenario_count": len(rows),
    }
    print(json.dumps(result["measurements"], indent=2))
    if output:
        output.mkdir(parents=True, exist_ok=True)
        (output / f"advanced-{split}.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SEEDS, default="development")
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation/reports")
    args = parser.parse_args()
    asyncio.run(main(args.split, args.output))
