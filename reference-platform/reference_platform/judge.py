"""Single-operator console. Only this process retains truth, seed and frozen answers."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from threading import RLock
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, ValidationError

from .challenges import ChallengeInput, generate
from .control import authorize_control, write_controller_command
from .scorecard import FrozenAnswer, capture, score
from .shipments import iso, now_utc

SIGNAL = {"signal": {"service": "analytics-pipeline", "summary": "Review shipment correctness and platform health."}}


def access(response: Response, x_control_token: str | None = Header(default=None)) -> None:
    authorize_control(x_control_token)
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/challenge", dependencies=[Depends(access)])


def request(method: str, path: str, *, local: bool = False, signal_id: str | None = None) -> Any:
    """Use fixed origins. Never forward browser headers, URLs, cookies, seeds or controller tokens."""
    origin = (f"http://127.0.0.1:{os.getenv('REFERENCE_API_PORT', '8100')}" if local
              else os.getenv("NEDQ_JUDGE_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/"))
    try:
        payload = {"signal_id": signal_id} if signal_id else SIGNAL
        response = httpx.request(method, origin + "/api/v1" + path,
                                 json=payload if method == "POST" else None,
                                 timeout=12, follow_redirects=False, trust_env=False)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        service = "Telemetry" if local else "Investigation backend"
        raise HTTPException(502, f"{service} unavailable. Check the configured local services.") from exc


class Status(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: str
    investigation_id: str | None = None
    started_at: str | None = None
    frozen_at: str | None = None
    version: int | None = None
    digest: str | None = None
    answer: FrozenAnswer | None = None


class Confirm(BaseModel):
    confirm: bool = False


@dataclass
class Session:
    truth: dict[str, Any]
    investigation_id: str
    started_at: str
    answer: FrozenAnswer | None = None
    frozen_at: str | None = None
    revealed_at: str | None = None
    failed: bool = False

    def status(self) -> Status:
        phase = "failed" if self.failed else "running"
        if self.answer:
            phase = "revealed" if self.revealed_at else "frozen"
        return Status(
            state=phase, investigation_id=self.investigation_id, started_at=self.started_at,
            frozen_at=self.frozen_at, version=1 if self.answer else None,
            digest=hashlib.sha256(self.answer.model_dump_json().encode()).hexdigest() if self.answer else None,
            answer=self.answer,
        )

    def freeze(self) -> Status:
        if self.answer or self.failed:
            return self.status()
        inv = request("GET", f"/investigations/{self.investigation_id}")
        if not isinstance(inv, dict) or inv.get("id") != self.investigation_id:
            raise HTTPException(502, "Investigation response does not match the active run.")
        if inv.get("status") in {"failed", "cancelled", "provider_unavailable"}:
            self.failed = True
            return self.status()
        if inv.get("status") not in {"completed", "insufficient_evidence"} or (
            inv.get("intelligence") or {}
        ).get("status") not in {"review_ready", "blocked"}:
            return self.status()
        if not inv.get("completed_at") or not (inv.get("diagnosis") or {}).get("root_cause"):
            raise HTTPException(409, "A final diagnosis has not been recorded.")
        packages = request("GET", f"/approval-packages?investigation_id={self.investigation_id}")
        package = next((p for p in packages if p.get("investigation_id") == self.investigation_id), None)
        if not package:
            return self.status()
        try:
            self.answer = capture(inv, package)
        except (KeyError, ValueError, TypeError, ValidationError) as exc:
            raise HTTPException(502, "Invalid final diagnosis. The answer remains sealed.") from exc
        self.frozen_at = str(iso(now_utc()))
        return self.status()

    def report(self) -> dict[str, Any]:
        if not self.answer or not self.revealed_at:
            raise HTTPException(409, "Freeze the final diagnosis and reveal it before downloading.")
        return {
            "format": "nedq-blind-challenge-v1", "frozen": self.status().model_dump(),
            "revealed_at": self.revealed_at, "ground_truth": self.truth,
            "scorecard": score(self.truth, self.answer),
        }


class Judge:
    def __init__(self) -> None:
        self.lock = RLock()
        self.session: Session | None = None

    def require_idle(self) -> None:
        if self.session:
            raise HTTPException(409, "Reset the active challenge first.")

    def active(self) -> Session:
        if self.session is None:
            raise HTTPException(409, "Start a challenge first.")
        return self.session


judge = Judge()


@router.post("/start")
def start(body: ChallengeInput) -> Status:
    with judge.lock:
        judge.require_idle()
        observations, truth = generate(body)
        started_at = str(iso(now_utc()))
        write_controller_command(None, observations=observations)
        try:
            # Force a read of the new window before creating a backend investigation.
            summary = request("GET", "/shipments/reconciliation", local=True)
            if (summary.get("source_count"), summary.get("analytics_count")) != (
                truth["source_records"], truth["processed_records"]
            ):
                raise HTTPException(502, "The reference service did not load this observation window.")
            signals = request("GET", "/signals")
            first = signals[0].get("id") if isinstance(signals, list) and signals and isinstance(signals[0], dict) else None
            signal_id = first if isinstance(first, str) and re.fullmatch(r"sig-[a-zA-Z0-9_-]{1,200}", first) else None
            result = request("POST", "/investigations", signal_id=signal_id)
            identifier = result.get("id", "") if isinstance(result, dict) else ""
            if not isinstance(identifier, str) or not re.fullmatch(r"inv-[A-Za-z0-9-]{1,64}", identifier):
                raise HTTPException(502, "The backend returned no valid investigation ID.")
            judge.session = Session(truth, identifier, started_at)
        except Exception:
            write_controller_command(None, reset=True, mode="reset")
            raise
        return judge.session.status()


@router.get("/status")
def status() -> Status:
    with judge.lock:
        return judge.session.status() if judge.session else Status(state="idle")


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "services": request("GET", "/services", local=True)["items"],
        "quality": request("GET", "/data-quality", local=True),
    }


@router.post("/freeze")
def freeze() -> Status:
    with judge.lock:
        return judge.active().freeze()


@router.post("/reveal")
def reveal() -> dict[str, Any]:
    with judge.lock:
        session = judge.active()
        if not session.answer:
            raise HTTPException(409, "Ground truth remains sealed until a completed diagnosis is frozen.")
        session.revealed_at = session.revealed_at or str(iso(now_utc()))
        return session.report()


@router.get("/report")
def report() -> Response:
    with judge.lock:
        data = judge.active().report()
        return Response(
            content=json.dumps(data, indent=2), media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="nedq-challenge.json"', "Cache-Control": "no-store"},
        )


@router.post("/reset")
def reset(body: Confirm) -> Status:
    if not body.confirm:
        raise HTTPException(400, "Confirm reset to discard the current report.")
    with judge.lock:
        write_controller_command(None, reset=True, mode="reset")
        judge.session = None
        return Status(state="idle")
