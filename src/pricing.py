from __future__ import annotations

from src.config import load_pricing_config
from src.schema import StandardResponse, Usage


def model_pricing_key(model: str, models: dict) -> str | None:
    if model in models:
        return model
    matches = [
        candidate
        for candidate in models
        if model.startswith(f"{candidate}-") or model.startswith(candidate)
    ]
    return max(matches, key=len) if matches else None


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
    pricing = load_pricing_config()
    models = pricing.get("models", {}) or {}
    key = model_pricing_key(model, models)
    model_pricing = models.get(key) if key else None
    if not model_pricing:
        return None
    input_rate = float(model_pricing.get("input", 0.0))
    output_rate = float(model_pricing.get("output", 0.0))
    return (prompt_tokens / 1_000_000 * input_rate) + (
        completion_tokens / 1_000_000 * output_rate
    )


def apply_pricing(response: StandardResponse) -> StandardResponse:
    if not response.usage:
        return response
    if response.usage.total_cost and response.usage.total_cost > 0:
        return response
    estimated = estimate_cost(
        response.model,
        response.usage.prompt_tokens or 0,
        response.usage.completion_tokens or 0,
    )
    if estimated is None:
        return response
    response.usage = Usage(
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        total_tokens=response.usage.total_tokens,
        total_cost=round(estimated, 6),
    )
    return response
