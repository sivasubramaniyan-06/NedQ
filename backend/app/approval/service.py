"""Build versioned advisory packages and enforce the human approval gate."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from app.approval.models import ApprovalPackage, CriticReview
from app.approval.planner import plan_options
from app.connectors.reference import redact


def source_digest(investigation: dict[str, Any]) -> str:
    # Include all material inputs to the advisory. Progress events and timestamps
    # that do not affect the diagnosis are excluded.
    investigation = redact(investigation)
    material = {
        key: investigation.get(key)
        for key in (
            "id",
            "status",
            "signal",
            "diagnosis",
            "evidence",
            "hypotheses",
            "timeline",
            "dependencies",
            "token_usage",
            "tool_calls",
            "llm_calls",
            "intelligence",
        )
    }
    # Interactive experiments and trace timestamps do not revise a sealed recommendation.
    material["intelligence"] = {
        k: v
        for k, v in (material.get("intelligence") or {}).items()
        if k not in {"manual_simulations", "events", "agents"}
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode()).hexdigest()


def build_package(
    investigation: dict[str, Any],
    *,
    simulation: dict[str, Any] | list[dict[str, Any]] | None = None,
    critic: CriticReview | dict[str, Any] | None = None,
    business_impact: dict[str, Any] | None = None,
    package_id: str | None = None,
    version: int = 1,
    revision_feedback: str | None = None,
) -> ApprovalPackage:
    investigation = redact(investigation)
    intelligence = investigation.get("intelligence") or {}
    simulation = simulation if simulation is not None else intelligence.get("simulation")
    simulations = simulation if isinstance(simulation, list) else [simulation] if simulation else []
    critic = critic if critic is not None else intelligence.get("critic")
    business_impact = business_impact or intelligence.get("impact")
    diagnosis = investigation.get("diagnosis") or {}
    signal = investigation.get("signal") or {}
    records = {
        row.get("id"): row
        for row in investigation.get("evidence", [])
        if isinstance(row, dict) and row.get("id")
    }
    support_ids = diagnosis.get("supporting_evidence_ids") or []
    opposing_ids = diagnosis.get("contradicting_evidence_ids") or []
    options = plan_options(investigation)
    review = CriticReview.model_validate(critic or {})
    blockers: list[str] = []
    confidence = str(diagnosis.get("confidence_band") or "insufficient_evidence")
    if investigation.get("status") != "completed" or confidence not in {"high", "medium"}:
        blockers.append("The investigation has not established a sufficiently supported diagnosis.")
    if opposing_ids:
        blockers.append("Opposing evidence requires resolution before approval.")
    if not support_ids or not set(support_ids + opposing_ids) <= records.keys():
        blockers.append("Diagnosis evidence references are missing or invalid.")
    for step in diagnosis.get("causal_chain") or []:
        if not isinstance(step, dict) or not set(step.get("evidence_ids") or []) <= records.keys():
            blockers.append("A causal link cites evidence outside this investigation.")
    if not any(
        step.get("status") == "supported"
        and step.get("step") == "failure_mechanism"
        and step.get("evidence_ids")
        and set(step["evidence_ids"]) <= set(support_ids)
        for step in diagnosis.get("causal_chain", [])
        if isinstance(step, dict)
    ):
        blockers.append("A supported mechanism with current citations is required.")
    if not options:
        blockers.append("No supported remediation option can be planned from retrieved evidence.")
    for option in options:
        if (
            not option.evidence_ids
            or not set(option.evidence_ids) <= records.keys()
            or not set(option.evidence_ids).intersection(support_ids)
        ):
            blockers.append("A remediation option lacks supporting diagnosis evidence.")
    if review.status != "accepted":
        blockers.append("Independent review has not accepted the recommendation.")
    if review.critical_contradictions or any(f.severity == "critical" for f in review.findings):
        blockers.append("Critical contradictions remain unresolved.")
    if (
        not set(review.evidence_ids + [i for f in review.findings for i in f.evidence_ids])
        <= records.keys()
    ):
        blockers.append("Independent review cites unknown evidence.")
    if review.status == "accepted" and not review.evidence_ids:
        blockers.append("Independent review has no evidence citations.")
    evidence_review = intelligence.get("evidence_review") or {}
    if isinstance(evidence_review, dict) and evidence_review.get("blocks_approval"):
        blockers.append("Evidence review has unresolved conflicts or incomparable scope.")
    # A failed simulation cannot support a recommendation. Unavailable simulations
    # remain visible and are never represented as successful.
    semantic = intelligence.get("semantic_integrity") or {}
    if semantic.get("status") == "violations":
        if (
            not semantic.get("evidence_ids")
            or not set(semantic["evidence_ids"]) <= set(support_ids)
            or any(
                not f.get("evidence_ids") or not set(f["evidence_ids"]) <= set(support_ids)
                for f in semantic.get("findings", [])
            )
        ):
            blockers.append("Semantic findings lack verified current evidence.")
        if not semantic.get("findings") or not semantic.get("identity_match"):
            blockers.append("Field validation requires an unambiguous identity match.")
    if 'simulation' in intelligence or 'agents' in intelligence or semantic.get('status')=='violations':
        for option in options:
            if option.simulation_operation and not any(
                result.get("option_id") == option.id
                and result.get("operation") == option.simulation_operation
                and result.get("status") == "completed"
                and result.get("validation_passed")
                and result.get("evidence_ids")
                for result in simulations
            ):
                blockers.append("A required candidate simulation is missing or unsuccessful.")
    for result in simulations or []:
        outcome = result.get("simulated") or {}
        if (
            outcome.get("introduced_corruption")
            or outcome.get("corrupted_records")
            or outcome.get('unverified_records')
            or any(outcome.get(k) for k in ('remaining_missing','unexpected_records','duplicate_records','invalid_records','business_rule_violations','contract_violations'))
        ):
            blockers.append("Simulation introduced corruption or left records unresolved.")
        if not set(result.get("evidence_ids") or []) <= records.keys():
            blockers.append("A simulation cites unknown evidence.")
        if result.get("status") == "rejected" or (
            result.get("status") == "completed" and result.get("validation_passed") is False
        ):
            blockers.append("A simulation rejected or failed validation for a candidate.")
    blockers = list(dict.fromkeys(blockers))
    selected = options[0] if options else None
    return ApprovalPackage(
        id=package_id or f"pkg-{uuid.uuid4().hex[:12]}",
        version=version,
        incident_id=str(signal.get("id") or f"incident-{investigation.get('id', 'unknown')}"),
        investigation_id=str(investigation["id"]),
        source_digest=source_digest(investigation),
        summary=str(signal.get("summary") or "Investigation advisory"),
        severity=str(signal.get("severity") or "unknown"),
        failure_domain=str(signal.get("domain") or "unknown"),
        affected_services=diagnosis.get("affected_services") or [],
        timeline=investigation.get("timeline") or [],
        root_cause=str(
            diagnosis.get("root_cause") or "Insufficient evidence to establish a root cause."
        ),
        causal_chain=diagnosis.get("causal_chain") or [],
        confidence=confidence,
        supporting_evidence=[records[item] for item in support_ids if item in records],
        contradicting_evidence=[records[item] for item in opposing_ids if item in records],
        missing_information=diagnosis.get("missing_information") or [],
        hypotheses=investigation.get("hypotheses") or [],
        options=options,
        recommended_option_id=selected.id if selected else None,
        recommendation_justification=selected.rationale
        if selected
        else "No supported option is available.",
        business_impact=business_impact
        or {
            "confirmed": [],
            "estimated": [],
            "potential": [],
            "unknown": ["Business impact has not been assessed."],
        },
        simulations=simulations or [],
        semantic_integrity=semantic or None,
        historical_incidents=(intelligence.get("memory") or {}).get("matches", []),
        counterevidence=intelligence.get("counterevidence", []),
        assumptions=list(dict.fromkeys(a for s in simulations for a in s.get("assumptions", []))),
        critic=review,
        usage={
            key: investigation.get(key)
            for key in ("mode", "provider", "model", "tool_calls", "llm_calls", "token_usage")
        },
        investigation_trace=investigation.get("events") or [],
        status="blocked" if blockers else "pending",
        blockers=blockers,
        revision_feedback=revision_feedback,
    )
