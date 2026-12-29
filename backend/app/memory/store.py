"""A small exact vector index in NEDQ's SQLite database, never the monitored database."""

from __future__ import annotations

import re
from contextlib import contextmanager
from time import perf_counter
from typing import Any

from app.approval.models import ApprovalPackage, utc_now
from app.approval.planner import plan_options
from app.approval.service import source_digest
from app.approval.store import get_package, list_packages
from app.connectors.reference import redact
from app.memory.embedding import DIMENSION, Keyword, MiniLM, enabled, encoder
from app.memory.models import Entry, History, Match, Results, Search, Status
from app.storage import get_investigation, session


@contextmanager
def _store():
    with session() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS memory_incidents (investigation_id TEXT PRIMARY KEY, "
            "package_id TEXT NOT NULL, version INTEGER NOT NULL, domain TEXT NOT NULL, "
            "entry TEXT NOT NULL, vector BLOB NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS memory_exclusions (investigation_id TEXT PRIMARY KEY)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS memory_history (event TEXT NOT NULL)")
        yield db


def _clean(value: str) -> str:
    # Never include raw evidence, tool arguments, reviewer names or review comments.
    text = re.sub(r"(?i)https?://\S+", "[URL]", value)
    text = re.sub(r"(?i)\b(?:sk-|AIza|ghp_|hf_)[\w-]{12,}", "[REDACTED]", text)
    return " ".join(redact(text).split())[:600]


def _excluded(inv: dict[str, Any]) -> bool:
    signal = inv.get("signal") or {}
    return (
        any(inv.get(k) or signal.get(k) for k in ("evaluation", "test_fixture", "ground_truth"))
        or str(inv.get("id", "")).startswith(("eval", "test-", "fixture-"))
        or any(str(e.get("source", "")).startswith("synthetic://") for e in inv.get("evidence", []))
    )


def _eligible(package: ApprovalPackage) -> bool:
    if (
        package.status != "approved"
        or package.blockers
        or not package.decisions
        or package.decisions[-1].action != "approve"
        or not package.recommended_option_id
        or not package.supporting_evidence
        or package.critic.status != "accepted"
    ):
        return False
    investigation = get_investigation(package.investigation_id)
    return bool(
        investigation
        and investigation.get("status") == "completed"
        and not _excluded(investigation)
        and source_digest(investigation) == package.source_digest
    )


def _summary(rows: list[dict[str, Any]]) -> str:
    return _clean(
        " · ".join(
            f"{row.get('tool', 'observation')} {row.get('summary') or ''}" for row in rows[:4]
        )
    )


def _record(package: ApprovalPackage, model: MiniLM | Keyword) -> tuple:
    option = next(o for o in package.options if o.id == package.recommended_option_id)
    checks = [
        f"{s.get('operation', 'simulation')} {s.get('status', 'unknown')} "
        f"(validation passed = {s.get('validation_passed', 'unreported')})"
        for s in package.simulations
    ]
    entry = Entry(
        incident_id=_clean(package.incident_id),
        investigation_id=_clean(package.investigation_id),
        failure_domain=_clean(package.failure_domain),
        symptoms=_clean(package.summary),
        root_cause=_clean(package.root_cause),
        evidence_summary=_summary(package.supporting_evidence),
        recommendation=_clean(option.title),
        option_id=option.id,
        validation_results=_clean(" · ".join(checks) or "Simulation validation unavailable."),
        review_status="approved",
        timestamp=package.decisions[-1].created_at,
        source=f"Approval {package.id} v{package.version}",
        model_version=model.model_version,
        embedding_version=model.version,
    )
    return (
        entry.investigation_id,
        package.id,
        package.version,
        entry.failure_domain,
        entry.model_dump_json(),
        model.encode(entry.document),
    )


_INSERT = (
    "INSERT OR REPLACE INTO memory_incidents "
    "SELECT ?,?,?,?,?,? WHERE NOT EXISTS "
    "(SELECT 1 FROM memory_exclusions WHERE investigation_id=?)"
)


def index_approved(package: ApprovalPackage) -> bool:
    """Accept only an actual saved latest version, never a caller-supplied summary."""
    if not enabled() or get_package(package.id) != package or not _eligible(package):
        return False
    record = _record(package, encoder())
    with _store() as db:
        return bool(db.execute(_INSERT, (*record, record[0])).rowcount)


def remove(identifier: str) -> bool:
    with _store() as db:
        deleted = db.execute(
            "DELETE FROM memory_incidents WHERE investigation_id=?", (identifier,)
        ).rowcount
        if deleted:
            db.execute("INSERT OR IGNORE INTO memory_exclusions VALUES (?)", (identifier,))
        return bool(deleted)


def rebuild() -> Status:
    if enabled():
        model = encoder()
        with _store() as db:
            excluded = {
                row[0] for row in db.execute("SELECT investigation_id FROM memory_exclusions")
            }
        # Build outside the write transaction. A failed inference leaves the previous index intact.
        records = [
            _record(p, model)
            for p in list_packages()
            if p.investigation_id not in excluded and _eligible(p)
        ]
        with _store() as db:
            # Preserve concurrent approvals added after the snapshot. Every read revalidates sources.
            db.executemany(_INSERT, [(*row, row[0]) for row in records])
    return status()


def _entries(domain: str | None = None):
    with _store() as db:
        rows = db.execute(
            "SELECT * FROM memory_incidents WHERE (? IS NULL OR domain=?) ORDER BY investigation_id",
            (domain, domain),
        ).fetchall()
    for row in rows:
        package = get_package(row["package_id"])
        if not package or package.version != row["version"] or not _eligible(package):
            with _store() as db:
                db.execute(
                    "DELETE FROM memory_incidents WHERE investigation_id=? AND version=?",
                    (row["investigation_id"], row["version"]),
                )
            continue
        yield Entry.model_validate_json(row["entry"]), row["vector"]


def _compatible(model: MiniLM | Keyword, entry: Entry, vector: bytes) -> bool:
    return entry.embedding_version == model.version and (
        len(vector) == 4 * DIMENSION if isinstance(model, MiniLM) else bool(vector)
    )


def status() -> Status:
    if not enabled():
        return Status(
            mode="disabled",
            model="Disabled",
            model_version="",
            embedding_version="",
            indexed_count=0,
            index_health="Disabled",
            history=[],
        )
    model = encoder()
    compatible = [_compatible(model, entry, vector) for entry, vector in _entries()]
    with _store() as db:
        history = db.execute(
            "SELECT event FROM memory_history ORDER BY rowid DESC LIMIT 20"
        ).fetchall()
    return Status(
        mode=model.mode,
        model=model.model,
        model_version=model.model_version,
        embedding_version=model.version,
        indexed_count=sum(compatible),
        index_health=(
            "Rebuild required" if not all(compatible) else "Ready" if compatible else "Empty"
        ),
        history=[History.model_validate_json(row["event"]) for row in history],
    )


def search(body: Search) -> Results:
    if not enabled():
        return Results(mode="disabled", model="Disabled")
    started = perf_counter()
    model = encoder()
    query = model.encode(_clean(body.query))
    matches = []
    for entry, vector in _entries(body.failure_domain):
        if entry.investigation_id == body.exclude_investigation_id:
            continue
        if not _compatible(model, entry, vector):
            # Never compare vectors from different models. Rebuild is explicit.
            continue
        score = model.similarity(query, vector)
        if score > 0 and score >= body.threshold:
            matches.append(Match(**entry.model_dump(), similarity=round(score, 6)))
    matches.sort(key=lambda item: item.similarity, reverse=True)
    results = matches[: body.top_k]
    latency = round((perf_counter() - started) * 1000, 3)
    event = History(
        timestamp=utc_now(), mode=model.mode, latency_ms=latency, result_count=len(results)
    )
    with _store() as db:
        db.execute("INSERT INTO memory_history VALUES (?)", (event.model_dump_json(),))
        db.execute(
            "DELETE FROM memory_history WHERE rowid NOT IN (SELECT rowid FROM memory_history ORDER BY rowid DESC LIMIT 20)"
        )
    return Results(mode=model.mode, model=model.model, latency_ms=latency, results=results)


def lookup_leads(inv: dict[str, Any]) -> dict[str, Any]:
    """Cross-check a historical option using only independently derived current evidence."""
    if not enabled() or _excluded(inv):
        return Results(mode="disabled", model="Disabled").model_dump()
    signal = inv.get("signal") or {}
    diagnosis = inv.get("diagnosis") or {}
    supported = set(diagnosis.get("supporting_evidence_ids") or [])
    observations = [e for e in inv.get("evidence", []) if e.get("id") in supported]
    text = f"{signal.get('domain', '')} {signal.get('summary', '')} {_summary(observations)}"
    if not text.strip():
        return Results(mode="disabled", model="No current observations").model_dump()
    results = search(Search(query=text[:2000], top_k=3, exclude_investigation_id=inv["id"]))
    options = {o.id: o for o in plan_options(inv)}
    known = {e["id"] for e in observations}
    for lead in results.results:
        option = options.get(lead.option_id)
        lead.comparison = "Current evidence does not independently support this recommendation."
        if option and option.evidence_ids and set(option.evidence_ids) <= known:
            lead.current_evidence_ids = option.evidence_ids
            lead.comparison = (
                "Current evidence independently supports reviewing the same option. "
                "The earlier cause remains a lead only."
            )
    return results.model_dump()
