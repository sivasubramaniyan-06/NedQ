import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import settings

SECRET_PATTERNS = [
    (re.compile(r"\b(?:sk-|AIza|ghp_|github_pat_|hf_)[A-Za-z0-9_-]{12,}"),"[REDACTED]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(api[_-]?key|password|secret|token)(\s*[=:]\s*)[^\s,;]+"), r"\1\2[REDACTED]"),
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


def redact(value: Any) -> Any:
    if isinstance(value, str):
        for pattern, replacement in SECRET_PATTERNS:
            value = pattern.sub(replacement, value)
        return value[:12000]
    if isinstance(value, list):
        return [redact(v) for v in value[:1000]]
    if isinstance(value, dict):
        sensitive = {"api_key", "apikey", "password", "secret", "authorization", "access_token", "refresh_token", "private_key", "email", "phone", "mobile", "customer_name", "full_name", "address", "phone_number", "credential", "credentials"}
        return {
            str(k)[:100]: "[REDACTED]" if str(k).lower().replace("-", "_") in sensitive else redact(v)
            for k, v in list(value.items())[:100]
        }
    return value


class ReferenceConnector:
    """Explicitly configured, GET-only connector. No caller controls the destination URL."""

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.reference_url).rstrip("/")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("NEDQ_REFERENCE_URL must be an explicit HTTP(S) base URL")
        if parsed.path not in {'','/'} or parsed.username or parsed.password or parsed.fragment or parsed.query:
            raise ValueError("Reference URL must be a base URL without credentials or a path")

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if '..' in path or '%' in path or (not path.startswith('/api/v1/') and path!='/health'):
            raise ValueError("Connector path is not allowlisted")
        headers = (
            {"Authorization": f"Bearer {settings.reference_read_only_token}"}
            if settings.reference_read_only_token
            else {}
        )
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=4.0, follow_redirects=False
        ) as client:
            response = await client.get(path, params=params, headers=headers)
            response.raise_for_status()
            data = response.json()
        return {
            "data": redact(data),
            "retrieved_at": datetime.now(UTC).isoformat(),
            "source": self.base_url + path,
        }
