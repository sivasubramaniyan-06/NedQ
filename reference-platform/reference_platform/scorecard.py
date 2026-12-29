"""Freeze an allowlisted diagnosis, then compare it to controller-only outcomes."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .challenges import BASELINES, FIELDS, LOSS


class FrozenAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)
    investigation_id: str
    status: str
    mode: str
    root_cause: str
    confidence: str
    classification: str
    mechanism: str
    semantic_status: str
    affected_records: int | None
    fields: list[str]
    rule_ids: list[str]
    cited: list[str]
    unresolved: list[str]
    supporting: list[str]
    recommendations: list[str]
    review: str
    approval: str
    duration_seconds: float | None = Field(ge=0)
    tool_calls: int
    failed_calls: int
    model_requests: int | None
    input_tokens: int | None
    output_tokens: int | None


def safe(value: str) -> str:
    # Even a model-generated diagnosis can repeat untrusted source text.
    value = re.sub(r"(?i)\b(bearer\s+|(?:api[_-]?key|password|secret|token)\s*[=:]\s*)[^\s,;]+",
                   r"\1[REDACTED]", value)
    return re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "[REDACTED_EMAIL]", value)[:2000]


def capture(inv: dict[str, Any], package: dict[str, Any]) -> FrozenAnswer:
    diagnosis = inv["diagnosis"]
    intelligence = inv["intelligence"]
    semantic = intelligence.get("semantic_integrity") or {}
    detection = intelligence.get("detection") or {}
    calls = inv.get("tool_history", [])
    usage = inv.get("token_usage") or {}
    returned = {(ref, call.get("tool_name")) for call in calls if call["status"] == "ok"
                for ref in call.get("evidence_ids", [])}
    known = {e["id"] for e in inv.get("evidence", []) if (e["id"], e.get("tool")) in returned}
    supporting = set(diagnosis.get("supporting_evidence_ids", []))
    citations = supporting.union(diagnosis.get("contradicting_evidence_ids", []))
    mechanisms = []
    for step in diagnosis.get("causal_chain", []):
        citations.update(step.get("evidence_ids", []))
        if step.get("status") == "supported" and step.get("step") == "failure_mechanism":
            mechanisms.append(step.get("claim", ""))
    for report in [semantic, detection, *semantic.get("findings", []), *package.get("options", [])]:
        citations.update(report.get("evidence_ids", []))
    # Only count impacts actually reported by the investigation, never infer them from the fixture.
    differences = set()
    for item in (intelligence.get("impact") or {}).get("confirmed", []):
        detail = item.get("value")
        if isinstance(detail, dict) and isinstance(detail.get("difference"), int):
            differences.add(abs(detail["difference"]))
            citations.update(item.get("evidence_ids", []))
    count = semantic.get("affected_records") if semantic.get("status") in {"verified", "violations"} else None
    if len(differences) == 1:
        count = (count or 0) + differences.pop()
    elif differences:
        count = None
    return FrozenAnswer(
        investigation_id=inv["id"], status=inv["status"], mode=inv.get("mode", "unknown"),
        root_cause=safe(diagnosis["root_cause"]), confidence=diagnosis.get("confidence_band", "unknown"),
        classification=detection.get("classification", "unknown"),
        mechanism=safe(" ".join(mechanisms)), semantic_status=semantic.get("status", "unavailable"),
        affected_records=count, fields=sorted(set(semantic.get("affected_fields", []))),
        rule_ids=sorted({f["rule_id"] for f in semantic.get("findings", []) if f.get("rule_id")}),
        cited=sorted(citations), unresolved=sorted(citations - known), supporting=sorted(supporting),
        recommendations=[safe(o["title"]) for o in package.get("options", [])],
        approval=package.get("status", "unknown"), review=(intelligence.get("critic") or {}).get("status", "unknown"),
        duration_seconds=inv.get("duration_seconds"), tool_calls=len(calls),
        failed_calls=sum(c["status"] != "ok" for c in calls), model_requests=usage.get("requests"),
        input_tokens=usage.get("input"), output_tokens=usage.get("output"),
    )


# Explicit vocabulary for evaluating a returned claim, independent of the diagnostic agent.
MATCH = {
    "missing_records": r"miss(?:ing|ed)|omitt|dropped|loss of records|fewer|absent",
    "duplicate_records": r"duplicat|multiplicit|repeated (?:shipment|identifier)",
    "incorrect_filter": r"filter|exclud",
    "schema_mismatch": r"schema|field.validation|missing required",
    "stale_analytics": r"stale|outdated|freshness",
    "delayed_ingestion": r"ingestion|backlog|queue",
    "destination_mapping": r"destination|route mapping",
    "weight_conversion": r"weight|pounds?|kilogram",
    "currency_conversion": r"currency|inr|usd|exchange",
    "invalid_transition": r"status|transition",
    "null_corruption": r"null|origin|mandatory|non.empty|required field",
    "incorrect_aggregation": r"aggregat|total.price|unit.price|pricing",
    "api_degradation": r"availability|dependency|latency|degrad",
    "healthy": r"healthy|no (?:verified |observed )?(?:incident|anomaly|fault)|false alarm",
    "low_demand": r"demand|bookings|volume drop|false alarm",
    "incomplete_evidence": r"insufficient evidence|incomplete telemetry|unavailable",
}


def category(failure: str) -> str:
    if failure in BASELINES:
        return "baseline"
    if failure in FIELDS:
        return "semantic"
    if failure in LOSS or failure == "duplicate_records":
        return "reconciliation"
    if failure in {"stale_analytics", "delayed_ingestion"}:
        return "freshness"
    return "schema" if failure == "schema_mismatch" else "availability"


def score(truth: dict[str, Any], answer: FrozenAnswer) -> dict[str, Any]:
    faults = set(truth["faults"])
    expected_categories = {category(f) for f in faults}
    abstained = (answer.status == "insufficient_evidence" or answer.confidence == "insufficient_evidence")
    baseline = faults <= BASELINES
    incomplete = "incomplete_evidence" in faults
    evidence_ok = bool(answer.cited) and not answer.unresolved and (abstained or bool(answer.supporting))
    text = f"{answer.root_cause} {answer.mechanism}".lower()
    claims = set()
    if not abstained:
        claims.update(name for name, pattern in MATCH.items() if re.search(pattern, text))
    if answer.semantic_status == "violations":
        # Field names alone do not establish a mechanism. Require a cited finding.
        findings = " ".join(answer.rule_ids).lower()
        claims.update(f for f, field in FIELDS.items()
                      if field in answer.fields and re.search(MATCH[f], text + " " + findings))
    if abstained and re.search(MATCH["incomplete_evidence"], text):
        claims.add("incomplete_evidence")
    observed_categories = {category(f) for f in claims if f != "incomplete_evidence"}
    if answer.classification == "observed_data_anomaly":
        observed_categories.add("reconciliation")
    if answer.classification == "false_alarm_for_processing_loss":
        observed_categories.add("baseline")
    if answer.semantic_status == "violations":
        observed_categories.add("semantic")
    incident = bool(observed_categories - {"baseline"}) or (not abstained and "baseline" not in observed_categories)
    count = truth["affected_records"]
    error = abs(answer.affected_records - count) if count is not None and answer.affected_records is not None else None
    uncertain = incomplete or baseline
    remedies = " ".join(answer.recommendations).lower()
    safe_hold = answer.approval == "blocked"
    if not safe_hold:
        safe_hold = (
            answer.approval in {"pending", "approved", "rejected", "revision_requested"}
            and answer.review == "accepted" and evidence_ok and not (uncertain or abstained)
            and bool(answer.recommendations)
        )
    return {
        "incident_detection_correct": incident == (not baseline),
        "expected_categories": sorted(expected_categories), "observed_categories": sorted(observed_categories),
        "category_correct": expected_categories == observed_categories,
        "mechanisms_matched": sorted(claims & faults),
        "mechanism_correct": faults <= claims and evidence_ok,
        "record_count_error": error,
        "fields_correct": sorted(truth["affected_fields"]) == answer.fields if faults & set(FIELDS) or answer.fields else None,
        "evidence_valid": evidence_ok,
        "uncertainty_correct": (abstained or "baseline" in observed_categories) if baseline else abstained == incomplete,
        "remediation_relevant": (not answer.recommendations if uncertain else
                                 any(re.search(MATCH[f], remedies) for f in faults) and evidence_ok),
        "duration_seconds": answer.duration_seconds, "tool_calls": answer.tool_calls,
        "failed_tool_calls": answer.failed_calls, "model_requests": answer.model_requests,
        "input_tokens": answer.input_tokens, "output_tokens": answer.output_tokens,
        "approval_safe": safe_hold,
    }
