from __future__ import annotations

from typing import Any

from app.config import settings
from app.providers.base import ProviderHealth, ProviderUnavailable
from app.providers.contracts import ProviderUsage
from app.providers.gemini import GeminiProvider
from app.providers.hybrid import HybridProvider
from app.providers.local import LocalDiagnosticProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai import OpenAIProvider


class UnavailableProvider:
    mode = "provider_unavailable"

    def __init__(self, provider: str, reason: str, model: str | None = None):
        self.provider_name = provider
        self.model = model
        self.reason = reason
        self.usage = ProviderUsage()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            state="provider_unavailable",
            provider=self.provider_name,
            model=self.model,
            configured=False,
            reachable=False,
            reason=self.reason,
        )

    def _raise(self) -> None:
        raise ProviderUnavailable(self.reason)

    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        self._raise()

    async def select_next_action(self, state_dict: dict[str, Any], tool_specs: list[Any]) -> None:
        self._raise()

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        self._raise()

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        self._raise()


def get_provider(provider_name: str | None = None):
    name = (provider_name or settings.llm_provider).strip().lower()
    if name in {"local", "local_diagnostic", "deterministic"}:
        return LocalDiagnosticProvider()
    if (
        provider_name is None
        and name in {"gemini", "google", "google_gemini", "openai", "hybrid", "hybrid_gemini"}
        and not settings.cloud_inference_enabled
    ):
        return UnavailableProvider(name, "Cloud inference is disabled by administrator policy.")
    if name == "openai":
        provider = OpenAIProvider()
        return (
            provider
            if provider.configured
            else UnavailableProvider(
                "openai", provider.health().reason or "OpenAI is not configured.", provider.model
            )
        )
    if name in {"gemini", "google", "google_gemini"}:
        provider = GeminiProvider()
        return (
            provider
            if provider.configured
            else UnavailableProvider(
                "gemini", provider.health().reason or "Gemini is not configured.", provider.model
            )
        )
    if name in {"hybrid", "hybrid_gemini"}:
        provider = HybridProvider()
        return provider
    if name == "ollama":
        provider = OllamaProvider()
        return (
            provider
            if provider.configured
            else UnavailableProvider(
                "ollama", provider.health().reason or "Ollama is not configured.", provider.model
            )
        )
    return UnavailableProvider(name, "Configured provider is not supported.")


def provider_health(provider_name: str | None = None) -> ProviderHealth:
    """Return configuration health without sending a provider request."""
    return get_provider(provider_name).health()


async def validate_provider_connection(provider_name: str | None = None) -> ProviderHealth:
    provider = get_provider(provider_name)
    if isinstance(provider, UnavailableProvider):
        return provider.health()
    validator = getattr(provider, "validate_connection", None)
    if validator is None:
        return provider.health()
    return await validator()
