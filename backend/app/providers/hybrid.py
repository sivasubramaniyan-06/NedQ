from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.config import settings
from app.providers.base import (
    ProviderHealth,
    ProviderUnavailable,
    allowed_evidence_ids,
)
from app.providers.gemini import GeminiProvider
from app.providers.local import LocalDiagnosticProvider


class HybridProvider:
    """Local evidence-first hybrid: Gemini augments, never overrides unverified conclusions."""

    provider_name = "hybrid"
    mode = "hybrid"

    def __init__(self) -> None:
        self.gemini = GeminiProvider()
        self.local = LocalDiagnosticProvider()
        self.usage = self.gemini.usage
        self.cloud_enabled = settings.cloud_inference_enabled
        self.fallback_active = False
        self.fallback_reason: str | None = None
        self.model = self.gemini.model

    def health(self) -> ProviderHealth:
        gemini = self.gemini.health()
        return ProviderHealth(
            state="hybrid",
            provider="hybrid",
            model=self.model,
            configured=bool(settings.gemini_api_key and settings.gemini_model),
            reachable=gemini.reachable,
            reason=(
                f"Degraded to local evidence engine: {self.fallback_reason}"
                if self.fallback_active
                else "Hybrid mode: local evidence engine with Gemini analysis"
            ),
        )

    def _activate_fallback(self, exc: BaseException) -> None:
        self.fallback_active = True
        self.fallback_reason = str(exc)[:800]

    def _sync_usage(self) -> None:
        source = self.gemini.usage
        self.usage.requests = source.requests
        self.usage.failed_requests = source.failed_requests
        self.usage.input_tokens = source.input_tokens
        self.usage.output_tokens = source.output_tokens
        self.usage.latency_ms_total = source.latency_ms_total
        self.usage.latency_samples = source.latency_samples
        self.usage.last_latency_ms = source.last_latency_ms
        self.usage.last_request_success = source.last_request_success

    def will_call_model(self, method: str) -> bool:
        if not self.gemini.configured or not self.cloud_enabled:
            return False
        return method != "select_next_action" or not self.fallback_active

    async def validate_connection(self) -> ProviderHealth:
        health = await self.gemini.validate_connection()
        if health.state == "provider_unavailable":
            self._activate_fallback(ProviderUnavailable(health.reason or "Gemini unavailable"))
        else:
            self.fallback_active = False
            self.fallback_reason = None
        self._sync_usage()
        return self.health()

    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        local = await self.local.generate_hypotheses(context)
        if not (settings.gemini_api_key and settings.gemini_model):
            self._activate_fallback(ProviderUnavailable("Gemini is not configured"))
            return local
        try:
            ai = await self.gemini.generate_hypotheses(context)
            known = allowed_evidence_ids(context)
            accepted: list[dict[str, Any]] = []
            for item in ai:
                refs = item.get("supporting_evidence_ids", []) + item.get("contradicting_evidence_ids", [])
                if set(map(str, refs)).issubset(known):
                    accepted.append(item)
            if accepted:
                local.extend(accepted[:3])
            self.fallback_active = False
            self.fallback_reason = None
        except Exception as exc:  # noqa: BLE001 - provider failures always degrade safely
            self._activate_fallback(exc)
        self._sync_usage()
        return local

    async def select_next_action(
        self, state_dict: dict[str, Any], tool_specs: Sequence[Any]
    ) -> dict[str, Any] | None:
        if self.fallback_active:
            return None
        try:
            action = await self.gemini.select_next_action(state_dict, tool_specs)
            self._sync_usage()
            return action
        except Exception as exc:  # noqa: BLE001 - provider failures always degrade safely
            self._activate_fallback(exc)
            self._sync_usage()
            return None

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        try:
            updates = await self.gemini.evaluate_evidence(state_dict, new_evidence)
            self._sync_usage()
            return updates
        except Exception as exc:  # noqa: BLE001 - provider failures always degrade safely
            self._activate_fallback(exc)
            self._sync_usage()
            return []

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        evidence = state_dict.get("evidence") or []
        known = allowed_evidence_ids(state_dict)
        local_assessment = state_dict.get("local_assessment") or {}
        local = {
            "root_cause": local_assessment.get(
                "root_cause", "Insufficient evidence to establish a root cause."
            ),
            "confidence_band": local_assessment.get("confidence_band", "insufficient_evidence"),
            "confidence_score": None,
            "affected_services": local_assessment.get("affected_services", []),
            "supporting_evidence_ids": [
                item for item in local_assessment.get("supporting_evidence_ids", []) if item in known
            ],
            "contradicting_evidence_ids": [
                item for item in local_assessment.get("contradicting_evidence_ids", []) if item in known
            ],
            "missing_information": local_assessment.get("missing_information", []),
            "causal_chain": local_assessment.get("causal_chain", []),
            "fallback_status": "local" if not evidence else "active",
        }
        if not (settings.gemini_api_key and settings.gemini_model):
            self._activate_fallback(ProviderUnavailable("Gemini is not configured"))
            local["fallback_status"] = "degraded"
            local["fallback_reason"] = self.fallback_reason
            self._sync_usage()
            return local
        try:
            ai = await self.gemini.generate_diagnosis(state_dict)
            refs = ai.get("supporting_evidence_ids", []) + ai.get("contradicting_evidence_ids", [])
            chain_refs = [
                ref
                for link in ai.get("causal_chain", [])
                for ref in link.get("evidence_ids", [])
            ]
            if not set(map(str, refs + chain_refs)).issubset(known):
                raise ProviderUnavailable("Gemini diagnosis cited evidence outside the investigation")
            if ai.get("confidence_band") != "insufficient_evidence" and not ai.get("supporting_evidence_ids"):
                raise ProviderUnavailable("Gemini diagnosis lacked evidence support")
            ai["fallback_status"] = "active"
            ai["fallback_reason"] = None
            self.fallback_active = False
            self.fallback_reason = None
            self._sync_usage()
            return ai
        except Exception as exc:  # noqa: BLE001 - provider failures always degrade safely
            self._activate_fallback(exc)
            local["fallback_status"] = "degraded"
            local["fallback_reason"] = self.fallback_reason
            self._sync_usage()
            return local
