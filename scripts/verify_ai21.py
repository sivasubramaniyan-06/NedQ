"""Bounded, opt-in provider checks. No runtime DB, private telemetry or response bodies."""

import argparse
import asyncio
import json
import logging
from contextlib import ExitStack
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from time import perf_counter
from unittest.mock import patch

import httpx
from app.agent.engine import InvestigationEngine
from app.agent.state import AgentBudget
from app.approval.planner import plan_options
from app.config import settings
from app.connectors.reference import ReferenceConnector
from app.intelligence.workflow import evidence_review, independent_critic, initial_state
from app.providers.factory import get_provider
from app.runtime import RegisteredTools, _complete_record, _initial


async def synthetic_read(self, path, params=None):
    del self, params
    payload = {
        "/api/v1/services": {
            "items": [{"service": "analytics-pipeline", "status": "healthy"}]
        },
        "/api/v1/logs": {
            "items": [
                {
                    "service": "analytics-pipeline",
                    "message": "Transformation filter excluded eligible records in the current batch",
                    "attributes": {"excluded_records": 4},
                }
            ]
        },
        "/api/v1/shipments/reconciliation": {
            "source_count": 100,
            "analytics_count": 96,
            "match": False,
            "missing": 4,
            "difference": 4,
            "duplicates": 0,
            "eligibility": "all shipments",
        },
    }[path]
    return {
        "data": payload,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "source": "synthetic://reference" + path,
    }


class SmokeTools(RegisteredTools):
    def available_tools(self, capabilities=None):
        return [
            s
            for s in super().available_tools(capabilities)
            if s.name
            in {"get_service_health", "read_application_logs", "reconcile_records"}
        ]


def sdk(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def budget():
    return AgentBudget(
        max_tool_calls=min(5, settings.max_tool_calls),
        max_llm_calls=min(9, settings.max_llm_calls),
        max_model_tokens=min(600_000, settings.max_model_tokens),
        max_model_output_tokens=settings.max_model_output_tokens,
        max_model_cost_usd=settings.max_model_cost_usd,
        model_input_usd_per_million=settings.model_input_usd_per_million,
        model_output_usd_per_million=settings.model_output_usd_per_million,
        max_identical_tool_calls=1,
        max_duration_seconds=min(settings.max_investigation_seconds, 90),
    )


class Trace:
    """Record role timing and token deltas, without prompts, output text or HTTP bodies."""

    def __init__(self):
        self.steps = []
        self.http_statuses = []

    def monitor(self, cls):
        original = cls.send

        async def traced_send(client, request, *args, **kwargs):
            try:
                result = await original(client, request, *args, **kwargs)
            except Exception as exc:
                code = "TLS verification failed" if "CERTIFICATE_VERIFY_FAILED" in str(exc) else type(exc).__name__
                self.http_statuses.append(code)
                raise
            self.http_statuses.append(result.status_code)
            return result

        return patch.object(cls, "send", traced_send)

    def wrap(self, provider, method, role=None):
        original = getattr(provider, method)

        async def measured(*args, **kwargs):
            before = provider.usage.model_copy()
            offset, start = len(self.http_statuses), perf_counter()
            step = {"role": role or method}
            self.steps.append(step)
            try:
                result = await original(*args, **kwargs)
                if method == "select_next_action":
                    step["tool"] = (result or {}).get("tool_name")
                elif isinstance(result, list):
                    step["records"] = len(result)
                return result
            except Exception as exc:
                step["error"] = type(exc).__name__
                raise
            finally:
                usage = provider.usage
                step.update(
                    latency_ms=round((perf_counter() - start) * 1000, 2),
                    input_tokens=(usage.input_tokens or 0) - (before.input_tokens or 0),
                    output_tokens=(usage.output_tokens or 0)
                    - (before.output_tokens or 0),
                    responses=usage.requests - before.requests,
                    http=self.http_statuses[offset:],
                    fallback=bool(getattr(provider, "fallback_active", False)),
                )

        setattr(provider, method, measured)


async def investigate(name, trace):
    provider = get_provider(name)
    for method in (
        "generate_hypotheses",
        "select_next_action",
        "evaluate_evidence",
        "generate_diagnosis",
    ):
        trace.wrap(provider, method)
    tools = SmokeTools({"service_health", "application_logs", "record_reconciliation"})
    engine = InvestigationEngine(
        tools, provider, budget=budget(), environment="synthetic_fixture"
    )
    signal = {
        "service": "analytics-pipeline",
        "domain": "reconciliation",
        "summary": "Fewer shipments appear in analytics than in source dispatches. Compare reconciliation and transformation logs.",
    }
    with patch.object(ReferenceConnector, "get", synthetic_read):
        state = await engine.run(signal)
    inv = _initial("evaluation", signal)
    inv["intelligence"] = initial_state("evaluation")
    with patch("app.runtime.save_investigation"):
        _complete_record("evaluation", inv, state, provider)
    result = {
        "status": inv["status"],
        "mode": inv["mode"],
        "fallback": inv["fallback_status"],
        "tools": [item.tool_name for item in state.tool_history],
        "supporting_ids": len(
            (inv.get("diagnosis") or {}).get("supporting_evidence_ids", [])
        ),
        "local_advisories": [o.id for o in plan_options(inv)],
    }
    if inv["status"] in {"completed", "insufficient_evidence"}:
        critic = get_provider(name)
        target = getattr(critic, "gemini", critic)
        if hasattr(target, "_structured"):
            trace.wrap(target, "_structured", "independent_critic")
        with patch("app.intelligence.workflow.get_provider", return_value=critic):
            review = await independent_critic(inv, evidence_review(inv), [])
        result["critic"] = {"mode": review.mode, "status": review.status}
    return result


async def main(live, smoke_only):
    logging.disable(logging.CRITICAL)
    settings.max_model_output_tokens = min(settings.max_model_output_tokens, 2048)
    modes = [
        ("local_diagnostic", None, None),
        ("openai", "openai", bool(settings.openai_api_key)),
        ("ollama", "httpx", None),
        ("gemini", "google-genai", bool(settings.gemini_api_key)),
        ("hybrid", "google-genai", bool(settings.gemini_api_key)),
    ]
    report = {}
    for name, package, key in modes:
        provider = get_provider(name)
        health = provider.health()
        trace = Trace()
        row = report[name] = {
            "sdk": sdk(package) if package else None,
            "credentials": key,
            "configured": health.configured,
            "model": health.model,
            "steps": trace.steps,
        }
        if name != "local_diagnostic" and (
            not live or not health.configured or not row["sdk"]
        ):
            continue

        with ExitStack() as stack:
            stack.enter_context(trace.monitor(httpx.AsyncClient))
            if sdk("httpx2"):
                import httpx2
                stack.enter_context(trace.monitor(httpx2.AsyncClient))
            try:
                if name == "hybrid":
                    row["reachable"] = report["gemini"].get("reachable", False)
                elif name != "local_diagnostic":
                    trace.wrap(provider, "validate_connection")
                    row["reachable"] = (await provider.validate_connection()).reachable
                if not smoke_only and (
                    name == "local_diagnostic" or row.get("reachable")
                ):
                    row["investigation"] = await investigate(name, trace)
            except Exception as exc:  # noqa: BLE001 - report class only, never exception messages
                row["error"] = type(exc).__name__
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use existing configured provider credentials",
    )
    parser.add_argument(
        "--smoke-only", action="store_true", help="Only check provider connectivity"
    )
    options = parser.parse_args()
    asyncio.run(main(options.live, options.smoke_only))
