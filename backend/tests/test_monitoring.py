from __future__ import annotations

import pytest

from app.monitoring import AutonomousMonitor, RollingCountBaseline


@pytest.mark.asyncio
async def test_monitor_requires_repeated_observation_and_deduplicates_until_recovery():
    current = [
        {
            "id": "sig-volume-api",
            "service": "shipment-api",
            "domain": "availability",
            "severity": "medium",
            "summary": "error rate increased",
        }
    ]
    started: list[dict] = []

    async def reader():
        return list(current)

    async def investigate(signal):
        started.append(signal)
        return {"id": "inv-1"}

    monitor = AutonomousMonitor(reader, investigate, minimum_samples=2)
    monitor.set_mode("autonomous")
    assert await monitor.poll_once() == []
    opened = await monitor.poll_once()
    assert len(opened) == 1
    assert opened[0]["investigation_id"] == "inv-1"
    assert await monitor.poll_once() == []
    assert len(started) == 1

    current.clear()
    await monitor.poll_once()
    current.append(
        {
            "id": "sig-volume-api",
            "service": "shipment-api",
            "domain": "availability",
            "severity": "medium",
            "summary": "error rate increased",
        }
    )
    assert await monitor.poll_once() == []
    assert len(await monitor.poll_once()) == 1


@pytest.mark.asyncio
async def test_manual_mode_observes_but_does_not_start_investigations():
    async def reader():
        return [{"id": "sig-reconcile", "domain": "reconciliation", "severity": "high"}]

    async def investigate(_signal):
        raise AssertionError("manual mode must not start an investigation")

    monitor = AutonomousMonitor(reader, investigate)
    assert await monitor.poll_once() == []
    assert monitor.snapshot()["check_count"] == 1


def test_rolling_baseline_requires_minimum_samples_and_detects_sustained_drop():
    baseline = RollingCountBaseline(window_size=5, minimum_samples=3)
    assert baseline.observe(100) is None
    assert baseline.observe(110) is None
    assert baseline.observe(120) is None
    assert baseline.observe(130) is None
    alert = baseline.observe(131)
    assert alert == {"observed_delta": 1, "baseline_delta": 10}
