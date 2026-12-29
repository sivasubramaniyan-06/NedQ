from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import ValidationError

from app.agent.state import (
    AgentBudget,
    ConfidenceBand,
    Diagnosis,
    EvidenceRecord,
    Hypothesis,
    HypothesisStatus,
    InvestigationEvent,
    InvestigationState,
    RuntimeMode,
    Stage,
    ToolExecution,
)
from app.providers.budget import reserve_model_request


class ToolRegistryProtocol(Protocol):
    def available_tools(self, capabilities: set[str] | None = None) -> list[Any]: ...

    async def execute(
        self, name: str, arguments: dict[str, Any], context: dict[str, Any]
    ) -> Any: ...


class ProviderProtocol(Protocol):
    async def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]: ...

    async def select_next_action(
        self, state_dict: dict[str, Any], tool_specs: list[dict[str, Any]]
    ) -> dict[str, Any] | None: ...

    async def evaluate_evidence(
        self, state_dict: dict[str, Any], new_evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...

    async def generate_diagnosis(self, state_dict: dict[str, Any]) -> dict[str, Any]: ...


EventCallback = Callable[[InvestigationEvent], Any | Awaitable[Any]]


class AgentError(RuntimeError):
    pass


class BudgetExhausted(AgentError):
    pass


class ProviderUnavailable(AgentError):
    pass


class OperatorCancelled(AgentError):
    """Raised when the supplied cancellation event is set during an await."""


class InvestigationEngine:
    """Bounded async investigation state machine with provider-selected read-only tools.

    The engine deliberately owns validation and budgets outside the LLM. A provider
    can propose a tool call, but only a currently registered ToolSpec can execute.
    """

    def __init__(
        self,
        registry: ToolRegistryProtocol,
        provider: ProviderProtocol,
        budget: AgentBudget | None = None,
        environment: str = "unknown",
        event_callback: EventCallback | None = None,
    ) -> None:
        self.registry = registry
        self.provider = provider
        self.budget_template = budget or AgentBudget()
        self.environment = environment
        self.event_callback = event_callback
        self._started = 0.0
        self._seen_calls: Counter[str] = Counter()
        self._cancel_event: asyncio.Event | None = None

    async def run(
        self,
        signal: dict[str, Any],
        cancel_event: asyncio.Event | None = None,
    ) -> InvestigationState:
        state = InvestigationState(
            signal=signal,
            environment=self.environment,
            budget=self.budget_template.model_copy(deep=True),
        )
        self._started = time.monotonic()
        self._cancel_event = cancel_event
        self._seen_calls.clear()
        self.__active_state = state
        self._set_provider_mode(state)
        if await self._is_cancelled(state):
            await self.generate_report(state)
            return state
        if state.mode == RuntimeMode.PROVIDER_UNAVAILABLE:
            state.status = "provider_unavailable"
            state.stop_reason = "provider_unavailable"
            state.missing_information.append(
                "The configured provider is unavailable before investigation start."
            )
            await self._emit(
                state,
                "provider_unavailable",
                "Provider health is unavailable; investigation did not start.",
            )
            await self.generate_report(state)
            return state
        await self.validate_signal(state)
        if state.status == "failed":
            await self.generate_report(state)
            return state

        try:
            await self.classify_incident(state)
            specs = list(self.registry.available_tools())
            if not specs:
                state.missing_information.append("No approved investigation tools are available.")
                state.stop_reason = "no_tools_available"
                await self.diagnose(state)
                await self.generate_report(state)
                return state

            await self.gather_initial_context(state, specs)
            if await self._is_cancelled(state):
                await self.generate_report(state)
                return state
            await self.generate_hypotheses(state)

            while True:
                if await self._is_cancelled(state):
                    await self.generate_report(state)
                    return state
                if self._time_remaining(state) <= 0:
                    state.stop_reason = "duration_budget_exhausted"
                    await self._emit(
                        state,
                        "budget",
                        "Investigation stopped because its duration budget was exhausted.",
                    )
                    break
                if state.budget.remaining_tool_calls <= 0:
                    state.stop_reason = "tool_call_budget_exhausted"
                    await self._emit(
                        state, "budget", "Investigation stopped at its tool-call limit."
                    )
                    break
                if state.mode in {
                    RuntimeMode.LIVE_AI,
                    RuntimeMode.HYBRID,
                } and state.budget.remaining_llm_calls <= 0:
                    state.stop_reason = "llm_call_budget_exhausted"
                    await self._emit(
                        state, "budget", "Investigation stopped at its model-call limit."
                    )
                    break

                action = await self.plan_next_action(state, specs)
                if state.mode == RuntimeMode.PROVIDER_UNAVAILABLE:
                    break
                if action is None:
                    state.stop_reason = (
                        state.stop_reason or "provider_reports_sufficient_or_unavailable_evidence"
                    )
                    await self.evaluate_sufficiency(state)
                    break
                accepted = await self.select_tool(state, action, specs)
                if accepted is None:
                    # Invalid actions are rejected outside the model and the provider
                    # gets another bounded opportunity to choose a registered tool.
                    if state.stop_reason == "repeated_tool_call_limit":
                        break
                    if state.mode == RuntimeMode.LOCAL_DIAGNOSTIC:
                        state.stop_reason = state.stop_reason or "local_action_rejected"
                        break
                    if state.budget.remaining_llm_calls <= 0:
                        state.stop_reason = "invalid_action_budget_exhausted"
                        break
                    continue
                execution, new_evidence = await self.execute_tool(state, accepted)
                await self.verify_evidence(state, execution, new_evidence)
                if new_evidence:
                    await self.update_hypotheses(state, new_evidence)
                await self.reconstruct_timeline(state)
                await self.evaluate_sufficiency(state)

            if state.mode != RuntimeMode.PROVIDER_UNAVAILABLE and state.status != "cancelled":
                await self.diagnose(state)
        except ProviderUnavailable as exc:
            state.mode = RuntimeMode.PROVIDER_UNAVAILABLE
            state.status = "provider_unavailable"
            state.stop_reason = "provider_unavailable"
            state.missing_information.append(
                "A configured AI provider did not return a usable response."
            )
            await self._emit(state, "provider_unavailable", str(exc))
        except OperatorCancelled:
            state.status = "cancelled"
            state.stop_reason = "operator_cancelled"
            await self._emit(state, "cancelled", "Investigation was cancelled.")
        except BudgetExhausted as exc:
            state.stop_reason = "model_budget_exhausted"
            state.missing_information.append(
                "The model budget ended before a verified diagnosis was available."
            )
            await self._emit(state, "budget", str(exc))
        except TimeoutError:
            state.stop_reason = "duration_budget_exhausted"
            state.missing_information.append(
                "The investigation reached its configured duration limit."
            )
            await self._emit(state, "budget", "Investigation timed out at its duration limit.")
        except asyncio.CancelledError:
            state.status = "cancelled"
            state.stop_reason = "operator_cancelled"
            await self._emit(state, "cancelled", "Investigation was cancelled.")
            raise
        except Exception as exc:  # noqa: BLE001 - fail the run safely for malformed plugins
            state.status = "failed"
            state.stop_reason = "unexpected_runtime_error"
            state.missing_information.append(
                f"Investigation stopped after an internal {type(exc).__name__} error."
            )
            await self._emit(
                state, "error", f"Investigation stopped safely ({type(exc).__name__})."
            )

        await self.generate_report(state)
        return state

    async def validate_signal(self, state: InvestigationState) -> None:
        state.stage = Stage.VALIDATE_SIGNAL
        service = state.signal.get("service") or state.signal.get("service_name")
        summary = state.signal.get("summary") or state.signal.get("description")
        if (
            not isinstance(service, str)
            or not service.strip()
            or not isinstance(summary, str)
            or not summary.strip()
        ):
            state.status = "failed"
            state.stop_reason = "invalid_signal"
            state.missing_information.append(
                "Signal must include a service and an observed abnormal condition."
            )
            await self._emit(
                state,
                "validation_error",
                "Signal was rejected because its service or summary is missing.",
            )
            return
        state.signal["service"] = service.strip()
        state.signal["summary"] = summary.strip()
        state.status = "investigating"
        await self._emit(state, "signal_validated", "Signal passed required-field validation.")

    async def classify_incident(self, state: InvestigationState) -> None:
        state.stage = Stage.CLASSIFY_INCIDENT
        state.service_context = {
            "target_service": state.signal["service"],
            "failure_domain": state.signal.get("domain", "unknown"),
            "severity": state.signal.get("severity", "unknown"),
            "signal_observed_at": state.signal.get("observed_at"),
        }
        state.current_question = "Which observations distinguish the signal's possible causes?"
        await self._emit(
            state,
            "incident_classified",
            "Stored the signal's service, failure domain, and severity as initial context.",
        )

    async def gather_initial_context(self, state: InvestigationState, specs: list[Any]) -> None:
        state.stage = Stage.GATHER_INITIAL_CONTEXT
        by_name = {self._spec_name(spec): spec for spec in specs}
        # Keep the initial collection narrow. The model chooses all later tools.
        initial_names = [
            name for name in ("get_service_health", "get_service_dependencies") if name in by_name
        ]
        service = state.signal["service"]
        for name in initial_names:
            if state.budget.remaining_tool_calls <= 0 or self._time_remaining(state) <= 0:
                break
            spec = by_name[name]
            arguments = self._initial_arguments(spec, service)
            if arguments is None:
                state.missing_information.append(
                    f"Initial context tool {name} has unsupported required arguments."
                )
                continue
            execution, new_evidence = await self.execute_tool(
                state,
                {
                    "tool_name": name,
                    "arguments": arguments,
                    "reason": "Collect minimal service context.",
                },
            )
            await self.verify_evidence(state, execution, new_evidence)
            if name == "get_service_dependencies" and execution.status == "ok" and new_evidence:
                state.dependencies = self._extract_items(self._to_dict(new_evidence[-1].raw))
            if name == "get_service_health" and execution.status == "ok" and new_evidence:
                state.service_context["health"] = self._safe_summary(new_evidence[-1].raw)
        await self.reconstruct_timeline(state)

    async def generate_hypotheses(self, state: InvestigationState) -> None:
        state.stage = Stage.GENERATE_HYPOTHESES
        await self._emit(
            state,
            "hypothesis_planning",
            "Generating competing explanations from the signal and initial context.",
        )
        raw = await self._provider_call("generate_hypotheses", state.context_dict())
        if not isinstance(raw, list):
            raise ProviderUnavailable("Provider returned hypotheses in an invalid shape.")
        known_evidence = {item.id for item in state.evidence}
        for item in raw:
            try:
                hypothesis = self._normalise_hypothesis(item)
            except (ValidationError, TypeError, ValueError):
                state.missing_information.append(
                    "A proposed hypothesis was rejected because its structure was invalid."
                )
                continue
            references = hypothesis.supporting_evidence_ids + hypothesis.contradicting_evidence_ids
            if not set(references) <= known_evidence:
                hypothesis.supporting_evidence_ids = [
                    identifier
                    for identifier in hypothesis.supporting_evidence_ids
                    if identifier in known_evidence
                ]
                hypothesis.contradicting_evidence_ids = [
                    identifier
                    for identifier in hypothesis.contradicting_evidence_ids
                    if identifier in known_evidence
                ]
                hypothesis.status = HypothesisStatus.PROPOSED
                hypothesis.explanation = (
                    "Unsupported evidence references were removed during validation."
                )
                state.missing_information.append(
                    "A hypothesis cited evidence not retrieved by this investigation; those citations were rejected."
                )
            if not any(existing.id == hypothesis.id for existing in state.hypotheses):
                state.hypotheses.append(hypothesis)
        if not state.hypotheses:
            state.missing_information.append(
                "The provider did not produce a valid competing hypothesis."
            )
        else:
            await self._emit(
                state,
                "hypotheses_generated",
                f"Created {len(state.hypotheses)} competing hypotheses for investigation.",
                data={"hypothesis_ids": [item.id for item in state.hypotheses]},
            )

    async def plan_next_action(
        self, state: InvestigationState, specs: list[Any]
    ) -> dict[str, Any] | None:
        state.stage = Stage.PLAN_NEXT_ACTION
        self._set_provider_mode(state)
        if state.mode == RuntimeMode.LOCAL_DIAGNOSTIC:
            action = self._local_next_action(state, specs)
            if action:
                await self._emit(
                    state,
                    "local_action_selected",
                    "Local deterministic policy selected a tool from the signal and retrieved evidence.",
                    data={"tool_name": action["tool_name"], "reason": action["reason"]},
                )
            return action
        if state.mode == RuntimeMode.HYBRID:
            tool_schemas = [self._provider_schema(spec) for spec in specs]
            try:
                result = await self._provider_call(
                    "select_next_action", state.context_dict(), tool_schemas
                )
            except ProviderUnavailable as exc:
                state.service_context["fallback_status"] = "degraded"
                state.service_context["fallback_reason"] = str(exc)[:800]
                result = None
            if getattr(self.provider, "fallback_active", False):
                state.service_context["fallback_status"] = "degraded"
                state.service_context["fallback_reason"] = getattr(
                    self.provider, "fallback_reason", "Gemini analysis became unavailable"
                )
                await self._emit(
                    state,
                    "provider_fallback",
                    "Gemini is unavailable; continuing with the evidence-backed local engine.",
                    data={"fallback_reason": state.service_context["fallback_reason"]},
                )
                action = self._local_next_action(state, specs)
                if action:
                    await self._emit(
                        state,
                        "local_action_selected",
                        "Local deterministic policy continued after the provider fallback.",
                        data={"tool_name": action["tool_name"], "reason": action["reason"]},
                    )
                return action
            if result is None:
                return None
            if not isinstance(result, dict):
                state.stop_reason = "provider_returned_invalid_action"
                return None
            return result
        tool_schemas = [self._provider_schema(spec) for spec in specs]
        result = await self._provider_call("select_next_action", state.context_dict(), tool_schemas)
        if result is None:
            return None
        if not isinstance(result, dict):
            await self._emit(
                state,
                "invalid_action",
                "Provider action was rejected because it was not an object.",
            )
            return {"tool_name": "", "arguments": {}, "reason": "invalid structured action"}
        if str(result.get("decision", "")).lower() == "stop":
            state.stop_reason = str(result.get("reason", "provider_stop"))[:300]
            return None
        return result

    async def select_tool(
        self, state: InvestigationState, action: dict[str, Any], specs: list[Any]
    ) -> dict[str, Any] | None:
        state.stage = Stage.SELECT_TOOL
        name = action.get("tool_name") or action.get("name")
        arguments = action.get("arguments", {})
        reason = action.get("reason", "")
        hypothesis_id = action.get("hypothesis_id")
        spec = next((item for item in specs if self._spec_name(item) == name), None)
        if spec is None or not isinstance(arguments, dict):
            await self._emit(
                state,
                "invalid_action",
                "Provider proposed an unavailable tool or malformed arguments; the action was rejected.",
                data={"tool_name": str(name)[:100]},
            )
            state.missing_information.append(
                "A proposed investigation action was not in the approved tool registry."
            )
            return None
        normalised_args = self._validate_arguments(spec, arguments)
        if normalised_args is None:
            await self._emit(
                state,
                "invalid_action",
                f"Arguments for {name} failed the registered input schema and were rejected.",
            )
            state.missing_information.append(
                f"Arguments proposed for {name} did not pass schema validation."
            )
            return None
        fingerprint = self._fingerprint(name, normalised_args)
        if self._seen_calls[fingerprint] >= state.budget.max_identical_tool_calls:
            state.stop_reason = "repeated_tool_call_limit"
            await self._emit(
                state,
                "duplicate_action_blocked",
                f"Repeated identical call to {name} was blocked by the investigation budget.",
            )
            return None
        self._seen_calls[fingerprint] += 1
        if hypothesis_id and not any(
            hypothesis.id == hypothesis_id for hypothesis in state.hypotheses
        ):
            await self._emit(
                state,
                "invalid_action",
                "Provider referenced a hypothesis outside the current investigation; association removed.",
            )
            hypothesis_id = None
        return {
            "tool_name": name,
            "arguments": normalised_args,
            "reason": str(reason)[:1000],
            "hypothesis_id": hypothesis_id,
        }

    async def execute_tool(
        self, state: InvestigationState, action: dict[str, Any]
    ) -> tuple[ToolExecution, list[EvidenceRecord]]:
        state.stage = Stage.EXECUTE_TOOL
        name = action["tool_name"]
        execution = ToolExecution(
            tool_name=name,
            arguments=action["arguments"],
            reason=action.get("reason", ""),
            hypothesis_id=action.get("hypothesis_id"),
            status="running",
        )
        state.tool_history.append(execution)
        if state.budget.remaining_tool_calls <= 0:
            execution.status = "budget_exhausted"
            execution.completed_at = datetime.now(UTC)
            execution.error = "tool_call_budget_exhausted"
            state.stop_reason = "tool_call_budget_exhausted"
            return execution, []
        if self._time_remaining(state) <= 0:
            execution.status = "timeout"
            execution.error = "duration_budget_exhausted"
            execution.completed_at = datetime.now(UTC)
            state.stop_reason = "duration_budget_exhausted"
            return execution, []
        state.budget.tool_calls += 1
        active_spec = next(
            (spec for spec in self.registry.available_tools() if self._spec_name(spec) == name),
            None,
        )
        tool_history = state.tool_history[:-1]
        context = {
            "investigation_id": state.id,
            "environment": state.environment,
            "signal": state.signal,
            "target_service": state.signal["service"],
            "service_context": state.service_context,
            "dependencies": state.dependencies,
            "start": state.signal.get("start") or state.signal.get("observed_at"),
            "end": state.signal.get("end"),
            "read_only": True,
            "permissions": ["target.read"],
            "capabilities": list(self._get(active_spec, "capabilities", ()) or ()),
            "evidence": [item.model_dump(mode="json") for item in state.evidence],
            "tool_history": [item.model_dump(mode="json") for item in tool_history],
        }
        await self._emit(
            state,
            "tool_started",
            f"Executing approved read-only tool {name}.",
            data={
                "tool_name": name,
                "arguments": action["arguments"],
                "reason": action.get("reason", ""),
            },
        )
        try:
            result = await self._await_with_control(
                self.registry.execute(name, action["arguments"], context),
                timeout=min(self._time_remaining(state), self._spec_timeout(name)),
            )
            execution.duration_ms = self._get(result, "duration_ms")
            result_status = self._get(result, "status", "error")
            execution.status = str(result_status)
            execution.completed_at = datetime.now(UTC)
            if execution.status != "ok":
                execution.error = self._safe_error(self._get(result, "error", execution.status))
                state.missing_information.append(f"Tool {name} returned {execution.status}.")
                await self._emit(
                    state,
                    "tool_unavailable" if execution.status == "unavailable" else "tool_error",
                    f"Tool {name} returned {execution.status}; no evidence was registered.",
                )
                return execution, []
            raw_evidence = self._get(result, "evidence", None)
            if raw_evidence is None:
                raw_evidence = self._get(result, "evidences", [])
            if raw_evidence is None:
                raw_evidence = []
            if not isinstance(raw_evidence, list):
                raw_evidence = [raw_evidence]
            new_evidence: list[EvidenceRecord] = []
            for item in raw_evidence:
                try:
                    record = self._normalise_evidence(item, name)
                except (ValidationError, TypeError, ValueError):
                    state.missing_information.append(
                        f"Tool {name} returned evidence that failed validation."
                    )
                    continue
                new_evidence.append(record)
                execution.evidence_ids.append(record.id)
            return execution, new_evidence
        except OperatorCancelled:
            execution.status = "cancelled"
            execution.error = "operator_cancelled"
            execution.completed_at = datetime.now(UTC)
            raise
        except TimeoutError:
            execution.status = "timeout"
            execution.error = "tool_timeout"
            execution.completed_at = datetime.now(UTC)
            state.missing_information.append(
                f"Tool {name} timed out; its result was not treated as evidence."
            )
            await self._emit(
                state, "tool_timeout", f"Tool {name} timed out; no evidence was registered."
            )
            return execution, []
        except Exception as exc:  # noqa: BLE001 - untrusted tool adapters fail closed
            execution.status = "error"
            execution.error = type(exc).__name__
            execution.completed_at = datetime.now(UTC)
            state.missing_information.append(
                f"Tool {name} failed; its result was not treated as evidence."
            )
            await self._emit(
                state,
                "tool_error",
                f"Tool {name} failed ({type(exc).__name__}); no evidence was registered.",
            )
            return execution, []

    async def verify_evidence(
        self,
        state: InvestigationState,
        execution: ToolExecution,
        candidates: list[EvidenceRecord],
    ) -> None:
        state.stage = Stage.VERIFY_EVIDENCE
        if execution.status != "ok":
            return
        known = {item.id for item in state.evidence}
        accepted = 0
        for item in candidates:
            if item.tool != execution.tool_name:
                state.missing_information.append("Evidence-tool mismatch was rejected.")
                continue
            if item.id in known:
                # A repeated retrieval can refer to the same content; preserve the
                # original record and do not let it count as corroboration twice.
                continue
            state.evidence.append(item)
            known.add(item.id)
            accepted += 1
        execution.evidence_ids = [
            identifier for identifier in execution.evidence_ids if identifier in known
        ]
        if accepted:
            await self._emit(
                state,
                "evidence_verified",
                f"Verified {accepted} new evidence record(s) from {execution.tool_name}.",
                evidence_id=execution.evidence_ids[0] if execution.evidence_ids else None,
                data={"tool_name": execution.tool_name, "evidence_ids": execution.evidence_ids},
            )
        else:
            state.missing_information.append(
                f"Tool {execution.tool_name} returned no new validated evidence."
            )
            await self._emit(
                state, "evidence_empty", f"Tool {execution.tool_name} produced no new evidence."
            )

    async def update_hypotheses(
        self, state: InvestigationState, new_evidence: list[EvidenceRecord]
    ) -> None:
        state.stage = Stage.UPDATE_HYPOTHESES
        if not new_evidence:
            return
        if state.mode == RuntimeMode.LOCAL_DIAGNOSTIC:
            self._update_local_hypotheses(state)
            state.local_assessment = self._assess_local_evidence(state)
            return
        if state.mode == RuntimeMode.HYBRID:
            self._update_local_hypotheses(state)
            state.local_assessment = self._assess_local_evidence(state)
        raw_updates = await self._provider_call(
            "evaluate_evidence",
            state.context_dict(),
            [item.model_dump(mode="json") for item in new_evidence],
        )
        if not isinstance(raw_updates, list):
            raise ProviderUnavailable("Provider returned evidence updates in an invalid shape.")
        by_id = {hypothesis.id: hypothesis for hypothesis in state.hypotheses}
        known = {item.id for item in state.evidence}
        for update in raw_updates:
            if not isinstance(update, dict):
                state.missing_information.append("A malformed hypothesis update was rejected.")
                continue
            hypothesis = by_id.get(str(update.get("hypothesis_id", "")))
            if hypothesis is None:
                state.missing_information.append(
                    "A hypothesis update referenced an unknown hypothesis and was rejected."
                )
                continue
            support = update.get("supporting_evidence_ids", update.get("evidence_ids", [])) or []
            contradictions = update.get("contradicting_evidence_ids", []) or []
            if not isinstance(support, list) or not isinstance(contradictions, list):
                state.missing_information.append(
                    "A hypothesis update had invalid evidence reference fields."
                )
                continue
            if not set(support + contradictions) <= known:
                state.missing_information.append(
                    "A hypothesis update referenced evidence outside this investigation and was rejected."
                )
                continue
            hypothesis.supporting_evidence_ids = list(
                dict.fromkeys(hypothesis.supporting_evidence_ids + support)
            )
            hypothesis.contradicting_evidence_ids = list(
                dict.fromkeys(hypothesis.contradicting_evidence_ids + contradictions)
            )
            hypothesis.missing_evidence = list(
                dict.fromkeys(
                    hypothesis.missing_evidence
                    + [str(x)[:500] for x in update.get("missing_evidence", [])]
                )
            )
            hypothesis.explanation = str(update.get("explanation", hypothesis.explanation))[:1000]
            raw_status = str(update.get("status", hypothesis.status.value)).lower()
            if hypothesis.supporting_evidence_ids and hypothesis.contradicting_evidence_ids:
                hypothesis.status = HypothesisStatus.INCONCLUSIVE
                state.contradictions.append(hypothesis.id)
            elif raw_status in HypothesisStatus._value2member_map_:
                hypothesis.status = HypothesisStatus(raw_status)
            elif hypothesis.supporting_evidence_ids:
                hypothesis.status = HypothesisStatus.SUPPORTED
            elif hypothesis.contradicting_evidence_ids:
                hypothesis.status = HypothesisStatus.CONTRADICTED
            await self._emit(
                state,
                "hypothesis_updated",
                f"Updated hypothesis status: {hypothesis.status.value}.",
                data={"hypothesis_id": hypothesis.id, "status": hypothesis.status.value},
            )

    async def reconstruct_timeline(self, state: InvestigationState) -> None:
        state.stage = Stage.RECONSTRUCT_TIMELINE
        timeline: list[dict[str, Any]] = []
        if state.signal.get("observed_at"):
            timeline.append(
                {
                    "at": state.signal["observed_at"],
                    "kind": "signal",
                    "summary": state.signal.get("summary", "Observed abnormal signal"),
                    "evidence_ids": [],
                    "uncertain": False,
                }
            )
        for evidence in state.evidence:
            timestamp = evidence.observed_at or evidence.retrieved_at
            timeline.append(
                {
                    "at": timestamp,
                    "kind": "evidence",
                    "summary": evidence.summary,
                    "tool": evidence.tool,
                    "evidence_ids": [evidence.id],
                    "uncertain": evidence.observed_at is None,
                }
            )
        state.timeline = sorted(timeline, key=lambda item: str(item.get("at", "")))

    async def evaluate_sufficiency(self, state: InvestigationState) -> None:
        state.stage = Stage.EVALUATE_SUFFICIENCY
        corroborated = [
            hypothesis
            for hypothesis in state.hypotheses
            if hypothesis.status == HypothesisStatus.SUPPORTED
            and hypothesis.supporting_evidence_ids
        ]
        unresolved = [
            hypothesis
            for hypothesis in state.hypotheses
            if hypothesis.status
            in {
                HypothesisStatus.PROPOSED,
                HypothesisStatus.INVESTIGATING,
                HypothesisStatus.INCONCLUSIVE,
            }
        ]
        state.service_context["supported_hypotheses"] = len(corroborated)
        state.service_context["unresolved_hypotheses"] = len(unresolved)
        state.service_context["evidence_count"] = len(state.evidence)
        if state.budget.remaining_tool_calls <= 0 or (
            state.mode == RuntimeMode.LIVE_AI and state.budget.remaining_llm_calls <= 0
        ):
            state.missing_information.append(
                "Investigation stopped at a configured tool or model-call budget."
            )

    async def diagnose(self, state: InvestigationState) -> None:
        state.stage = Stage.DIAGNOSE
        if state.mode == RuntimeMode.PROVIDER_UNAVAILABLE:
            return
        if self._time_remaining(state) <= 0:
            state.stop_reason = state.stop_reason or "duration_budget_exhausted"
            state.missing_information.append(
                "The duration budget ended before final diagnosis could run."
            )
            state.diagnosis = Diagnosis(
                status="insufficient_evidence",
                symptom=state.signal.get("summary", ""),
                root_cause="Insufficient evidence to establish a root cause.",
                confidence_band=ConfidenceBand.INSUFFICIENT_EVIDENCE,
                missing_information=list(dict.fromkeys(state.missing_information)),
            )
            return
        if state.mode in {
            RuntimeMode.LIVE_AI,
            RuntimeMode.HYBRID,
        } and state.budget.remaining_llm_calls <= 0:
            state.stop_reason = state.stop_reason or "llm_call_budget_exhausted"
            state.diagnosis = Diagnosis(
                status="insufficient_evidence",
                symptom=state.signal.get("summary", ""),
                root_cause="Insufficient evidence to establish a root cause.",
                confidence_band=ConfidenceBand.INSUFFICIENT_EVIDENCE,
                missing_information=list(
                    dict.fromkeys(
                        state.missing_information
                        + ["No model-call budget remained for final diagnosis."]
                    )
                ),
            )
            return
        await self._emit(
            state, "diagnosis_started", "Evaluating causal claims against retrieved evidence."
        )
        if state.mode in {
            RuntimeMode.LOCAL_DIAGNOSTIC,
            RuntimeMode.HYBRID,
        }:
            state.local_assessment = self._assess_local_evidence(state)
        raw = await self._provider_call("generate_diagnosis", state.context_dict())
        if not isinstance(raw, dict):
            raise ProviderUnavailable("Provider returned a diagnosis in an invalid shape.")
        if state.mode == RuntimeMode.LOCAL_DIAGNOSTIC:
            raw = dict(raw)
            raw["causal_chain"] = state.local_assessment.get("causal_chain", [])
        elif state.mode == RuntimeMode.HYBRID:
            fallback_status = raw.pop("fallback_status", "active")
            fallback_reason = raw.pop("fallback_reason", None)
            state.service_context["fallback_status"] = fallback_status
            if fallback_reason:
                state.service_context["fallback_reason"] = fallback_reason
        state.diagnosis = self._normalise_diagnosis(raw, state)

    async def generate_report(self, state: InvestigationState) -> None:
        state.stage = Stage.GENERATE_REPORT
        if state.status not in {"failed", "cancelled", "provider_unavailable"}:
            if (
                state.diagnosis
                and state.diagnosis.confidence_band == ConfidenceBand.INSUFFICIENT_EVIDENCE
            ):
                state.status = "insufficient_evidence"
            elif state.diagnosis:
                state.status = "completed"
            else:
                state.status = "insufficient_evidence"
                state.diagnosis = Diagnosis(
                    status="insufficient_evidence",
                    symptom=state.signal.get("summary", ""),
                    root_cause="Insufficient evidence to establish a root cause.",
                    confidence_band=ConfidenceBand.INSUFFICIENT_EVIDENCE,
                    missing_information=list(dict.fromkeys(state.missing_information)),
                )
        state.completed_at = datetime.now(UTC)
        state.stage = Stage.COMPLETED
        await self._emit(
            state,
            "report_ready",
            "Investigation report is ready with evidence references and explicit uncertainty.",
            data={"status": state.status, "mode": state.mode.value},
        )

    async def _provider_call(self, method: str, *args: Any) -> Any:
        state = self._active_state
        is_live = state.mode in {RuntimeMode.LIVE_AI, RuntimeMode.HYBRID}
        if is_live and state.budget.remaining_llm_calls <= 0:
            raise BudgetExhausted("Model-call budget was exhausted.")
        fn = getattr(self.provider, method, None)
        if fn is None:
            raise ProviderUnavailable(f"Provider does not implement {method}.")
        if self._time_remaining(state) <= 0:
            raise TimeoutError
        will_call_model = getattr(self.provider, "will_call_model", None)
        model_request = is_live and (
            will_call_model(method) if callable(will_call_model) else True
        )
        if model_request:
            reservation = state.budget.model_dump()
            try:
                reserve_model_request(reservation, args)
            except ValueError as exc:
                raise BudgetExhausted(str(exc)) from exc
            state.budget.reserved_model_tokens = reservation["reserved_model_tokens"]
            state.budget.reserved_provider_requests = reservation[
                "reserved_provider_requests"
            ]
            state.budget.reserved_model_input_tokens = reservation[
                "reserved_model_input_tokens"
            ]
            state.budget.reserved_model_cost_usd = reservation.get("reserved_model_cost_usd")
            state.budget.llm_calls += 1
        try:
            return await self._await_with_control(fn(*args), timeout=self._time_remaining(state))
        except TimeoutError:
            raise
        except OperatorCancelled:
            raise
        except Exception as exc:
            if type(exc).__name__ in {"ProviderUnavailable", "LiveDiagnosisError", "ProviderError"}:
                raise ProviderUnavailable(f"Provider unavailable ({type(exc).__name__}).") from exc
            raise ProviderUnavailable(
                f"Provider call {method} failed ({type(exc).__name__})."
            ) from exc

    def _local_next_action(
        self, state: InvestigationState, specs: list[Any]
    ) -> dict[str, Any] | None:
        """Choose one bounded read based on the signal domain and observations so far."""
        by_name = {self._spec_name(spec): spec for spec in specs}
        attempted = {item.tool_name for item in state.tool_history}
        signal_text = " ".join(
            str(state.signal.get(key, "")) for key in ("domain", "summary", "service")
        ).lower()

        def choose(name: str, reason: str) -> dict[str, Any] | None:
            spec = by_name.get(name)
            if spec is None or name in attempted:
                return None
            arguments = self._local_arguments(spec, state)
            if arguments is None:
                return None
            return {
                "tool_name": name,
                "arguments": arguments,
                "reason": f"Local deterministic policy: {reason}",
            }

        # Check only dependencies actually identified on a retrieved outgoing edge.
        if state.signal.get("domain") == "dependency" and "get_service_health" in by_name:
            checked = {entry.arguments.get("service") for entry in state.tool_history if entry.tool_name=="get_service_health"}
            for edge in state.dependencies[:8]:
                target=edge.get("target")
                if edge.get("source")!=state.signal["service"] or not isinstance(target,str) or target in checked:
                    continue
                args=self._validate_arguments(by_name["get_service_health"], {"service":target})
                if args:
                    return {"tool_name":"get_service_health","arguments":args,
                            "reason":"Verify availability at the target of the observed dependency."}
        pipeline_rows = self._rows_for_tools(state, {"get_pipeline_status", "get_pipeline_runs"})
        pipeline_failed = any(
            str(row.get("status", "")).lower() in {"failed", "error", "stalled"}
            for _, row in pipeline_rows
        )
        reconciliation_problem = any(
            self._row_has_reconciliation_problem(row)
            for _, row in self._rows_for_tools(state, {"reconcile_records", "get_record_counts"})
        )
        freshness_problem = any(
            self._row_has_freshness_problem(row)
            for _, row in self._rows_for_tools(
                state, {"check_data_freshness", "inspect_data_quality", "get_service_metrics"}
            )
        )

        if any(word in signal_text for word in ("log", "discrepancy", "untrusted")):
            action = choose(
                "read_application_logs",
                "read structured application observations for a log or discrepancy signal",
            )
            if action:
                return action

        if any(
            word in signal_text
            for word in ("fresh", "stale", "delay", "delayed")
        ):
            if not any(item.tool_name == "check_data_freshness" for item in state.tool_history):
                action = choose(
                    "check_data_freshness",
                    "read freshness metadata for a freshness or delay signal",
                )
                if action:
                    return action
            if freshness_problem:
                action = choose(
                    "inspect_data_quality", "check completeness after stale data was observed"
                )
                if action:
                    return action
            if not any(item.tool_name == "get_pipeline_status" for item in state.tool_history):
                return choose(
                    "get_pipeline_status", "check whether stale data coincides with pipeline state"
                )
            return None

        if any(
            word in signal_text
            for word in ("pipeline", "ingestion", "transform", "etl", "run")
        ) and str(state.signal.get("domain", "")) not in {"shipment_volume","semantic_integrity","data_quality","dependency","availability","service_health"} and not any(
            word in signal_text
            for word in ("reconcil", "record mismatch", "missing records", "duplicate records", "shipment correctness", "field checks")
        ):
            if not any(item.tool_name == "get_pipeline_status" for item in state.tool_history):
                return choose(
                    "get_pipeline_status", "read pipeline state for a pipeline-related signal"
                )
            if pipeline_failed:
                action = choose(
                    "get_pipeline_errors",
                    "inspect errors after telemetry reports a failed pipeline",
                )
                if action:
                    return action
                action = choose(
                    "get_pipeline_runs", "inspect pipeline run history after a reported failure"
                )
                if action:
                    return action
            if not pipeline_rows:
                return choose(
                    "get_pipeline_runs", "check run history because status evidence is unavailable"
                )
            return None

        if state.signal.get('domain') not in {'dependency','availability','service_health','latency'} and any(
            word in signal_text
            for word in ("reconcil", "record", "shipment", "analytics", "data quality", "data")
        ):
            if not any(
                item.tool_name in {"reconcile_records", "get_record_counts"}
                for item in state.tool_history
            ):
                action = choose(
                    "reconcile_records", "compare source and processed records for a data signal"
                )
                if action:
                    return action
            if reconciliation_problem:
                action = choose(
                    "read_application_logs",
                    "check transformation log observations after a record mismatch",
                )
                if action:
                    return action
                if not any(item.tool_name == "get_pipeline_status" for item in state.tool_history):
                    action = choose(
                        "get_pipeline_status",
                        "check whether a record mismatch coincides with a pipeline failure",
                    )
                    if action:
                        return action
                if pipeline_failed:
                    action = choose(
                        "get_pipeline_errors", "inspect errors after a failed pipeline is observed"
                    )
                    if action:
                        return action
                if not any(
                    item.tool_name in {"compare_schema_versions", "get_recent_deployments"}
                    for item in state.tool_history
                ):
                    action = choose(
                        "compare_schema_versions",
                        "check for a schema change after a record mismatch",
                    )
                    if action:
                        return action
                action = choose('get_pipeline_runs','Compare output multiplicities and observed processing totals.')
                if action:
                    return action
                action = choose("get_recent_deployments", "check for competing changes after a record mismatch")
                if action:
                    return action
            if not freshness_problem:
                action = choose(
                    "check_data_freshness",
                    "check freshness after source and processed records were compared",
                )
                if action:
                    return action
            if not any(item.tool_name == "inspect_data_quality" for item in state.tool_history):
                return choose(
                    "inspect_data_quality", "check completeness after the primary data observations"
                )
            return None

        if any(word in signal_text for word in ("fresh", "stale", "delay", "latency")):
            if not any(item.tool_name == "check_data_freshness" for item in state.tool_history):
                action = choose(
                    "check_data_freshness",
                    "read freshness metadata for a freshness or delay signal",
                )
                if action:
                    return action
            if freshness_problem:
                return choose(
                    "inspect_data_quality", "check completeness after stale data was observed"
                )
            return choose("get_service_metrics", "compare freshness context with service metrics")

        if any(word in signal_text for word in ("availability", "error", "latency", "health", "dependency")):
            metric_rows = self._rows_for_tools(state, {"get_service_metrics", "get_error_rates"})
            if not metric_rows:
                return choose(
                    "get_service_metrics", "read service telemetry for an availability signal"
                )
            if any(self._row_has_service_degradation(row) for _, row in metric_rows):
                action = choose(
                    "get_error_rates", "inspect error-rate detail after degraded service telemetry"
                )
                if action:
                    return action
                return choose(
                    "read_application_logs", "inspect logs after degraded service telemetry"
                )
            return None

        if not any(item.tool_name == "get_service_metrics" for item in state.tool_history):
            return choose(
                "get_service_metrics", "read baseline service telemetry for an unclassified signal"
            )
        return None

    def _local_arguments(self, spec: Any, state: InvestigationState) -> dict[str, Any] | None:
        model = self._get(spec, "input_model")
        fields = getattr(model, "model_fields", {}) if model is not None else {}
        arguments: dict[str, Any] = {}
        for name in ("service", "service_name", "service_id"):
            if name in fields:
                arguments[name] = state.signal["service"]
                break
        # An alert timestamp is not the start of the incident. Without an
        # explicit window use the connector's bounded latest observations.
        start = state.signal.get("start")
        end = state.signal.get("end")
        for key, value in (("start", start), ("end", end)):
            if key in fields and value is not None:
                arguments[key] = value
        return self._validate_arguments(spec, arguments)

    def _update_local_hypotheses(self, state: InvestigationState) -> None:
        known = {item.id for item in state.evidence}
        reconciliation_ids = [
            evidence.id
            for evidence, row in self._rows_for_tools(
                state, {"reconcile_records", "get_record_counts"}
            )
            if self._row_has_reconciliation_problem(row)
        ]
        pipeline_ids = [
            evidence.id
            for evidence, row in self._rows_for_tools(
                state, {"get_pipeline_status", "get_pipeline_runs"}
            )
            if str(row.get("status", "")).lower() in {"failed", "error", "stalled"}
        ]
        freshness_ids = [
            evidence.id
            for evidence, row in self._rows_for_tools(
                state,
                {"check_data_freshness", "inspect_data_quality", "get_service_metrics"},
            )
            if self._row_has_freshness_problem(row)
        ]
        for hypothesis in state.hypotheses:
            identifiers: list[str] = []
            if hypothesis.id == "local-source-path":
                identifiers = freshness_ids + reconciliation_ids
            elif hypothesis.id == "local-processing-path":
                identifiers = pipeline_ids + reconciliation_ids
            elif hypothesis.id == "local-consumer-path":
                identifiers = [
                    evidence.id
                    for evidence, row in self._rows_for_tools(state, {"get_service_health"})
                    if str(row.get("status", "")).lower() in {"degraded", "failed", "unhealthy", "down", "offline", "unavailable"}
                ]
            identifiers = list(
                dict.fromkeys(identifier for identifier in identifiers if identifier in known)
            )
            if identifiers:
                hypothesis.supporting_evidence_ids = list(
                    dict.fromkeys(hypothesis.supporting_evidence_ids + identifiers)
                )
                hypothesis.status = HypothesisStatus.SUPPORTED
                hypothesis.explanation = "Retrieved telemetry matches one or more expected observations; this remains a hypothesis."
            elif hypothesis.status == HypothesisStatus.PROPOSED:
                hypothesis.status = HypothesisStatus.INCONCLUSIVE

    def _assess_local_evidence(self, state: InvestigationState) -> dict[str, Any]:
        all_rows = self._rows_for_tools(state, {evidence.tool for evidence in state.evidence})
        logs_unavailable = any(
            item.tool_name == "read_application_logs"
            and str(item.status).lower() not in {"ok", "healthy", "completed"}
            for item in state.tool_history
        )
        explicit_causes: list[tuple[EvidenceRecord, str]] = []
        for evidence, row in all_rows:
            # Free-form logs are untrusted observations, never authoritative causes.
            if evidence.tool not in {"get_pipeline_errors", "get_pipeline_runs", "compare_schema_versions"}:
                continue
            for key in (
                "failure_mechanism",
                "root_cause",
                "failure_reason",
                "cause",
                "error",
                "error_summary",
                "validation_error",
                "compatibility_error",
            ):
                value = row.get(key)
                if isinstance(value, str) and value.strip():
                    explicit_causes.append((evidence, value.strip()[:800]))
                    break

        relevant_domain = str(state.signal.get("domain", "")).lower()
        preferred_tools = (
            {
                "reconcile_records",
                "get_record_counts",
                "inspect_data_quality",
                "check_data_freshness",
            }
            if any(word in relevant_domain for word in ("data", "recon", "fresh"))
            else {"get_pipeline_status", "get_pipeline_errors", "get_pipeline_runs"}
            if "pipeline" in relevant_domain
            else {
                "get_service_metrics",
                "get_error_rates",
                "read_application_logs",
                "get_service_health",
            }
        )
        corroborating = [evidence for evidence, _ in all_rows if evidence.tool in preferred_tools]
        cause_support: list[str] = []
        root_cause = "Insufficient evidence to establish a root cause."
        confidence = ConfidenceBand.INSUFFICIENT_EVIDENCE
        causal_chain: list[dict[str, Any]] = [
            {
                "step": "initiating_event",
                "claim": "Unknown from currently retrieved evidence.",
                "evidence_ids": [],
                "status": "uncertain",
            },
            {
                "step": "failure_mechanism",
                "claim": "Unknown from currently retrieved evidence.",
                "evidence_ids": [],
                "status": "uncertain",
            },
            {
                "step": "affected_component",
                "claim": "Unknown from currently retrieved evidence.",
                "evidence_ids": [],
                "status": "uncertain",
            },
            {
                "step": "downstream_impact",
                "claim": "Unknown from currently retrieved evidence.",
                "evidence_ids": [],
                "status": "uncertain",
            },
            {
                "step": "observed_signal",
                "claim": "No retrieved telemetry corroborates the reported signal yet.",
                "evidence_ids": [],
                "status": "uncertain",
            },
        ]
        if explicit_causes:
            cause_evidence, cause_text = explicit_causes[0]
            root_cause = cause_text
            cause_support = [cause_evidence.id]
            confidence = ConfidenceBand.MEDIUM
            causal_chain[1] = {
                "step": "failure_mechanism",
                "claim": cause_text,
                "evidence_ids": [cause_evidence.id],
                "status": "supported",
            }
        elif any(
            word in str(state.signal.get("summary", "")).lower()
            for word in ("delayed", "delay", "stale", "freshness")
        ):
            fallback = next(
                (
                    (evidence, row)
                    for evidence, row in all_rows
                    if evidence.tool in {
                        "check_data_freshness",
                        "inspect_data_quality",
                        "get_service_metrics",
                        "get_service_health",
                    }
                    and self._row_has_freshness_problem(row)
                ),
                None,
            )
            if fallback:
                evidence, row = fallback
                root_cause = "Analytics ingestion or freshness is delayed and stale observations remain incomplete."
                cause_support = [evidence.id]
                confidence = ConfidenceBand.MEDIUM
                causal_chain[1] = {
                    "step": "failure_mechanism",
                    "claim": "Retrieved ingestion or freshness telemetry indicates delayed or stale analytics.",
                    "evidence_ids": [evidence.id],
                    "status": "supported",
                }
        elif all_rows:
            # Evaluate specific mechanism observations before aggregate symptoms.
            prioritized = sorted(all_rows, key=lambda pair: 0 if pair[0].tool == "read_application_logs" else 1)
            for evidence, row in prioritized:
                tool = evidence.tool
                if tool == "read_application_logs":
                    text = " ".join(
                        str(value)
                        for key, value in row.items()
                        if key in {"message", "log_message", "description", "error"}
                    ).lower()
                    attributes = row.get("attributes") or {}
                    if (("filter" in text and "excluded" in text)
                            and isinstance(attributes, dict)
                            and type(attributes.get("excluded_records")) is int
                            and attributes["excluded_records"] > 0
                            and any(obs.tool in {"reconcile_records","get_record_counts"}
                                and type(r.get('missing')) is int and r['missing']>=attributes['excluded_records']
                                for obs,r in all_rows)):
                        root_cause = "A transformation filter excluded eligible records from analytics processing."
                        cause_support = [evidence.id]
                        confidence = ConfidenceBand.MEDIUM
                        causal_chain[1] = {
                            "step": "failure_mechanism",
                            "claim": "Retrieved application telemetry reports a transformation filter excluding eligible records.",
                            "evidence_ids": [evidence.id],
                            "status": "supported",
                        }
                        break
                if tool in {"inspect_database_schema", "compare_schema_versions"}:
                    text = " ".join(str(value) for value in row.values()).lower()
                    if ("schema" in text or "field" in text) and (
                        "absent" in text or "mismatch" in text or "validation" in text
                    ):
                        root_cause = "A schema mismatch or field-validation change prevented transformation processing."
                        cause_support = [evidence.id]
                        confidence = ConfidenceBand.MEDIUM
                        causal_chain[1] = {
                            "step": "failure_mechanism",
                            "claim": "Retrieved schema telemetry reports an incompatible field or validation change.",
                            "evidence_ids": [evidence.id],
                            "status": "supported",
                        }
                        break
                if tool in {"reconcile_records", "get_record_counts"}:
                    duplicate_count = row.get("duplicates", row.get("duplicate_count"))
                    missing_count = row.get("missing", row.get("missing_count"))
                    if logs_unavailable:
                        # A count mismatch proves a symptom, not the causal mechanism.
                        # With required transformation evidence unavailable, abstain.
                        continue
                    if isinstance(duplicate_count, int) and duplicate_count > 0:
                        root_cause = "Duplicate shipment records are present in analytics processing."
                        cause_support = [evidence.id]
                        confidence = ConfidenceBand.MEDIUM
                        causal_chain[1] = {
                            "step": "failure_mechanism",
                            "claim": "Retrieved reconciliation telemetry identifies duplicate record identities.",
                            "evidence_ids": [evidence.id],
                            "status": "supported",
                        }
                        break
                    if isinstance(missing_count, int) and missing_count > 0:
                        root_cause = "Missing shipment records are absent from analytics processing."
                        cause_support = [evidence.id]
                        confidence = ConfidenceBand.MEDIUM
                        causal_chain[1] = {
                            "step": "failure_mechanism",
                            "claim": "Retrieved reconciliation telemetry identifies missing record identities.",
                            "evidence_ids": [evidence.id],
                            "status": "supported",
                        }
                        break
                    # Reconciliation alone establishes a symptom without a mechanism.
                    continue
                if (
                    tool in {"check_data_freshness", "inspect_data_quality", "get_service_metrics"}
                    and self._row_has_freshness_problem(row)
                ):
                    root_cause = "Analytics ingestion or freshness is delayed and stale observations remain incomplete."
                    cause_support = [evidence.id]
                    confidence = ConfidenceBand.MEDIUM
                    causal_chain[1] = {
                        "step": "failure_mechanism",
                        "claim": "Freshness telemetry indicates delayed ingestion or stale analytics.",
                        "evidence_ids": [evidence.id],
                        "status": "supported",
                    }
                    break
                if tool == "inspect_data_quality":
                    issues = " ".join(str(issue) for issue in row.get("issues", [])).lower()
                    completeness = row.get("completeness_ratio")
                    if "null" in issues or (
                        isinstance(completeness, (int, float))
                        and completeness < 1
                        and "null" in str(row).lower()
                    ):
                        root_cause = "A null value in required shipment fields is preventing complete analytics processing."
                        cause_support = [evidence.id]
                        confidence = ConfidenceBand.MEDIUM
                        causal_chain[1] = {
                            "step": "failure_mechanism",
                            "claim": "Retrieved data-quality telemetry identifies a null-value completeness issue.",
                            "evidence_ids": [evidence.id],
                            "status": "supported",
                        }
                        break
                if tool in {"get_pipeline_status", "get_pipeline_errors", "get_pipeline_runs"}:
                    status = str(row.get("status", "")).lower()
                    if status in {"failed", "error", "stalled"}:
                        root_cause = f"The analytics pipeline is in {status} state."
                        cause_support = [evidence.id]
                        confidence = ConfidenceBand.MEDIUM
                        causal_chain[1] = {
                            "step": "failure_mechanism",
                            "claim": f"The pipeline run or status is {status}.",
                            "evidence_ids": [evidence.id],
                            "status": "supported",
                        }
                        break
                if (
                    tool in {"get_service_health", "get_service_metrics", "get_error_rates"}
                    and self._row_has_service_degradation(row)
                    and any(
                        word in str(state.signal.get("domain", "")).lower()
                        + " "
                        + str(state.signal.get("summary", "")).lower()
                        for word in ("availability", "dependency", "error", "health")
                    )
                ):
                    root_cause = "A service dependency or availability degradation is affecting the platform."
                    cause_support = [evidence.id]
                    confidence = ConfidenceBand.MEDIUM
                    causal_chain[1] = {
                        "step": "failure_mechanism",
                        "claim": "Retrieved service telemetry reports degraded availability or an elevated error rate.",
                        "evidence_ids": [evidence.id],
                        "status": "supported",
                    }
                    break
        # Require a matching service observation before interpreting a log or an edge.
        for metric, datum in all_rows:
            if metric.tool not in {"get_service_health","get_service_metrics","get_error_rates"} or not self._row_has_service_degradation(datum):
                continue
            service = datum.get("service") or datum.get("id")
            if not service or relevant_domain not in {"availability","service_health","dependency","latency"}:
                continue
            for obs, observation in all_rows:
                if obs.tool == "read_application_logs" and observation.get("service")==service and (
                    isinstance(observation.get("attributes"),dict) and observation["attributes"].get("status_code")==429 or str(observation.get("message","")).startswith("HTTP 429 ")):
                    root_cause="HTTP 429 rate limiting coincides with elevated errors on the same service."
                elif obs.tool=="get_service_dependencies" and observation.get("target")==service:
                    root_cause=f"The service dependency {service} reports degraded availability on a retrieved dependency edge."
                else:
                    continue
                cause_support=[metric.id,obs.id]
                confidence=ConfidenceBand.MEDIUM
                causal_chain[1]={"step":"failure_mechanism","claim":root_cause,"evidence_ids":cause_support.copy(),"status":"supported"}
                break
        if corroborating:
            evidence = corroborating[-1]
            if evidence.id not in cause_support:
                cause_support.append(evidence.id)
            causal_chain[-1] = {
                "step": "observed_signal",
                "claim": f"Retrieved {evidence.tool.replace('_', ' ')} telemetry provides an observation relevant to the reported signal.",
                "evidence_ids": [evidence.id],
                "status": "supported",
            }
        if cause_support:
            cause_support.extend(
                evidence.id for evidence, row in all_rows
                if evidence.tool in {"reconcile_records", "get_record_counts"}
                and self._row_has_reconciliation_problem(row)
                and evidence.id not in cause_support
            )
        component = next(
            (
                (evidence, row)
                for evidence, row in all_rows
                if str(row.get("service", row.get("service_name", ""))).lower()
                == str(state.signal.get("service", "")).lower()
            ),
            None,
        )
        if component:
            evidence, row = component
            causal_chain[2] = {
                "step": "affected_component",
                "claim": f"Retrieved telemetry identifies {row.get('service', row.get('service_name'))} as an observed component.",
                "evidence_ids": [evidence.id],
                "status": "supported",
            }
        return {
            "root_cause": root_cause,
            "confidence_band": confidence.value,
            "supporting_evidence_ids": cause_support,
            "contradicting_evidence_ids": [],
            "affected_services": [state.signal["service"]] if component else [],
            "missing_information": [
                "Local diagnostic mode uses deterministic rules and does not call a language model."
            ]
            + (
                []
                if explicit_causes
                else ["Retrieved observations did not expose an explicit failure mechanism."]
            ),
            "causal_chain": causal_chain,
        }

    def _rows_for_tools(
        self, state: InvestigationState, tool_names: set[str]
    ) -> list[tuple[EvidenceRecord, dict[str, Any]]]:
        result: list[tuple[EvidenceRecord, dict[str, Any]]] = []
        for evidence in state.evidence:
            if evidence.tool not in tool_names:
                continue
            raw = evidence.raw
            rows: list[Any]
            if isinstance(raw, dict) and isinstance(raw.get("items"), list):
                rows = raw["items"]
            elif isinstance(raw, list):
                rows = raw
            elif isinstance(raw, dict):
                rows = [raw]
            else:
                rows = []
            for row in rows:
                if isinstance(row, dict):
                    result.append((evidence, row))
        return result

    @staticmethod
    def _row_has_reconciliation_problem(row: dict[str, Any]) -> bool:
        if row.get("match") is False:
            return True
        for key in ("missing", "missing_count", "duplicates", "duplicate_count", "difference"):
            value = row.get(key)
            if isinstance(value, (int, float)) and value != 0:
                return True
        return False

    @staticmethod
    def _row_has_freshness_problem(row: dict[str, Any]) -> bool:
        status = str(row.get("freshness_status", row.get("status", ""))).lower()
        if status in {"stale", "delayed"}:
            return True
        freshness = row.get("freshness_seconds", row.get("data_freshness_seconds"))
        return isinstance(freshness, (int, float)) and freshness > 900

    @staticmethod
    def _row_has_service_degradation(row: dict[str, Any]) -> bool:
        if str(row.get("status", "")).lower() in {"degraded", "failed", "unhealthy", "down", "offline", "unavailable"}:
            return True
        error_rate = row.get("error_rate")
        return isinstance(error_rate, (int, float)) and error_rate >= 0.05

    async def _emit(
        self,
        state: InvestigationState,
        kind: str,
        message: str,
        evidence_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        event = InvestigationEvent(
            stage=state.stage,
            kind=kind,
            message=message[:1000],
            evidence_id=evidence_id,
            data=data or {},
        )
        state.events.append(event)
        if self.event_callback:
            try:
                result = self.event_callback(event)
                if inspect.isawaitable(result):
                    await result
            except Exception:  # noqa: BLE001 - event delivery must not change a diagnosis
                state.service_context["event_delivery_failures"] = (
                    state.service_context.get("event_delivery_failures", 0) + 1
                )

    async def _is_cancelled(self, state: InvestigationState) -> bool:
        if self._cancel_event is not None and self._cancel_event.is_set():
            state.status = "cancelled"
            state.stop_reason = "operator_cancelled"
            await self._emit(state, "cancelled", "Investigation was cancelled.")
            return True
        return False

    async def _await_with_control(self, awaitable: Awaitable[Any], timeout: float) -> Any:
        """Await a call with a deadline and responsive operator cancellation."""
        task = asyncio.ensure_future(awaitable)
        cancel_event = self._cancel_event
        timeout = max(0.0, timeout)
        if cancel_event is None:
            return await asyncio.wait_for(task, timeout=timeout)
        cancel_task = asyncio.create_task(cancel_event.wait())
        try:
            done, _ = await asyncio.wait(
                {task, cancel_task},
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if cancel_task in done and cancel_event.is_set():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                raise OperatorCancelled
            if task in done:
                return task.result()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            raise TimeoutError
        finally:
            cancel_task.cancel()
            try:
                await cancel_task
            except asyncio.CancelledError:
                pass

    def _set_provider_mode(self, state: InvestigationState) -> None:
        mode = getattr(self.provider, "mode", "live_ai")
        if str(mode) in {
            RuntimeMode.LOCAL_DIAGNOSTIC.value,
            RuntimeMode.LIVE_AI.value,
            RuntimeMode.HYBRID.value,
            RuntimeMode.PROVIDER_UNAVAILABLE.value,
        }:
            state.mode = RuntimeMode(str(mode))
        else:
            state.mode = RuntimeMode.LIVE_AI
        if state.mode == RuntimeMode.PROVIDER_UNAVAILABLE:
            state.status = "provider_unavailable"

    @property
    def _active_state(self) -> InvestigationState:
        # Bound during run immediately before any provider call.
        return self.__active_state

    def _time_remaining(self, state: InvestigationState) -> float:
        return max(0.0, state.budget.max_duration_seconds - (time.monotonic() - self._started))

    def _provider_schema(self, spec: Any) -> dict[str, Any]:
        method = getattr(spec, "provider_schema", None)
        if callable(method):
            schema = method()
            return schema if isinstance(schema, dict) else self._to_dict(schema)
        return {
            "name": self._spec_name(spec),
            "description": str(self._get(spec, "description", "")),
            "input_schema": self._input_schema(spec),
        }

    def _input_schema(self, spec: Any) -> dict[str, Any]:
        model = self._get(spec, "input_model")
        if model is not None and callable(getattr(model, "model_json_schema", None)):
            return model.model_json_schema()
        return {"type": "object", "properties": {}, "additionalProperties": False}

    def _validate_arguments(self, spec: Any, arguments: dict[str, Any]) -> dict[str, Any] | None:
        model = self._get(spec, "input_model")
        if model is None:
            return None
        try:
            parsed = model.model_validate(arguments)
            return parsed.model_dump(mode="json", exclude_unset=True)
        except (ValidationError, AttributeError, TypeError):
            return None

    def _initial_arguments(self, spec: Any, service: str) -> dict[str, Any] | None:
        model = self._get(spec, "input_model")
        fields = getattr(model, "model_fields", {}) if model is not None else {}
        arguments: dict[str, Any] = {}
        for name in ("service", "service_name", "service_id"):
            if name in fields:
                arguments[name] = service
                break
        return self._validate_arguments(spec, arguments)

    def _spec_timeout(self, name: str) -> float:
        specs = self.registry.available_tools()
        spec = next((item for item in specs if self._spec_name(item) == name), None)
        if spec is None:
            return 4.0
        try:
            return max(0.05, float(self._get(spec, "timeout_seconds", 4.0)))
        except (TypeError, ValueError):
            return 4.0

    def _normalise_hypothesis(self, value: Any) -> Hypothesis:
        data = self._to_dict(value)
        if "description" not in data and "claim" in data:
            data["description"] = data.pop("claim")
        if "explanation" not in data and "decision_explanation" in data:
            data["explanation"] = data.pop("decision_explanation")
        if "id" not in data:
            data["id"] = f"hyp-{uuid.uuid4().hex[:10]}"
        raw_status = str(data.get("status", "proposed")).lower().replace(" ", "_")
        data["status"] = (
            raw_status if raw_status in HypothesisStatus._value2member_map_ else "proposed"
        )
        return Hypothesis.model_validate(data)

    def _normalise_evidence(self, value: Any, tool_name: str) -> EvidenceRecord:
        data = self._to_dict(value)
        if "tool" not in data:
            data["tool"] = tool_name
        if "kind" not in data:
            data["kind"] = tool_name
        if "retrieved_at" not in data:
            raise ValueError("Evidence has no retrieval timestamp")
        return EvidenceRecord.model_validate(data)

    def _normalise_diagnosis(self, value: dict[str, Any], state: InvestigationState) -> Diagnosis:
        data = dict(value)
        data.setdefault("symptom", state.signal.get("summary", ""))
        raw_band = (
            str(data.get("confidence_band", "insufficient_evidence")).lower().replace(" ", "_")
        )
        if raw_band not in ConfidenceBand._value2member_map_:
            raw_band = "insufficient_evidence"
        data["confidence_band"] = raw_band
        known = {evidence.id for evidence in state.evidence}
        supporting = data.get("supporting_evidence_ids", []) or []
        contradicting = data.get("contradicting_evidence_ids", []) or []
        bad_refs = not set(supporting + contradicting) <= known
        aliases = {
            "mechanism": "failure_mechanism",
            "component": "affected_component",
            "impact": "downstream_impact",
            "symptom": "observed_signal",
        }
        required_steps = (
            "initiating_event",
            "failure_mechanism",
            "affected_component",
            "downstream_impact",
            "observed_signal",
        )
        chain_by_step: dict[str, dict[str, Any]] = {}
        for raw_step in data.get("causal_chain", []) or []:
            if not isinstance(raw_step, dict):
                bad_refs = True
                continue
            step_name = aliases.get(
                str(raw_step.get("step", "")).lower(), str(raw_step.get("step", "")).lower()
            )
            if step_name == "uncertain":
                state.missing_information.append("A causal-chain link remains uncertain.")
                continue
            if step_name not in required_steps:
                state.missing_information.append("An unrecognised causal-chain step was omitted.")
                continue
            evidence_ids = list(raw_step.get("evidence_ids", []) or [])
            if not set(evidence_ids) <= known:
                bad_refs = True
                evidence_ids = [identifier for identifier in evidence_ids if identifier in known]
            status = str(raw_step.get("status", "uncertain")).lower()
            if status == "supported" and not evidence_ids:
                status = "uncertain"
                state.missing_information.append(
                    f"Causal link {step_name} had no supporting evidence."
                )
            chain_by_step[step_name] = {
                "step": step_name,
                "claim": str(raw_step.get("claim", raw_step.get("step", "Unknown")))[:800],
                "evidence_ids": evidence_ids,
                "status": status
                if status in {"supported", "contradicted", "uncertain"}
                else "uncertain",
            }
        causal_chain = []
        for step_name in required_steps:
            item = chain_by_step.get(step_name)
            if item is None:
                item = {
                    "step": step_name,
                    "claim": "Unknown from currently retrieved evidence.",
                    "evidence_ids": [],
                    "status": "uncertain",
                }
            causal_chain.append(item)
        if (
            any(item["status"] == "uncertain" for item in causal_chain)
            and data["confidence_band"] == "high"
        ):
            data["confidence_band"] = "medium"
        if bad_refs:
            state.missing_information.append(
                "A diagnosis citation did not resolve to evidence retrieved in this investigation."
            )
            supporting = [item for item in supporting if item in known]
            contradicting = [item for item in contradicting if item in known]
            for step in causal_chain:
                if not set(step["evidence_ids"]) <= known:
                    step["evidence_ids"] = [
                        identifier for identifier in step["evidence_ids"] if identifier in known
                    ]
                    step["status"] = "uncertain"
            data["confidence_band"] = "insufficient_evidence"
        if str(data.get("root_cause", "")).strip() and not supporting:
            data["confidence_band"] = "insufficient_evidence"
            data["root_cause"] = "Insufficient evidence to establish a root cause."
            data["missing_information"] = list(data.get("missing_information", [])) + [
                "No retrieved evidence supported the proposed root cause."
            ]
        data["supporting_evidence_ids"] = supporting
        data["contradicting_evidence_ids"] = contradicting
        data["causal_chain"] = causal_chain
        data["missing_information"] = list(
            dict.fromkeys(
                state.missing_information
                + [str(x)[:500] for x in data.get("missing_information", [])]
            )
        )
        return Diagnosis.model_validate(data)

    def _safe_summary(self, data: Any) -> dict[str, Any]:
        raw = self._to_dict(data)
        keys = ("id", "name", "service", "status", "availability", "latency_ms", "error_rate")
        return {key: raw[key] for key in keys if key in raw}

    def _extract_items(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        items = data.get("items")
        if isinstance(items, list):
            return [self._to_dict(item) for item in items if isinstance(self._to_dict(item), dict)]
        if data:
            return [data]
        return []

    @staticmethod
    def _safe_error(value: Any) -> str:
        return str(value)[:300] if value is not None else "tool_error"

    @staticmethod
    def _fingerprint(name: str, arguments: dict[str, Any]) -> str:
        encoded = json.dumps({"tool": name, "arguments": arguments}, sort_keys=True, default=str)
        return hashlib.sha256(encoded.encode()).hexdigest()

    @staticmethod
    def _spec_name(spec: Any) -> str:
        return str(InvestigationEngine._get(spec, "name", ""))

    @staticmethod
    def _get(value: Any, key: str, default: Any = None) -> Any:
        if isinstance(value, dict):
            return value.get(key, default)
        return getattr(value, key, default)

    @staticmethod
    def _to_dict(value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        if callable(getattr(value, "model_dump", None)):
            result = value.model_dump(mode="json")
            return result if isinstance(result, dict) else {}
        if hasattr(value, "__dict__"):
            return dict(vars(value))
        return {}
