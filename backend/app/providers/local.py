from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.providers.base import ProviderHealth, ProviderUsage


class LocalDiagnosticProvider:
    """Explicit deterministic fallback that never claims to have used a model."""

    provider_name = "local_diagnostic"
    mode = "local_diagnostic"

    def __init__(self):
        self.usage = ProviderUsage()
        self.last_stop_reason = "Local diagnostic mode does not select model tools."

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            state="local_diagnostic",
            provider=self.provider_name,
            model=None,
            configured=True,
            reachable=True,
            reason="Deterministic local rules are active; no language model is called.",
        )

    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        signal = context.get("signal") or {}
        service = str(signal.get("service") or "the affected service")
        return [
            {
                "id": "local-source-path",
                "description": f"An upstream source or ingestion condition may affect {service}.",
                "expected_observations": [
                    "Source counts or freshness diverge from processed data."
                ],
                "supporting_evidence_ids": [],
                "contradicting_evidence_ids": [],
                "missing_evidence": ["Equivalent-window source and destination measurements."],
                "related_services": [service],
                "status": "PROPOSED",
                "decision_explanation": "Generic diagnostic possibility; no incident-specific cause was assumed.",
            },
            {
                "id": "local-processing-path",
                "description": f"A transformation or pipeline condition may affect {service}.",
                "expected_observations": [
                    "Pipeline errors, deployment changes, or record reconciliation differences."
                ],
                "supporting_evidence_ids": [],
                "contradicting_evidence_ids": [],
                "missing_evidence": ["A pipeline run or transformation observation."],
                "related_services": [service],
                "status": "PROPOSED",
                "decision_explanation": "Generic diagnostic possibility; must be tested against retrieved observations.",
            },
            {
                "id": "local-consumer-path",
                "description": f"A downstream consumer may be reporting a symptom originating outside {service}.",
                "expected_observations": [
                    "Upstream inputs remain consistent while a dependent service is degraded."
                ],
                "supporting_evidence_ids": [],
                "contradicting_evidence_ids": [],
                "missing_evidence": ["Relevant dependency and consumer health observations."],
                "related_services": [service],
                "status": "PROPOSED",
                "decision_explanation": "Alternative explanation retained until dependency evidence is retrieved.",
            },
        ]

    async def select_next_action(
        self, state_dict: dict[str, Any], tool_specs: Sequence[Any]
    ) -> dict[str, Any] | None:
        # The engine's deterministic policy owns local tool selection so the UI
        # cannot misrepresent a rule-based choice as an LLM function call.
        return None

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        # Local evidence evaluation is deliberately conservative; structured
        # telemetry rules are applied by the engine's local diagnostic path.
        return []

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        assessment = state_dict.get("local_assessment") or {}
        evidence = state_dict.get("evidence") or []
        ids = {str(item["id"]) for item in evidence if item.get("id")}
        cited = [str(item) for item in assessment.get("supporting_evidence_ids", [])]
        supporting = [identifier for identifier in cited if identifier in ids]
        return {
            "root_cause": assessment.get(
                "root_cause", "Available observations did not establish a causal mechanism."
            ),
            "confidence_band": assessment.get("confidence_band", "insufficient_evidence"),
            "confidence_score": None,
            "affected_services": assessment.get("affected_services", []),
            "supporting_evidence_ids": supporting,
            "contradicting_evidence_ids": [
                str(item)
                for item in assessment.get("contradicting_evidence_ids", [])
                if str(item) in ids
            ],
            "missing_information": assessment.get(
                "missing_information", ["Local diagnostic mode does not use a language model."]
            ),
            "causal_chain": [],
        }
