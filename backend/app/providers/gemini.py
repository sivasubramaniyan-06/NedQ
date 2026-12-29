from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from time import perf_counter
from typing import Any

from pydantic import BaseModel

from app.config import settings
from app.providers.base import (
    ProviderCircuitBreaker,
    ProviderError,
    ProviderHealth,
    ProviderRateLimited,
    ProviderResponseError,
    ProviderUnavailable,
    ProviderUsage,
    allowed_evidence_ids,
    content_prompt,
    record_request_failure,
    record_usage,
    tool_schema,
    translate_provider_error,
    validate_model,
    validate_references,
)
from app.providers.contracts import (
    DiagnosisOutput,
    EvidenceEvaluation,
    HypothesisBatch,
)


class GeminiProvider:
    provider_name = "gemini"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        client: Any | None = None,
    ):
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_model
        self.timeout_seconds = timeout_seconds or settings.provider_timeout_seconds
        self.client = client
        self.usage = ProviderUsage()
        self.circuit = ProviderCircuitBreaker()
        self.last_error: str | None = None
        self.configured = bool(self.api_key and self.model)
        self.mode = "live_ai" if self.configured else "provider_unavailable"
        self.last_stop_reason: str | None = None

    def health(self) -> ProviderHealth:
        if not self.configured:
            return ProviderHealth(
                state="provider_unavailable",
                provider=self.provider_name,
                model=self.model,
                configured=False,
                reachable=False,
                reason="Gemini requires NEDQ_GEMINI_API_KEY and NEDQ_GEMINI_MODEL.",
            )
        return ProviderHealth(
            state="live_ai",
            provider=self.provider_name,
            model=self.model,
            configured=True,
            reachable=None,
        )

    def _get_client(self) -> Any:
        if self.client is not None:
            return self.client
        if not self.configured:
            raise ProviderUnavailable(self.health().reason or "Gemini is unavailable")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ProviderUnavailable("The official Google Gen AI SDK is not installed") from exc
        self.client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                timeout=int(self.timeout_seconds * 1000),
                retry_options=types.HttpRetryOptions(
                    attempts=1,
                    initial_delay=0.2,
                    max_delay=1.0,
                    jitter=0.2,
                ),
            ),
        )
        return self.client

    @staticmethod
    def _types() -> Any:
        try:
            from google.genai import types
        except ImportError as exc:
            raise ProviderUnavailable("The official Google Gen AI SDK is not installed") from exc
        return types

    @staticmethod
    def _gemini_schema(model: type[BaseModel]) -> dict[str, Any]:
        schema = model.model_json_schema()
        definitions = schema.pop("$defs", {})

        def resolve(node: Any) -> Any:
            if isinstance(node, list):
                return [resolve(item) for item in node]
            if not isinstance(node, dict):
                return node
            if "$ref" in node:
                reference = str(node["$ref"]).rsplit("/", 1)[-1]
                resolved = resolve(definitions.get(reference, {}))
                siblings = {key: value for key, value in node.items() if key != "$ref"}
                if siblings:
                    resolved = dict(resolve(siblings) if isinstance(resolved, dict) else {})
                return resolved
            if "anyOf" in node:
                alternatives = [
                    resolve(item)
                    for item in node["anyOf"]
                    if isinstance(item, dict)
                    and item.get("type") != "null"
                ]
                if alternatives:
                    node = {**node, **alternatives[0]}
            result: dict[str, Any] = {}
            for key, value in node.items():
                if key in {
                    "title",
                    "default",
                    "examples",
                    "additionalProperties",
                    "additional_properties",
                    "$defs",
                    "$ref",
                    "anyOf",
                    "minLength",
                    "maxLength",
                    "minItems",
                    "maxItems",
                    "minimum",
                    "maximum",
                    "exclusiveMinimum",
                    "exclusiveMaximum",
                    "pattern",
                    "format",
                }:
                    continue
                resolved = resolve(value)
                if resolved is not None:
                    result[key] = resolved
            return result

        cleaned = resolve(schema)
        return cleaned if isinstance(cleaned, dict) else {"type": "object"}

    async def _structured(
        self,
        model: type[BaseModel],
        task: str,
        state: Any,
        output_tokens: int | None = None,
    ) -> Any:
        client = self._get_client()
        types = self._types()
        last_error: BaseException | None = None
        for attempt in range(settings.provider_retry_count + 1):
            if self.circuit.is_open:
                self.last_error = "Provider circuit breaker is open"
                raise ProviderUnavailable(self.last_error)
            started = perf_counter()
            response = None
            try:
                response = await client.aio.models.generate_content(
                    model=self.model,
                    contents=content_prompt(task, state),
                    config=types.GenerateContentConfig(
                        temperature=0,
                        max_output_tokens=output_tokens or settings.max_model_output_tokens,
                        response_mime_type="application/json",
                        response_schema=self._gemini_schema(model),
                    ),
                )
                record_usage(
                    self.usage,
                    getattr(response, "usage_metadata", None),
                    (perf_counter() - started) * 1000,
                )
            except (ProviderResponseError, ProviderRateLimited, ProviderUnavailable) as exc:
                last_error = exc
                if response is None:
                    record_request_failure(self.usage, (perf_counter() - started) * 1000)
                self.circuit.failure()
                self.last_error = str(exc)
            except ProviderError as exc:
                last_error = exc
                failure = translate_provider_error(exc)
                if response is None:
                    record_request_failure(self.usage, (perf_counter() - started) * 1000)
                self.circuit.failure()
                self.last_error = str(failure)
                if isinstance(failure, ProviderUnavailable) and getattr(exc, "code", None) not in {429, 503}:
                    raise failure from exc
            else:
                try:
                    parsed = getattr(response, "parsed", None) or getattr(response, "text", None)
                    if parsed is None:
                        raise ProviderResponseError("Gemini returned no structured content")
                    result = validate_model(model, parsed)
                    self.circuit.success()
                    self.last_error = None
                    return result
                except ProviderResponseError as exc:
                    last_error = exc
                    self.circuit.failure()
                    self.last_error = str(exc)
            if attempt < settings.provider_retry_count:
                await asyncio.sleep(0.5 * (2 ** attempt))
        if isinstance(last_error, (ProviderRateLimited, ProviderUnavailable)):
            raise last_error
        raise ProviderUnavailable(self.last_error or "Gemini structured response failed")

    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        response = await self._structured(
            HypothesisBatch,
            "Generate diverse competing incident hypotheses. Include expected observations and evidence gaps. "
            "Do not turn an observed symptom into an unsupported root cause.",
            context,
        )
        known = allowed_evidence_ids(context)
        values = [hypothesis.model_dump() for hypothesis in response.hypotheses]
        for hypothesis in values:
            validate_references(
                hypothesis["supporting_evidence_ids"] + hypothesis["contradicting_evidence_ids"],
                known,
                "hypothesis evidence IDs",
            )
        return values

    async def select_next_action(
        self, state_dict: dict[str, Any], tool_specs: Sequence[Any]
    ) -> dict[str, Any] | None:
        schemas = [tool_schema(spec) for spec in tool_specs]
        if not schemas:
            return None
        allowed = {schema["name"] for schema in schemas}
        types = self._types()
        declarations = []
        for schema in schemas:
            parameters = {
                "type": "object",
                "properties": {
                    "arguments": schema["parameters"],
                    "reason": {"type": "string", "description": "Why this observation is needed."},
                },
                "required": ["arguments", "reason"],
                "additionalProperties": False,
            }
            declarations.append(
                types.FunctionDeclaration(
                    name=schema["name"],
                    description=schema["description"][:1000],
                    parameters_json_schema=parameters,
                )
            )
        declarations.append(
            types.FunctionDeclaration(
                name="finish_investigation",
                description="Stop when evidence is sufficient or no relevant approved observation remains.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {"reason": {"type": "string"}},
                    "required": ["reason"],
                    "additionalProperties": False,
                },
            )
        )
        client = self._get_client()
        response = None
        last_error: BaseException | None = None
        for attempt in range(settings.provider_retry_count + 1):
            if self.circuit.is_open:
                self.last_error = "Provider circuit breaker is open"
                raise ProviderUnavailable(self.last_error)
            started = perf_counter()
            response = None
            try:
                response = await client.aio.models.generate_content(
                    model=self.model,
                    contents=content_prompt(
                        "Choose one registered read-only function only if it resolves a hypothesis or evidence gap. "
                        "Otherwise call finish_investigation. Do not execute or request any unregistered operation.",
                        state_dict,
                    ),
                    config=types.GenerateContentConfig(
                        temperature=0,
                        max_output_tokens=settings.max_model_output_tokens,
                        tools=[types.Tool(function_declarations=declarations)],
                        tool_config=types.ToolConfig(
                            function_calling_config=types.FunctionCallingConfig(mode="AUTO")
                        ),
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                    ),
                )
            except Exception as exc:
                last_error = exc
                failure = translate_provider_error(exc)
                record_request_failure(self.usage, (perf_counter() - started) * 1000)
                self.circuit.failure()
                self.last_error = str(failure)
                if attempt < settings.provider_retry_count:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                else:
                    raise failure from exc
            else:
                record_usage(
                    self.usage,
                    getattr(response, "usage_metadata", None),
                    (perf_counter() - started) * 1000,
                )
                self.circuit.success()
                self.last_error = None
                break
        if response is None:
            raise ProviderUnavailable(str(last_error or "Gemini action response failed"))
        calls = getattr(response, "function_calls", None) or []
        if len(calls) > 1:
            raise ProviderResponseError("Gemini returned multiple actions; expected one")
        if not calls:
            return None
        call = calls[0]
        if call.name == "finish_investigation":
            self.last_stop_reason = str(
                (call.args or {}).get("reason", "No further action is useful.")
            )[:800]
            return None
        if call.name not in allowed:
            raise ProviderResponseError("Gemini selected an unregistered investigation tool")
        arguments = call.args or {}
        if not isinstance(arguments, Mapping) or not isinstance(
            arguments.get("arguments"), Mapping
        ):
            raise ProviderResponseError("Gemini returned invalid tool arguments")
        return {
            "tool_name": call.name,
            "arguments": dict(arguments["arguments"]),
            "reason": str(arguments.get("reason", "Selected from current evidence gaps."))[:800],
        }

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        response = await self._structured(
            EvidenceEvaluation,
            "Evaluate new evidence against existing hypotheses. Preserve contradicting observations and state what remains missing.",
            {"state": state_dict, "new_evidence": new_evidence},
        )
        known_ids = allowed_evidence_ids(state_dict) | {
            str(item["id"]) for item in new_evidence if item.get("id")
        }
        known_hypotheses = {
            str(item["id"]) for item in state_dict.get("hypotheses", []) if item.get("id")
        }
        updates = [update.model_dump() for update in response.updates]
        for update in updates:
            if update["hypothesis_id"] not in known_hypotheses:
                raise ProviderResponseError("Gemini updated an unknown hypothesis")
            validate_references(
                update["supporting_evidence_ids"] + update["contradicting_evidence_ids"],
                known_ids,
                "evidence update IDs",
            )
        return updates

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        response = await self._structured(
            DiagnosisOutput,
            "Produce a diagnosis with an evidence-backed causal chain. Use insufficient_evidence when a causal mechanism is not established.",
            state_dict,
        )
        diagnosis = response.model_dump()
        known = allowed_evidence_ids(state_dict)
        validate_references(
            diagnosis["supporting_evidence_ids"] + diagnosis["contradicting_evidence_ids"],
            known,
            "diagnosis evidence IDs",
        )
        for link in diagnosis["causal_chain"]:
            validate_references(link["evidence_ids"], known, "causal-chain evidence IDs")
        if (
            diagnosis["confidence_band"] != "insufficient_evidence"
            and not diagnosis["supporting_evidence_ids"]
        ):
            raise ProviderResponseError("A diagnosis without support must be insufficient_evidence")
        return diagnosis

    async def list_models(self) -> list[dict[str, Any]]:
        if not self.configured:
            return []
        client = self._get_client()
        try:
            entries = await asyncio.to_thread(lambda: list(client.models.list()))
        except Exception as exc:
            failure = translate_provider_error(exc)
            self.last_error = str(failure)
            raise failure from exc
        models = []
        for entry in entries:
            name = str(getattr(entry, "name", "")).removeprefix("models/")
            actions = getattr(entry, "supported_actions", None) or []
            if name and (not actions or "generateContent" in actions):
                models.append(
                    {
                        "id": name,
                        "display_name": str(getattr(entry, "display_name", name))[:120],
                        "structured_output": None,
                    }
                )
        return models

    async def validate_connection(self) -> ProviderHealth:
        if not self.configured:
            return self.health()
        try:
            models = await self.list_models()
        except ProviderError as exc:
            return ProviderHealth(
                state="provider_unavailable",
                provider=self.provider_name,
                model=self.model,
                configured=True,
                reachable=False,
                reason=str(exc),
            )
        selected = (self.model or "").removeprefix("models/")
        if selected not in {item["id"] for item in models}:
            return ProviderHealth(
                state="provider_unavailable",
                provider=self.provider_name,
                model=self.model,
                configured=True,
                reachable=True,
                reason="The selected Gemini model is unavailable or does not support generation.",
            )
        return ProviderHealth(
            state="live_ai",
            provider=self.provider_name,
            model=self.model,
            configured=True,
            reachable=True,
        )
