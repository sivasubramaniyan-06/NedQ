"""Incident memory HTTP surface. No endpoint accepts a new memory entry."""

from fastapi import APIRouter

from app.memory.models import Results, Search, Status
from app.memory.store import index_approved, lookup_leads, rebuild, remove, search, status

__all__ = ["index_approved", "lookup_leads", "router"]
router = APIRouter(prefix="/api/v1/memory", tags=["incident memory"])


@router.get("")
def memory_status() -> Status:
    return status()


@router.post("/search")
def memory_search(body: Search) -> Results:
    return search(body)


@router.post("/rebuild")
def memory_rebuild() -> Status:
    return rebuild()


@router.delete("/{investigation_id}")
def memory_delete(investigation_id: str) -> dict[str, bool]:
    return {"deleted": remove(investigation_id)}
