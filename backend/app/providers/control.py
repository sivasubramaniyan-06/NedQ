"""Local administrator sessions and ephemeral, configuration-bound verification state."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Any

from fastapi import HTTPException, Request

from app.config import settings

SESSION_SECONDS = 30 * 60
VERIFICATION_SECONDS = 30 * 60
TRUSTED_ORIGINS = frozenset(
    {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:15174",
        "http://127.0.0.1:15174",
    }
)
_PROCESS_KEY = secrets.token_bytes(32)
_LOCK = RLock()
_SESSIONS: dict[str, tuple[float, str]] = {}
_LOGIN_FAILURES: dict[str, list[float]] = {}


@dataclass
class Verification:
    fingerprint: str
    status: str
    last_verified_at: str | None = None
    last_inference_at: str | None = None
    last_latency_ms: float | None = None
    last_error: str | None = None
    updated_monotonic: float = 0.0


_VERIFICATIONS: dict[str, Verification] = {}
_PREVIOUS_CONFIGURATION: tuple[str, str | None, str | None, str | None] | None = None


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _current_admin_fingerprint() -> str:
    password = settings.admin_password.get_secret_value() if settings.admin_password else ""
    return hmac.new(_PROCESS_KEY, password.encode(), hashlib.sha256).hexdigest()


def _address_is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_trusted_local_origin(request: Request) -> None:
    if not _address_is_loopback(request):
        raise HTTPException(status_code=403, detail="Administrator controls are local-only.")
    if request.headers.get("origin") not in TRUSTED_ORIGINS:
        raise HTTPException(status_code=403, detail="Untrusted administrator request origin.")


def admin_status() -> dict[str, Any]:
    password = settings.admin_password.get_secret_value() if settings.admin_password else ""
    return {
        "enabled": bool(password),
        "session_seconds": SESSION_SECONDS,
        "credential_storage": "server_environment",
        "browser_storage": "memory_only",
    }


def create_admin_session(request: Request, password: str) -> dict[str, Any]:
    require_trusted_local_origin(request)
    configured = settings.admin_password.get_secret_value() if settings.admin_password else ""
    if not configured:
        raise HTTPException(
            status_code=503,
            detail="Administrator controls are disabled; configure NEDQ_ADMIN_PASSWORD server-side.",
        )
    address = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _LOCK:
        recent = [stamp for stamp in _LOGIN_FAILURES.get(address, []) if now - stamp < 300]
        _LOGIN_FAILURES[address] = recent
        if len(recent) >= 5:
            raise HTTPException(status_code=429, detail="Administrator login is temporarily limited.")
        if not secrets.compare_digest(password, configured):
            recent.append(now)
            _LOGIN_FAILURES[address] = recent
            raise HTTPException(status_code=401, detail="Administrator authentication failed.")
        _LOGIN_FAILURES.pop(address, None)
        token = secrets.token_urlsafe(32)
        _SESSIONS[hashlib.sha256(token.encode()).hexdigest()] = (
            now + SESSION_SECONDS,
            _current_admin_fingerprint(),
        )
    return {
        "token": token,
        "expires_at": (datetime.now(UTC) + timedelta(seconds=SESSION_SECONDS)).isoformat(),
    }


def require_admin(request: Request) -> None:
    require_trusted_local_origin(request)
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Administrator authentication required.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    now = time.monotonic()
    with _LOCK:
        session = _SESSIONS.get(digest)
        if (
            session is None
            or session[0] <= now
            or not hmac.compare_digest(session[1], _current_admin_fingerprint())
        ):
            _SESSIONS.pop(digest, None)
            raise HTTPException(status_code=401, detail="Administrator session expired.")


def delete_admin_session(request: Request) -> None:
    require_admin(request)
    token = request.headers.get("authorization", "").partition(" ")[2]
    with _LOCK:
        _SESSIONS.pop(hashlib.sha256(token.encode()).hexdigest(), None)


def _configuration(provider: Any) -> tuple[str, str, str]:
    inner = getattr(provider, "gemini", provider)
    values = [
        str(getattr(provider, "provider_name", "unknown")),
        str(getattr(inner, "model", None) or ""),
        str(getattr(inner, "base_url", "") or ""),
        str(getattr(inner, "api_key", "") or ""),
        str(bool(getattr(inner, "configured", False))),
    ]
    fingerprint = hmac.new(_PROCESS_KEY, "\0".join(values).encode(), hashlib.sha256).hexdigest()
    return values[0], fingerprint, values[1]


def verification_for(provider: Any) -> dict[str, Any]:
    name, fingerprint, model = _configuration(provider)
    health = provider.health()
    if not health.configured:
        return {
            "verification_status": "unconfigured",
            "last_verified_at": None,
            "last_inference_at": None,
            "last_latency_ms": None,
            "last_error": health.reason,
        }
    with _LOCK:
        cached = _VERIFICATIONS.get(name)
        if cached is None or not hmac.compare_digest(cached.fingerprint, fingerprint):
            status = "configured"
            verified_at = inference_at = last_error = None
            latency = None
        elif time.monotonic() - cached.updated_monotonic > VERIFICATION_SECONDS:
            status = "verification_expired"
            verified_at = cached.last_verified_at
            inference_at = cached.last_inference_at
            latency = cached.last_latency_ms
            last_error = cached.last_error
        else:
            status = cached.status
            verified_at = cached.last_verified_at
            inference_at = cached.last_inference_at
            latency = cached.last_latency_ms
            last_error = cached.last_error
    return {
        "verification_status": status,
        "last_verified_at": verified_at,
        "last_inference_at": inference_at,
        "last_latency_ms": latency,
        "last_error": last_error,
        "model": model or None,
    }


def _update_verification(
    provider: Any, status: str, latency_ms: float | None, error: str | None, inference: bool
) -> None:
    name, fingerprint, _ = _configuration(provider)
    now = _utc_now()
    with _LOCK:
        old = _VERIFICATIONS.get(name)
        same_config = old is not None and hmac.compare_digest(old.fingerprint, fingerprint)
        previous = old if same_config else None
        _VERIFICATIONS[name] = Verification(
            fingerprint=fingerprint,
            status=status,
            last_verified_at=(
                now if status in {"connected", "inference_verified"} else
                previous.last_verified_at if previous else None
            ),
            last_inference_at=(
                now if inference and status == "inference_verified" else
                previous.last_inference_at if previous else None
            ),
            last_latency_ms=(
                latency_ms if latency_ms is not None else previous.last_latency_ms if previous else None
            ),
            last_error=error,
            updated_monotonic=time.monotonic(),
        )


def record_connection_result(
    provider: Any, success: bool, latency_ms: float | None, error: str | None = None
) -> None:
    existing = verification_for(provider)
    status = "connected" if success else "unavailable"
    if success and existing["verification_status"] == "inference_verified":
        status = "inference_verified"
    _update_verification(provider, status, latency_ms, error, inference=False)


def record_inference_test_result(
    provider: Any, success: bool, latency_ms: float | None, error: str | None = None
) -> None:
    _update_verification(
        provider,
        "inference_verified" if success else "degraded",
        latency_ms,
        error,
        inference=success,
    )


def record_inference_result(
    provider: Any, success: bool | None, latency_ms: float | None
) -> None:
    if success is None:
        return
    _update_verification(
        provider,
        "inference_verified" if success else "degraded",
        latency_ms,
        None if success else "The most recent provider inference failed.",
        inference=success,
    )


def sanitized_error(value: object) -> str:
    text = str(value)[:500]
    text = re.sub(r"(?i)(api[_-]?key|token|password|secret)(\s*[=:]\s*)[^\s,;]+", r"\1\2[REDACTED]", text)
    text = re.sub(r"\b(?:AIza|sk-|hf_)[A-Za-z0-9_-]{12,}", "[REDACTED]", text)
    return text


def remember_configuration() -> None:
    global _PREVIOUS_CONFIGURATION
    _PREVIOUS_CONFIGURATION = (
        settings.llm_provider,
        settings.ollama_model,
        settings.gemini_model,
        settings.openai_model,
    )


def previous_configuration() -> tuple[str, str | None, str | None, str | None] | None:
    return _PREVIOUS_CONFIGURATION
