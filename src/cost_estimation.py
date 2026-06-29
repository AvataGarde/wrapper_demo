from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

import yaml

from src.config import CONFIG_DIR
from src.pricing import estimate_cost
from src.schema import StandardResponse
from src.storage import load

OFFICIAL_PROFILE_BASES = {
    "official_billing",
    "official_dashboard",
    "official_billing_converted",
}


def load_cost_profile(profile_name: str | None) -> dict[str, Any]:
    if not profile_name:
        return {}
    path = CONFIG_DIR / "cost_profiles.yaml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ((data.get("profiles") or {}).get(profile_name) or {})


def source_count(response: StandardResponse) -> int:
    if response.provider == "gemini":
        return max(len(response.searched_sources), len(response.cited_sources))
    return len(response.searched_sources)


def unpriced_token_count(response: StandardResponse) -> int:
    if not response.usage:
        return 0
    accounted = (response.usage.prompt_tokens or 0) + (response.usage.completion_tokens or 0)
    return max((response.usage.total_tokens or 0) - accounted, 0)


def response_token_rate_cost(response: StandardResponse) -> float | None:
    if not response.usage:
        return None
    return estimate_cost(
        response.model,
        response.usage.prompt_tokens or 0,
        response.usage.completion_tokens or 0,
    )


def response_observed_cost(response: StandardResponse) -> tuple[float | None, str]:
    token_rate_cost = response_token_rate_cost(response)
    if token_rate_cost is not None:
        return token_rate_cost, "token_rates"
    if response.usage and response.usage.total_cost and response.usage.total_cost > 0:
        return float(response.usage.total_cost), "stored_usage"
    return None, "missing"


def _profile_provider_cost_details(
    profile: dict[str, Any],
    provider: str,
) -> tuple[float | None, float | None, str, str, dict[str, Any]]:
    payload = (profile.get("providers") or {}).get(provider) or {}
    total = payload.get("total_cost_usd", payload.get("total_cost"))
    calls = int(payload.get("planned_calls") or payload.get("calls") or profile.get("calls_per_provider") or 0)
    cost_basis = str(payload.get("cost_basis") or profile.get("cost_basis") or "profile_fallback")
    currency = str(payload.get("currency") or profile.get("currency") or "USD")
    if total is None:
        return None, None, cost_basis, currency, payload
    total_cost = float(total)
    avg_cost = total_cost / calls if calls else None
    return total_cost, avg_cost, cost_basis, currency, payload


def _profile_provider_cost(profile: dict[str, Any], provider: str) -> tuple[float | None, float | None]:
    total_cost, avg_cost, _basis, _currency, _payload = _profile_provider_cost_details(
        profile,
        provider,
    )
    return total_cost, avg_cost


def summarize_provider_responses(
    responses: Iterable[StandardResponse],
    cost_overrides: dict[str, float] | None = None,
    profile: dict[str, Any] | None = None,
    min_sources: int = 0,
) -> dict[str, dict[str, Any]]:
    cost_overrides = cost_overrides or {}
    profile = profile or {}
    by_provider: dict[str, list[StandardResponse]] = defaultdict(list)
    for response in responses:
        by_provider[response.provider].append(response)

    rows: dict[str, dict[str, Any]] = {}
    for provider, provider_responses in sorted(by_provider.items()):
        total_prompt = 0
        total_completion = 0
        total_tokens = 0
        unpriced_tokens = 0
        observed_cost = 0.0
        observed_calls = 0
        stored_cost_total = 0.0
        token_rate_cost_total = 0.0
        source_counts: list[int] = []
        cited_counts: list[int] = []
        statuses = Counter()
        models = Counter()
        basis_counts = Counter()

        for response in provider_responses:
            usage = response.usage
            prompt_tokens = usage.prompt_tokens if usage else 0
            completion_tokens = usage.completion_tokens if usage else 0
            total_prompt += prompt_tokens
            total_completion += completion_tokens
            total_tokens += usage.total_tokens if usage else prompt_tokens + completion_tokens
            unpriced_tokens += unpriced_token_count(response)

            cost, basis = response_observed_cost(response)
            if usage and usage.total_cost and usage.total_cost > 0:
                stored_cost_total += float(usage.total_cost)
            token_rate_cost = response_token_rate_cost(response)
            if token_rate_cost is not None:
                token_rate_cost_total += token_rate_cost
            basis_counts[basis] += 1
            if cost is not None:
                observed_cost += cost
                observed_calls += 1

            source_counts.append(source_count(response))
            cited_counts.append(len(response.cited_sources))
            statuses[response.validation_status] += 1
            models[response.model] += 1

        n = len(provider_responses)
        (
            profile_total,
            profile_avg,
            profile_basis,
            profile_currency,
            profile_payload,
        ) = _profile_provider_cost_details(profile, provider)
        profile_preferred = bool(
            profile.get("prefer_profile_costs")
            or profile_basis in OFFICIAL_PROFILE_BASES
        )
        if provider in cost_overrides:
            total_cost = cost_overrides[provider]
            avg_cost = total_cost / n if n else 0.0
            cost_basis = "empirical_override"
        elif profile_preferred and profile_total is not None:
            total_cost = profile_total
            avg_cost = profile_avg or 0.0
            cost_basis = profile_basis
        elif observed_calls:
            avg_observed = observed_cost / observed_calls
            avg_cost = avg_observed
            total_cost = avg_observed * n
            if basis_counts["token_rates"] == observed_calls:
                cost_basis = "token_rates"
            elif basis_counts["token_rates"]:
                cost_basis = "token_rates+stored_usage"
            else:
                cost_basis = "stored_usage"
            if observed_calls < n:
                cost_basis += "_partial"
        elif profile_total is not None:
            total_cost = profile_total
            avg_cost = profile_avg or 0.0
            cost_basis = "profile_fallback"
        else:
            total_cost = 0.0
            avg_cost = 0.0
            cost_basis = "missing_cost"

        warnings: list[str] = []
        if unpriced_tokens:
            warnings.append(
                "total_tokens exceeds prompt+completion; reasoning/thinking/cache tokens may be unpriced"
            )
        if basis_counts["missing"]:
            warnings.append(f"{basis_counts['missing']} calls missing pricing and stored cost")
        if cost_basis == "profile_fallback":
            warnings.append("used cost_profiles.yaml because token-rate/stored usage costs were unavailable")
        if cost_basis in OFFICIAL_PROFILE_BASES:
            warnings.append(
                "used official billing/profile cost; this may include provider request, "
                "web-search, cache, or other charges not represented by response token fields"
            )
        if stored_cost_total > 0 and token_rate_cost_total > 0:
            delta = stored_cost_total - token_rate_cost_total
            if abs(delta) / token_rate_cost_total >= 0.10:
                warnings.append(
                    "stored total_cost differs from token-rate estimate by "
                    f"${delta:.4f}; provider surcharges, thinking/reasoning/cache tokens, "
                    "or historical pricing may explain the gap"
                )

        rows[provider] = {
            "provider": provider,
            "model": models.most_common(1)[0][0] if models else "",
            "history_calls": n,
            "history_total_cost": round(float(total_cost), 6),
            "token_rate_total_cost": round(float(token_rate_cost_total), 6),
            "stored_total_cost": round(float(stored_cost_total), 6),
            "cost_basis": cost_basis,
            "billing_currency": profile_currency if cost_basis in OFFICIAL_PROFILE_BASES else "USD",
            "profile_native_cost": profile_payload.get("total_cost_native"),
            "profile_native_currency": profile_payload.get("native_currency"),
            "profile_billed_requests": profile_payload.get("billed_requests"),
            "profile_planned_calls": profile_payload.get("planned_calls"),
            "avg_cost_per_call": round(float(avg_cost), 6) if n else 0.0,
            "total_tokens": total_tokens,
            "prompt_tokens": total_prompt,
            "completion_tokens": total_completion,
            "unpriced_tokens": unpriced_tokens,
            "avg_sources": round(sum(source_counts) / n, 3) if n else 0.0,
            "min_sources": min(source_counts) if source_counts else 0,
            "below_min_sources": sum(count < min_sources for count in source_counts),
            "avg_cited": round(sum(cited_counts) / n, 3) if n else 0.0,
            "validation_statuses": dict(statuses),
            "pricing_warnings": warnings,
        }
    return rows


def summarize_provider_paths(
    paths: Iterable[str | Path],
    cost_overrides: dict[str, float] | None = None,
    profile: dict[str, Any] | None = None,
    min_sources: int = 0,
) -> dict[str, dict[str, Any]]:
    return summarize_provider_responses(
        [load(str(path)) for path in paths],
        cost_overrides=cost_overrides,
        profile=profile,
        min_sources=min_sources,
    )


def profile_provider_cost_row(
    profile: dict[str, Any],
    provider: str,
    *,
    min_sources: int = 0,
) -> dict[str, Any] | None:
    (
        profile_total,
        profile_avg,
        profile_basis,
        profile_currency,
        profile_payload,
    ) = _profile_provider_cost_details(profile, provider)
    if profile_total is None or profile_avg is None:
        return None
    warnings = [
        "used cost profile because historical raw runs were unavailable",
    ]
    if profile_basis in OFFICIAL_PROFILE_BASES:
        warnings.append(
            "used official billing/profile cost; this may include provider request, "
            "web-search, cache, or other charges not represented by response token fields"
        )
    return {
        "provider": provider,
        "model": str(profile_payload.get("model") or ""),
        "history_calls": 0,
        "history_total_cost": round(float(profile_total), 6),
        "token_rate_total_cost": 0.0,
        "stored_total_cost": 0.0,
        "cost_basis": profile_basis,
        "billing_currency": profile_currency if profile_basis in OFFICIAL_PROFILE_BASES else "USD",
        "profile_native_cost": profile_payload.get("total_cost_native"),
        "profile_native_currency": profile_payload.get("native_currency"),
        "profile_billed_requests": profile_payload.get("billed_requests"),
        "profile_planned_calls": profile_payload.get("planned_calls"),
        "avg_cost_per_call": round(float(profile_avg), 6),
        "total_tokens": int(profile_payload.get("tokens") or 0),
        "prompt_tokens": int(profile_payload.get("input_tokens") or 0),
        "completion_tokens": int(profile_payload.get("output_tokens") or 0),
        "unpriced_tokens": 0,
        "avg_sources": 0.0,
        "min_sources": min_sources,
        "below_min_sources": 0,
        "avg_cited": 0.0,
        "validation_statuses": {},
        "pricing_warnings": warnings,
    }


def average_provider_costs_from_paths(
    paths: Iterable[str | Path],
    profile: dict[str, Any] | None = None,
) -> dict[str, float]:
    profile = profile or {}
    rows = summarize_provider_paths(paths, profile=profile)
    costs = {
        provider: float(row.get("avg_cost_per_call") or 0.0)
        for provider, row in rows.items()
    }
    for provider in (profile.get("providers") or {}):
        if provider not in costs:
            _, profile_avg = _profile_provider_cost(profile, provider)
            if profile_avg is not None:
                costs[provider] = profile_avg
    return costs
