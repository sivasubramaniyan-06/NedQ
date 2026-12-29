"""HTTP interface for advisory packages. Decisions never execute a change."""

from __future__ import annotations

import asyncio
import html
import json
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response

from app.approval.models import DecisionInput, PackageInput, RevisionInput
from app.approval.service import build_package
from app.approval.store import (
    ApprovalConflict,
    decide,
    get_package,
    list_packages,
    save_new,
    save_revision,
    versions,
)
from app.storage import get_investigation, save_investigation

router = APIRouter(prefix="/api/v1/approval-packages", tags=["advisory approvals"])
_preparation_locks: dict[str, asyncio.Lock] = {}


def _package(identifier: str):
    package = get_package(identifier)
    if package is None:
        raise HTTPException(404, "Approval package not found.")
    return package


async def _prepare(investigation: dict[str, Any]) -> dict[str, Any]:
    # This import is deferred so the policy and storage remain usable independently.
    from app.intelligence.workflow import prepare_intelligence

    result = await prepare_intelligence(investigation)
    investigation["intelligence"] = result
    save_investigation(investigation)
    return result


@router.post("")
async def create_package(body: PackageInput):
    lock = _preparation_locks.setdefault(body.investigation_id, asyncio.Lock())
    async with lock:
        investigation = get_investigation(body.investigation_id)
        if investigation is None:
            raise HTTPException(404, "Investigation not found.")
        existing = next(
            (p for p in list_packages() if p.investigation_id == body.investigation_id), None
        )
        if existing:
            return existing
        if investigation.get("status") not in {
            "completed",
            "insufficient_evidence",
            "provider_unavailable",
            "failed",
            "cancelled",
        }:
            raise HTTPException(
                409, "Wait for the investigation to finish before preparing an advisory."
            )
        if (investigation.get("intelligence") or {}).get("status") in {"running", "reviewing"}:
            raise HTTPException(409, "The investigation review is still running.")
        await _prepare(investigation)
        return save_new(build_package(investigation))


@router.get("")
async def packages(investigation_id: str | None = Query(None, max_length=120)):
    return list_packages(investigation_id)


@router.get("/{identifier}")
async def package(identifier: str):
    return _package(identifier)


@router.get("/{identifier}/versions")
async def package_versions(identifier: str):
    _package(identifier)
    return versions(identifier)


@router.post("/{identifier}/decisions")
async def record_decision(identifier: str, body: DecisionInput):
    package = _package(identifier)
    investigation = get_investigation(package.investigation_id)
    try:
        result = decide(identifier, body, investigation)
        if result.status == "approved":
            from app.memory import index_approved

            try:
                await asyncio.wait_for(asyncio.to_thread(index_approved, result), timeout=8)
            except Exception:  # noqa: BLE001 - optional memory must not undo the decision
                # Decision is durable, optional memory can be rebuilt independently.
                import logging

                logging.getLogger(__name__).warning(
                    "Incident indexing unavailable. Rebuild the index to retry."
                )
        return result
    except ApprovalConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{identifier}/revision")
async def revise(identifier: str, body: RevisionInput):
    lock = _preparation_locks.setdefault(identifier, asyncio.Lock())
    async with lock:
        previous = _package(identifier)
        if body.version != previous.version:
            raise HTTPException(409, "This package version is stale. Reload the latest version.")
        if previous.status != "revision_requested":
            raise HTTPException(409, "Request revision of the latest version first.")
        investigation = get_investigation(previous.investigation_id)
        if investigation is None:
            raise HTTPException(404, "Investigation not found.")
        feedback = f"{body.reviewer}: {body.comment}"
        review_input = {**investigation, "reviewer_feedback": feedback}
        intelligence = await _prepare(review_input)
        investigation.update(review_input)
        investigation["intelligence"] = intelligence
        save_investigation(investigation)
        revised = build_package(
            investigation,
            package_id=identifier,
            version=previous.version + 1,
            revision_feedback=feedback,
        )
        try:
            return save_revision(revised, previous.version)
        except ApprovalConflict as exc:
            raise HTTPException(409, str(exc)) from exc


def render_html(package: Any) -> str:
    data = package.model_dump(mode="json")
    title = html.escape(f"NEDQ advisory {data['id']} · version {data['version']}")
    sections = []
    for key, value in data.items():
        if key in {"id", "version"}:
            continue
        heading = html.escape(key.replace("_", " ").title())
        content = (
            html.escape(json.dumps(value, indent=2, ensure_ascii=False, default=str))
            if not isinstance(value, str)
            else html.escape(value)
        )
        sections.append(f"<section><h2>{heading}</h2><pre>{content}</pre></section>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title><style>body{{font:16px/1.5 system-ui,sans-serif;color:#17243a;max-width:960px;margin:36px auto;padding:0 20px}}header{{border-bottom:2px solid #315daa}}section{{margin:24px 0}}h2{{font-size:18px;color:#315daa}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6fa;padding:14px;border-radius:6px;font:14px/1.5 system-ui,sans-serif}}</style></head><body><header><h1>{title}</h1><p>NEDQ is advisory only. Approval does not execute changes.</p></header>{"".join(sections)}</body></html>"""


@router.get("/{identifier}/export")
async def export(identifier: str, format: Literal["json", "html"] = Query("json")) -> Response:
    package = _package(identifier)
    headers = {
        "Content-Disposition": f'attachment; filename="{package.id}-v{package.version}.{format}"'
    }
    if format == "html":
        return Response(render_html(package), media_type="text/html", headers=headers)
    return Response(
        package.model_dump_json(indent=2), media_type="application/json", headers=headers
    )
