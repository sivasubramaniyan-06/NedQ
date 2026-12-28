"""Backend-owned platform monitoring and autonomous incident deduplication."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from statistics import median
from typing import Any

SignalReader = Callable[[], Awaitable[list[dict[str, Any]]]]
Investigator = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class RollingCountBaseline:
    """Track count deltas and flag sustained drops against recent normal windows."""

    def __init__(
        self,
        window_size: int = 8,
        minimum_samples: int = 3,
        drop_ratio: float = 0.5,
        minimum_interval_seconds: float = 0,
    ):
        self.samples: deque[int] = deque(maxlen=window_size)
        self.minimum_samples = minimum_samples
        self.drop_ratio = drop_ratio
        self._last_count: int | None = None
        self.minimum_interval_seconds = minimum_interval_seconds
        self._last_sample_at: float | None = None
        self._anomaly: dict[str, Any] | None = None

    def observe(self, count: int) -> dict[str, Any] | None:
        sampled_at = time.monotonic()
        if (
            self._last_sample_at is not None
            and sampled_at - self._last_sample_at < self.minimum_interval_seconds
        ):
            return self._anomaly
        self._last_sample_at = sampled_at
        self._anomaly = None
        if self._last_count is None:
            self._last_count = count
            return None
        delta = count - self._last_count
        self._last_count = count
        if delta < 0:
            self.samples.clear()
            return None
        expected = median(self.samples) if len(self.samples) >= self.minimum_samples else 0
        self.samples.append(delta)
        if expected < 2 or delta >= expected * self.drop_ratio:
            return None
        self._anomaly = {"observed_delta": delta, "baseline_delta": round(expected, 1)}
        return self._anomaly


class AutonomousMonitor:
    """Poll observed telemetry independently of browser activity.

    Signals must recur for a minimum number of checks before automatic
    investigation, except explicit high severity pipeline and reconciliation
    failures. A signal is investigated once per active period and is eligible
    again after the reader reports recovery.
    """

    def __init__(
        self,
        signal_reader: SignalReader,
        investigator: Investigator,
        *,
        interval_seconds: int = 30,
        minimum_samples: int = 2,
    ) -> None:
        self.signal_reader = signal_reader
        self.investigator = investigator
        self.interval_seconds = max(2, interval_seconds)
        self.minimum_samples = max(1, minimum_samples)
        self.mode = "manual"
        self.running = False
        self.last_check_at: str | None = None
        self.last_error: str | None = None
        self.check_count = 0
        self._samples: dict[str, deque[str]] = defaultdict(
            lambda: deque(maxlen=self.minimum_samples)
        )
        self._active: dict[str, dict[str, Any]] = {}
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    def snapshot(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "running": self.running,
            "interval_seconds": self.interval_seconds,
            "minimum_samples": self.minimum_samples,
            "last_check_at": self.last_check_at,
            "last_error": self.last_error,
            "check_count": self.check_count,
            "active_signals": list(self._active.values()),
        }

    def set_mode(self, mode: str) -> dict[str, Any]:
        if mode not in {"manual", "autonomous"}:
            raise ValueError("mode must be 'manual' or 'autonomous'")
        self.mode = mode
        return self.snapshot()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self.running = True
            self._task = asyncio.create_task(self._run(), name="nedq-platform-monitor")

    async def stop(self) -> None:
        self.running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def poll_once(self) -> list[dict[str, Any]]:
        async with self._lock:
            now = datetime.now(UTC).isoformat()
            try:
                signals = await self.signal_reader()
                self.last_error = None
            except Exception as exc:  # noqa: BLE001 - monitoring must keep running
                self.last_error = type(exc).__name__
                self.last_check_at = now
                self.check_count += 1
                return []

            current: dict[str, dict[str, Any]] = {}
            for signal in signals:
                identifier = str(signal.get("id") or "")
                if identifier:
                    current[identifier] = signal
                    self._samples[identifier].append(now)

            recovered = set(self._active) - set(current)
            for identifier in recovered:
                self._active.pop(identifier, None)
                self._samples.pop(identifier, None)

            started: list[dict[str, Any]] = []
            if self.mode == "autonomous":
                for identifier, signal in current.items():
                    if identifier in self._active:
                        continue
                    bypass_sample_gate = str(
                        signal.get("severity", "")
                    ).lower() == "critical" or str(signal.get("domain", "")).lower() in {
                        "pipeline",
                        "reconciliation",
                    }
                    if (
                        len(self._samples[identifier]) < self.minimum_samples
                        and not bypass_sample_gate
                    ):
                        continue
                    investigation = await self.investigator(signal)
                    row = {
                        "signal_id": identifier,
                        "investigation_id": investigation.get("id"),
                        "service": signal.get("service"),
                        "domain": signal.get("domain"),
                        "started_at": now,
                        "status": "investigating",
                    }
                    self._active[identifier] = row
                    started.append(row)

            self.last_check_at = now
            self.check_count += 1
            return started

    async def _run(self) -> None:
        while self.running:
            await self.poll_once()
            await asyncio.sleep(self.interval_seconds)
