"""Synthetic shipment data shared by the live stream and the operator's fixture builder."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from random import Random
from typing import Any

DESTINATIONS = {"north": "Delhi", "south": "Chennai", "east": "Kolkata", "west": "Mumbai"}
SNAPSHOT_FIELDS = (
    "shipment_id", "origin", "destination", "region", "weight_kg", "weight_lb",
    "amount_usd", "amount_inr", "quantity", "unit_price", "total_price", "status",
    "previous_status", "dispatched_at", "delivered_at", "updated_at",
)


def iso(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value else None


def now_utc() -> datetime:
    return datetime.now(UTC)


def shipment(rng: Random, identifier: str, observed: datetime, region: str | None = None) -> dict[str, Any]:
    region = region or rng.choice(list(DESTINATIONS))
    destination = DESTINATIONS[region]
    origin = rng.choice([city for city in DESTINATIONS.values() if city != destination])
    updated = observed - timedelta(seconds=rng.randint(1, 3500))
    dispatched = updated - timedelta(hours=rng.randint(1, 48))
    delivered = rng.random() < 0.45
    quantity = rng.randint(1, 8)
    price = rng.randint(100, 10_000) / 100
    amount = round(price * quantity, 2)
    weight = rng.randint(10, 12_000) / 100
    return {
        "shipment_id": identifier, "origin": origin, "destination": destination,
        "region": region, "weight_kg": weight, "weight_lb": round(weight * 2.2046226218, 2),
        "amount_usd": amount, "amount_inr": round(amount * 83, 2),
        "quantity": quantity, "unit_price": price, "total_price": amount,
        "status": "delivered" if delivered else "in_transit",
        "previous_status": "in_transit" if delivered else "pending",
        "created_at": iso(dispatched - timedelta(minutes=30)),
        "dispatched_at": iso(dispatched), "delivered_at": iso(updated) if delivered else None,
        "updated_at": iso(updated),
    }
