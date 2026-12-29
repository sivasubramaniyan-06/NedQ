"""SQLite advisory versions and decisions with transactional policy checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.approval.models import ApprovalDecision, ApprovalPackage, DecisionInput
from app.approval.service import source_digest
from app.storage import session


class ApprovalConflict(ValueError):
    pass


def _schema(db: Any) -> None:
    db.execute(
        "CREATE TABLE IF NOT EXISTS approval_versions (package_id TEXT NOT NULL, version INTEGER NOT NULL, investigation_id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(package_id, version), UNIQUE(investigation_id, version))"
    )


def _latest(db: Any, package_id: str) -> ApprovalPackage | None:
    row = db.execute(
        "SELECT payload FROM approval_versions WHERE package_id=? ORDER BY version DESC LIMIT 1",
        (package_id,),
    ).fetchone()
    return ApprovalPackage.model_validate_json(row["payload"]) if row else None


def get_package(package_id: str) -> ApprovalPackage | None:
    with session() as db:
        _schema(db)
        return _latest(db, package_id)


def list_packages(investigation_id: str | None = None) -> list[ApprovalPackage]:
    with session() as db:
        _schema(db)
        if investigation_id is not None:
            row = db.execute(
                "SELECT payload FROM approval_versions WHERE investigation_id=? ORDER BY version DESC LIMIT 1",
                (investigation_id,),
            ).fetchone()
            return [ApprovalPackage.model_validate_json(row["payload"])] if row else []
        rows = db.execute(
            "SELECT v.payload FROM approval_versions v WHERE v.version=(SELECT MAX(w.version) FROM approval_versions w WHERE w.package_id=v.package_id) ORDER BY v.rowid DESC"
        ).fetchall()
    return [ApprovalPackage.model_validate_json(row["payload"]) for row in rows]


def versions(package_id: str) -> list[ApprovalPackage]:
    with session() as db:
        _schema(db)
        rows = db.execute(
            "SELECT payload FROM approval_versions WHERE package_id=? ORDER BY version DESC",
            (package_id,),
        ).fetchall()
    return [ApprovalPackage.model_validate_json(row["payload"]) for row in rows]


def save_new(package: ApprovalPackage) -> ApprovalPackage:
    with session() as db:
        _schema(db)
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            "SELECT payload FROM approval_versions WHERE investigation_id=? ORDER BY version DESC LIMIT 1",
            (package.investigation_id,),
        ).fetchone()
        if existing:
            return ApprovalPackage.model_validate_json(existing["payload"])
        db.execute(
            "INSERT INTO approval_versions(package_id, version, investigation_id, payload) VALUES(?,?,?,?)",
            (package.id, package.version, package.investigation_id, package.model_dump_json()),
        )
    return package


def decide(
    package_id: str, decision: DecisionInput, investigation: dict[str, Any] | None
) -> ApprovalPackage:
    with session() as db:
        _schema(db)
        db.execute("BEGIN IMMEDIATE")
        package = _latest(db, package_id)
        if package is None:
            raise KeyError(package_id)
        if decision.version != package.version:
            raise ApprovalConflict("This package version is stale. Reload the latest version.")
        if package.status not in {"pending", "blocked"}:
            raise ApprovalConflict("This package already has a final decision.")
        if decision.action == "approve":
            if package.status != "pending" or package.blockers:
                raise ApprovalConflict("Approval is blocked by evidence or review policy.")
            if investigation is None or source_digest(investigation) != package.source_digest:
                raise ApprovalConflict("The investigation changed. Request a new package version.")
            current = datetime.now(UTC)
            for stamp in [
                package.created_at,
                *(e["retrieved_at"] for e in package.supporting_evidence if e.get("retrieved_at")),
            ]:
                try:
                    age = current - datetime.fromisoformat(stamp)
                except (TypeError, ValueError) as exc:
                    raise ApprovalConflict("Invalid advisory timestamp.") from exc
                if age > timedelta(minutes=15) or age < timedelta(0):
                    raise ApprovalConflict("The advisory is stale. Run a fresh investigation.")
            package.status = "approved"
        elif decision.action == "reject":
            package.status = "rejected"
        else:
            package.status = "revision_requested"
        package.decisions.append(
            ApprovalDecision.model_validate(decision.model_dump(exclude={"version"}))
        )
        db.execute(
            "UPDATE approval_versions SET payload=? WHERE package_id=? AND version=?",
            (package.model_dump_json(), package.id, package.version),
        )
    return package


def save_revision(package: ApprovalPackage, previous_version: int) -> ApprovalPackage:
    with session() as db:
        _schema(db)
        db.execute("BEGIN IMMEDIATE")
        previous = _latest(db, package.id)
        if previous is None:
            raise KeyError(package.id)
        if previous.version != previous_version or previous.status != "revision_requested":
            raise ApprovalConflict(
                "A revision requires the latest version to have a revision request."
            )
        if (
            package.version != previous.version + 1
            or package.investigation_id != previous.investigation_id
        ):
            raise ApprovalConflict("Invalid package revision.")
        db.execute(
            "INSERT INTO approval_versions(package_id, version, investigation_id, payload) VALUES(?,?,?,?)",
            (package.id, package.version, package.investigation_id, package.model_dump_json()),
        )
    return package
