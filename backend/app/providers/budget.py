"""Conservative reservations for model requests and optional configured prices."""

from __future__ import annotations

import json
from typing import Any

from app.providers.base import encode_context


def reserve_model_request(budget: dict[str, Any], context: Any) -> None:
    """Reserve up to three attempts before a request; usage is tracked separately.

    UTF-8 bytes overestimate typical input token counts. The allowance covers
    instructions and provider framing. Prices must be explicitly supplied.
    """
    if isinstance(context, tuple):
        # Tool declarations can be sent outside the bounded prompt.
        size = sum(
            len(encode_context(part).encode("utf-8")) if index == 0
            else len(json.dumps(part, default=str).encode("utf-8"))
            for index, part in enumerate(context)
        )
    else:
        size = len(encode_context(context).encode("utf-8"))
    input_tokens = size + 8192
    output_tokens = int(budget.get("max_model_output_tokens", 4096))
    attempts = int(budget.get("provider_retry_count", 2)) + 1
    request_reservation = attempts
    if (
        budget.get("reserved_provider_requests", 0) + request_reservation
        > budget.get("max_provider_requests", 20)
    ):
        raise ValueError("Provider request reservation exceeds the configured budget")
    input_reservation = attempts * input_tokens
    if (
        budget.get("reserved_model_input_tokens", 0) + input_reservation
        > budget.get("max_model_input_tokens", 500_000)
    ):
        raise ValueError("Model input-token reservation exceeds the configured budget")
    tokens = attempts * (input_tokens + output_tokens)
    if budget.get("reserved_model_tokens", 0) + tokens > budget.get("max_model_tokens", 1_000_000):
        raise ValueError("Model token reservation exceeds the configured budget")
    cost = 0.0
    ceiling = budget.get("max_model_cost_usd")
    if ceiling is not None:
        input_price = budget.get("model_input_usd_per_million")
        output_price = budget.get("model_output_usd_per_million")
        if input_price is None or output_price is None:
            raise ValueError("A cost ceiling requires explicit input and output prices")
        cost = attempts * (input_tokens * input_price + output_tokens * output_price) / 1_000_000
        if (budget.get("reserved_model_cost_usd") or 0) + cost > ceiling:
            raise ValueError("Model cost reservation exceeds the configured budget")
    budget["reserved_model_tokens"] = budget.get("reserved_model_tokens", 0) + tokens
    budget["reserved_provider_requests"] = (
        budget.get("reserved_provider_requests", 0) + request_reservation
    )
    budget["reserved_model_input_tokens"] = (
        budget.get("reserved_model_input_tokens", 0) + input_reservation
    )
    if ceiling is not None:
        budget["reserved_model_cost_usd"] = (budget.get("reserved_model_cost_usd") or 0) + cost
