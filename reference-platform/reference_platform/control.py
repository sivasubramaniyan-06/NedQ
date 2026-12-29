"""Private, atomic handoff from operator controls to synthetic telemetry."""

import json
import os
import secrets
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from .shipments import iso, now_utc


def authorize_control(token: str | None) -> None:
    expected = os.environ.get("REFERENCE_CONTROL_TOKEN", "local-demo-control-token")
    if not token or not secrets.compare_digest(token, expected):
        raise HTTPException(401, "valid X-Control-Token required")


def read_controller_command() -> dict[str, Any]:
    path = Path(
        os.environ.get("REFERENCE_CONTROL_FILE", "/tmp/nedq-reference-control.json")
    )
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}


def write_controller_command(
    name: str | None,
    options: dict[str, object] | None = None,
    reset: bool = False,
    mode: str = "selected",
    observations: dict[str, Any] | None = None,
) -> None:
    path = Path(
        os.environ.get("REFERENCE_CONTROL_FILE", "/tmp/nedq-reference-control.json")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    command = {
        "command_id": uuid.uuid4().hex,
        "name": name,
        "options": options or {},
        "reset": reset,
        "mode": mode,
        "updated_at": iso(now_utc()),
    }
    if observations is not None:
        command = {"command_id": command["command_id"], "observations": observations}
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(command, stream)
    Path(stream.name).replace(path)
