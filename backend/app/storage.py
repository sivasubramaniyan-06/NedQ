import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.config import settings
from app.connectors.reference import redact


def connection() -> sqlite3.Connection:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS investigations (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)"
    )
    return db


@contextmanager
def session():
    db = connection()
    try:
        with db:
            yield db
    finally:
        db.close()


def save_investigation(item: dict[str, Any]) -> None:
    with session() as db:
        db.execute(
            "INSERT INTO investigations(id, created_at, payload) VALUES(?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
            (item["id"], item["created_at"], json.dumps(redact(item))),
        )


def get_investigation(identifier: str) -> dict[str, Any] | None:
    with session() as db:
        row = db.execute("SELECT payload FROM investigations WHERE id=?", (identifier,)).fetchone()
    return json.loads(row["payload"]) if row else None


def list_investigations(limit: int | None = 30) -> list[dict[str, Any]]:
    with session() as db:
        if limit is None:
            rows = db.execute(
                "SELECT payload FROM investigations ORDER BY created_at DESC"
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT payload FROM investigations ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    return [json.loads(row["payload"]) for row in rows]
