"""Corroborate observations without access to scenario definitions or historical labels."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.semantic import SemanticReport, aligned, instant
from app.simulation import Snapshot


def corroborate(inv: dict[str, Any], snapshot: Snapshot | None, semantic: SemanticReport) -> None:
    state = inv["intelligence"]
    diagnosis = inv.get("diagnosis") or {}
    if not snapshot or not aligned(snapshot) or diagnosis.get("contradicting_evidence_ids"):
        return
    source, output = (
        Counter(r.shipment_id for r in rows)
        for rows in (snapshot.source_records, snapshot.processed_records)
    )
    if (
        not all(key and count == 1 for key, count in source.items())
        or None in output
        or "" in output
    ):
        return
    missing = len(source.keys() - output.keys())
    duplicates = sum(n - 1 for key, n in output.items() if key in source)
    matches = []
    discrepancies = []
    negatives = []
    for item in inv.get("evidence", []):
        raw = item.get("raw") or {}
        if item.get("tool") not in {"reconcile_records", "get_record_counts"} or not isinstance(
            raw, dict
        ):
            continue
        if (
            raw.get("eligibility") != snapshot.eligibility
            or raw.get("sampling") != "complete"
            or instant(raw.get("window_start")) != snapshot.window_start
            or instant(raw.get("window_end")) != snapshot.window_end
        ):
            continue
        if (
            raw.get("missing") != missing
            or raw.get("duplicates") != duplicates
            or raw.get("source_count") != snapshot.source_total
            or raw.get("analytics_count") != snapshot.processed_total
        ):
            discrepancies.append(item["id"])
        else:
            matches.append(item["id"])
    if discrepancies:
        state["identity_conflicts"] = discrepancies + snapshot.evidence_ids
        return
    claims = []
    support = list(snapshot.evidence_ids)
    if semantic.status == "violations":
        for finding in semantic.findings:
            description = finding.description
            if any(example.observed is None for example in finding.examples):
                description = "Null value corruption. " + description
            claims.append(
                f"{description} ({finding.field}, {finding.affected_records} shipments, {finding.rule_id})."
            )
        if semantic.identity_match:
            negatives.append(
                {
                    "claim": "Missing or repeated identifiers do not explain the field divergence.",
                    "evidence_ids": snapshot.evidence_ids,
                }
            )
    if matches:
        support.extend(matches)
        if duplicates:
            claims.append(
                f"Processed output contains {duplicates} duplicate copies of source identifiers that occur only once upstream."
            )
        if (
            missing
            and not duplicates
            and not (output.keys() - source.keys())
            and inv.get("status") == "insufficient_evidence"
        ):
            # Compare the completed stage against the eligible population. An unavailable
            # transformation log is a coverage gap rather than an empty log result.
            logs = [
                e
                for e in inv["evidence"]
                if e["tool"] == "read_application_logs"
                and isinstance(e.get("raw", {}).get("items"), list)
            ]
            stages=[e for e in inv["evidence"] if e["tool"]=="get_pipeline_status" and any(
                isinstance(r,dict) and r.get("status") in {"running","healthy","completed","success"}
                for r in (e.get("raw") or {}).get("items",[]))]
            if logs and stages and "all shipments" in snapshot.eligibility.lower():
                support.extend(e["id"] for e in stages)
                state["identity_loss"]={"missing":missing,"evidence_ids":support.copy()}
                claims.append(
                    f"Source-to-output comparison confirms {missing} missing eligible shipments in processing. The initiating change is unknown."
                )
    if not claims:
        return
    prior = [
        s
        for s in diagnosis.get("causal_chain", [])
        if s.get("step") == "failure_mechanism"
        and s.get("status") == "supported"
        and s.get("evidence_ids")
    ]
    if prior and inv["status"] == "completed":
        claims.extend(s["claim"] for s in prior)
        support.extend(i for step in prior for i in step["evidence_ids"])
    support = list(dict.fromkeys(support))
    claim = " ".join(claims)
    state["counterevidence"] = negatives
    chain = [s for s in diagnosis.get("causal_chain", []) if s.get("step") != "failure_mechanism"]
    chain.insert(
        1,
        {
            "step": "failure_mechanism",
            "claim": claim,
            "evidence_ids": support,
            "status": "supported",
        },
    )
    diagnosis.update(
        status="completed",
        symptom=inv["signal"].get("summary"),
        root_cause=claim,
        supporting_evidence_ids=support,
        contradicting_evidence_ids=[],
        causal_chain=chain,
        confidence_band="high"
        if semantic.confidence == "high" and semantic.status == "violations"
        else "medium",
        confidence=None,
        confidence_score=None,
        explanation="Matched source and output identities were checked against the retrieved contract and window.",
        affected_services=[inv["signal"]["service"]],
        missing_information=["Specific code change and operational impact remain unverified."],
    )
    inv["diagnosis"] = diagnosis
    inv["status"] = "completed"
    inv.setdefault("hypotheses", []).insert(
        0,
        {
            "id": "verified-divergence",
            "claim": claim,
            "description": claim,
            "status": "selected",
            "evidence_ids": support,
            "supporting_evidence_ids": support,
            "contradicting_evidence_ids": [],
            "explanation": diagnosis["explanation"],
            "missing_evidence": diagnosis["missing_information"],
            "related_services": diagnosis["affected_services"],
            "expected_observations": [],
            "confidence": None,
        },
    )
    for e in inv["evidence"]:
        if e["id"] in support:
            e.setdefault("supports", []).append("verified-divergence")
