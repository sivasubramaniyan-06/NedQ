from __future__ import annotations

from collections.abc import Sequence
from time import perf_counter
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import settings
from app.providers.base import (
    ProviderHealth,
    ProviderUnavailable,
    ProviderUsage,
    allowed_evidence_ids,
    content_prompt,
    record_request_failure,
    record_usage,
    validate_model,
    validate_references,
)
from app.providers.contracts import (
    DiagnosisOutput,
    EvidenceEvaluation,
    HypothesisBatch,
)


class OllamaProvider:
    provider_name = "ollama"
    mode = "live_ai"

    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.usage = ProviderUsage()
        self.configured = bool(self.model)

    def health(self) -> ProviderHealth:
        if not self.configured:
            return ProviderHealth(
                state="provider_unavailable",
                provider="ollama",
                model=None,
                configured=False,
                reachable=False,
                reason="Ollama requires NEDQ_OLLAMA_MODEL.",
            )
        return ProviderHealth(
            state="live_ai",
            provider="ollama",
            model=self.model,
            configured=True,
            reachable=None,
        )

    async def validate_connection(self) -> ProviderHealth:
        if not self.configured:
            return self.health()
        try:
            async with httpx.AsyncClient(timeout=4) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                models = response.json().get("models", [])
        except Exception as exc:  # noqa: BLE001 - normalize all local provider failures
            return ProviderHealth(
                state="provider_unavailable",
                provider="ollama",
                model=self.model,
                configured=True,
                reachable=False,
                reason=f"Ollama unavailable: {type(exc).__name__}",
            )
        available = {
            str(item.get("name", ""))
            for item in models
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }
        if self.model not in available:
            return ProviderHealth(
                state="provider_unavailable",
                provider="ollama",
                model=self.model,
                configured=True,
                reachable=True,
                reason="The selected Ollama model is not installed.",
            )
        return ProviderHealth(
            state="live_ai",
            provider="ollama",
            model=self.model,
            configured=True,
            reachable=True,
        )

    async def _structured(self, model: type[BaseModel], task: str, state: Any) -> Any:
        return validate_model(model, await self._generate(task, state, model))

    async def _generate(
        self,
        prompt: str,
        state: Any,
        model: type[BaseModel],
        output_tokens: int | None = None,
    ) -> dict[str, Any]:
        if not self.configured:
            raise ProviderUnavailable(self.health().reason or "Ollama is unavailable")
        started = perf_counter()
        try:
            async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": content_prompt(prompt, state),
                        "stream": False,
                        "format": model.model_json_schema(),
                        "options": {
                            "temperature": 0,
                            "num_predict": output_tokens or settings.max_model_output_tokens,
                        },
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except Exception:
            record_request_failure(self.usage, (perf_counter() - started) * 1000)
            raise
        record_usage(
            self.usage,
            {
                "prompt_tokens": payload.get("prompt_eval_count"),
                "completion_tokens": payload.get("eval_count"),
            },
            (perf_counter() - started) * 1000,
        )
        import json

        parsed = payload.get("response")
        if not isinstance(parsed, dict):
            try:
                parsed = json.loads(parsed)
            except (json.JSONDecodeError, TypeError) as exc:
                raise ProviderUnavailable("Ollama returned invalid structured JSON") from exc
        return parsed

    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        payload = await self._generate(
            "Generate competing hypotheses from the evidence.", context, HypothesisBatch
        )
        batch = HypothesisBatch.model_validate(payload)
        known = allowed_evidence_ids(context)
        values = [item.model_dump() for item in batch.hypotheses]
        for item in values:
            validate_references(
                item["supporting_evidence_ids"] + item["contradicting_evidence_ids"],
                known,
                "hypothesis evidence IDs",
            )
        return values

    async def select_next_action(
        self, state_dict: dict[str, Any], tool_specs: Sequence[Any]
    ) -> dict[str, Any] | None:
        del state_dict, tool_specs
        return None

    @staticmethod
    def will_call_model(method: str) -> bool:
        return method != "select_next_action"

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        payload = await self._generate(
            "Evaluate new evidence against existing hypotheses.",
            {"state": state_dict, "new_evidence": new_evidence},
            EvidenceEvaluation,
        )
        batch = EvidenceEvaluation.model_validate(payload)
        known = allowed_evidence_ids(state_dict)
        updates = [item.model_dump() for item in batch.updates]
        for update in updates:
            validate_references(
                update["supporting_evidence_ids"] + update["contradicting_evidence_ids"],
                known,
                "evidence update IDs",
            )
        return updates

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        payload = await self._generate(
            "Produce an evidence-backed diagnosis.", state_dict, DiagnosisOutput
        )
        diagnosis = DiagnosisOutput.model_validate(payload).model_dump()
        known = allowed_evidence_ids(state_dict)
        validate_references(
            diagnosis["supporting_evidence_ids"] + diagnosis["contradicting_evidence_ids"],
            known,
            "diagnosis evidence IDs",
        )
        return diagnosis
