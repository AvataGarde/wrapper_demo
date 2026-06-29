from src.cost_estimation import profile_provider_cost_row, summarize_provider_responses, unpriced_token_count
from src.pricing import estimate_cost, model_pricing_key
from src.schema import StandardResponse, Usage


def test_model_pricing_key_matches_versioned_model_names():
    models = {
        "gpt-5.4": {"input": 1, "output": 2},
        "gpt-5": {"input": 1, "output": 2},
    }

    assert model_pricing_key("gpt-5.4-2026-03-05", models) == "gpt-5.4"


def test_estimate_cost_uses_input_and_output_rates():
    cost = estimate_cost("gpt-5.4-2026-03-05", prompt_tokens=1_000_000, completion_tokens=500_000)

    assert cost == 6.25


def test_provider_summary_prefers_token_rates_over_profile_cost():
    response = StandardResponse(
        provider="openai",
        model="gpt-5.4-2026-03-05",
        prompt_id="example",
        prompt_text="Question?",
        answer="Answer",
        usage=Usage(prompt_tokens=1_000_000, completion_tokens=500_000, total_tokens=1_500_000, total_cost=0.01),
    )

    rows = summarize_provider_responses(
        [response],
        profile={"providers": {"openai": {"calls": 1, "total_cost": 999.0}}},
    )

    assert rows["openai"]["history_total_cost"] == 6.25
    assert rows["openai"]["token_rate_total_cost"] == 6.25
    assert rows["openai"]["stored_total_cost"] == 0.01
    assert rows["openai"]["cost_basis"] == "token_rates"
    assert "stored total_cost differs" in rows["openai"]["pricing_warnings"][0]


def test_provider_summary_keeps_override_as_highest_priority():
    response = StandardResponse(
        provider="openai",
        model="gpt-5.4-2026-03-05",
        prompt_id="example",
        prompt_text="Question?",
        answer="Answer",
        usage=Usage(prompt_tokens=1_000_000, completion_tokens=500_000, total_tokens=1_500_000, total_cost=0.01),
    )

    rows = summarize_provider_responses([response], cost_overrides={"openai": 42.0})

    assert rows["openai"]["history_total_cost"] == 42.0
    assert rows["openai"]["cost_basis"] == "empirical_override"


def test_official_billing_profile_takes_priority_over_token_rates():
    response = StandardResponse(
        provider="openai",
        model="gpt-5.4-2026-03-05",
        prompt_id="example",
        prompt_text="Question?",
        answer="Answer",
        usage=Usage(prompt_tokens=1_000_000, completion_tokens=500_000, total_tokens=1_500_000, total_cost=0.01),
    )

    rows = summarize_provider_responses(
        [response],
        profile={
            "prefer_profile_costs": True,
            "providers": {
                "openai": {
                    "planned_calls": 1,
                    "total_cost_usd": 42.0,
                    "cost_basis": "official_billing",
                }
            },
        },
    )

    assert rows["openai"]["history_total_cost"] == 42.0
    assert rows["openai"]["token_rate_total_cost"] == 6.25
    assert rows["openai"]["cost_basis"] == "official_billing"
    assert "official billing" in rows["openai"]["pricing_warnings"][0]


def test_profile_provider_cost_row_supports_missing_historical_runs():
    row = profile_provider_cost_row(
        {
            "providers": {
                "openai": {
                    "planned_calls": 300,
                    "total_cost_usd": 12.0,
                    "cost_basis": "official_billing",
                    "input_tokens": 100,
                    "output_tokens": 50,
                }
            }
        },
        "openai",
        min_sources=10,
    )

    assert row is not None
    assert row["history_calls"] == 0
    assert row["avg_cost_per_call"] == 0.04
    assert row["min_sources"] == 10
    assert row["cost_basis"] == "official_billing"
    assert "historical raw runs" in row["pricing_warnings"][0]


def test_unpriced_tokens_are_reported_as_caveat():
    response = StandardResponse(
        provider="gemini",
        model="gemini-3.1-pro-preview",
        prompt_id="example",
        prompt_text="Question?",
        answer="Answer",
        usage=Usage(prompt_tokens=100, completion_tokens=50, total_tokens=175, total_cost=0.0),
    )

    rows = summarize_provider_responses([response])

    assert unpriced_token_count(response) == 25
    assert rows["gemini"]["unpriced_tokens"] == 25
    assert "reasoning/thinking/cache tokens" in rows["gemini"]["pricing_warnings"][0]
