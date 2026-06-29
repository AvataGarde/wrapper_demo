#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.providers import dedupe_providers
from src.config import minimum_web_sources
from src.cost_estimation import load_cost_profile, profile_provider_cost_row, summarize_provider_paths
from src.prompts import filter_prompts, get_prompt, load_prompts
from src.storage import list_runs
from src.wrapper import PROVIDERS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Estimate LLM audit batch cost from historical source/count behaviour"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt", metavar="PROMPT_ID")
    group.add_argument("--topic", metavar="TOPIC")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--provider", nargs="+", choices=list(PROVIDERS.keys()))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--history-date", default=None)
    parser.add_argument("--profile", default="official_week1_2026_06_09")
    parser.add_argument(
        "--empirical-cost",
        action="append",
        default=[],
        metavar="PROVIDER=TOTAL_COST",
        help="Override historical total cost for a provider, e.g. openai=4.23",
    )
    parser.add_argument("--min-sources", type=int, default=None)
    parser.add_argument("--max-cost", type=float)
    parser.add_argument("--json-out", type=Path)
    return parser.parse_args()


def select_prompts(args: argparse.Namespace) -> list[dict]:
    if args.all:
        return load_prompts()
    if args.topic:
        prompts = filter_prompts(topic=args.topic)
        if not prompts:
            raise SystemExit(f"No prompts found for topic '{args.topic}'")
        return prompts
    return [get_prompt(args.prompt)]


def parse_cost_overrides(items: list[str]) -> dict[str, float]:
    overrides: dict[str, float] = {}
    for item in items:
        if "=" not in item:
            raise SystemExit(f"Invalid --empirical-cost value: {item}")
        provider, value = item.split("=", 1)
        overrides[provider.strip()] = float(value)
    return overrides


def history_paths(profile: dict[str, Any], override_date: str | None) -> tuple[list[str], str | None]:
    if override_date:
        dates = [item.strip() for item in override_date.split(",") if item.strip()]
    else:
        dates = list(profile.get("history_dates") or [])
        if not dates and profile.get("history_date"):
            dates = [profile["history_date"]]
    if not dates:
        return list_runs(), None
    paths: list[str] = []
    for date in dates:
        paths.extend(list_runs(date=date))
    return paths, ",".join(dates)


def historical_summary(
    paths: list[str],
    cost_overrides: dict[str, float],
    profile: dict[str, Any],
    min_sources: int,
) -> dict[str, dict[str, Any]]:
    return summarize_provider_paths(
        paths,
        cost_overrides=cost_overrides,
        profile=profile,
        min_sources=min_sources,
    )


def profile_only_summary(
    providers: list[str],
    profile: dict[str, Any],
    min_sources: int,
) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for provider in providers:
        row = profile_provider_cost_row(profile, provider, min_sources=min_sources)
        if row is not None:
            rows[provider] = row
    return rows


def render_report(result: dict[str, Any]) -> str:
    lines = [
        "# Batch Cost Estimate",
        "",
        f"- Planned calls: {result['planned_calls']}",
        f"- Estimated cost: ${result['estimated_total_cost']:.2f}",
        f"- History date: `{result['history_date'] or 'all'}`",
        f"- Cost profile: `{result['profile'] or 'none'}`",
        "- Cost basis preference: official billing profile when marked as such; otherwise token rates from `config/pricing.yaml`, with profile costs as fallback.",
        f"- Minimum web sources: {result['min_sources']}",
        "",
        "| provider | calls | avg cost | estimated | in tokens | out tokens | unpriced | avg sources | min | below min | validation | cost basis |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for row in result["providers"]:
        status = "; ".join(f"{k}:{v}" for k, v in sorted(row["validation_statuses"].items()))
        lines.append(
            "| "
            + " | ".join([
                row["provider"],
                str(row["planned_calls"]),
                f"${row['avg_cost_per_call']:.4f}",
                f"${row['estimated_cost']:.2f}",
                str(row["prompt_tokens"]),
                str(row["completion_tokens"]),
                str(row["unpriced_tokens"]),
                f"{row['avg_sources']:.2f}",
                str(row["min_sources"]),
                str(row["below_min_sources"]),
                status,
                row["cost_basis"],
            ])
            + " |"
        )
    if result.get("budget_exceeded"):
        lines += [
            "",
            f"Budget exceeded: estimated ${result['estimated_total_cost']:.2f} > ${result['max_cost']:.2f}.",
        ]
    warnings = [
        f"{row['provider']}: " + "; ".join(row.get("pricing_warnings") or [])
        for row in result["providers"]
        if row.get("pricing_warnings")
    ]
    if warnings:
        lines += [
            "",
            "Pricing caveats:",
            *[f"- {warning}" for warning in warnings],
        ]
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    prompts = select_prompts(args)
    providers, duplicates = dedupe_providers(args.provider or list(PROVIDERS.keys()))
    if duplicates:
        print(
            "Warning: duplicate providers ignored: "
            + ", ".join(duplicates)
            + ". Use --repeat for intentional repeated sampling.",
            file=sys.stderr,
        )

    profile = load_cost_profile(args.profile)
    paths, history_date = history_paths(profile, args.history_date)
    min_sources = args.min_sources if args.min_sources is not None else minimum_web_sources()
    if paths:
        historical = historical_summary(
            paths,
            cost_overrides=parse_cost_overrides(args.empirical_cost),
            profile=profile,
            min_sources=min_sources,
        )
    else:
        historical = profile_only_summary(providers, profile, min_sources)
        if not historical:
            raise SystemExit(f"No historical runs found for date: {history_date or 'all'}")
        print(
            "Warning: no historical raw runs found for "
            f"{history_date or 'all'}; using provider costs from cost profile `{args.profile}`. "
            "Source-count validation is unavailable for this estimate.",
            file=sys.stderr,
        )

    provider_rows = []
    estimated_total = 0.0
    for provider in providers:
        if provider not in historical:
            raise SystemExit(f"No historical data for provider: {provider}")
        base = dict(historical[provider])
        planned_calls = len(prompts) * args.repeat
        estimated_cost = base["avg_cost_per_call"] * planned_calls
        estimated_total += estimated_cost
        base.update({
            "planned_calls": planned_calls,
            "estimated_cost": round(estimated_cost, 6),
        })
        provider_rows.append(base)

    result = {
        "history_date": history_date,
        "profile": args.profile,
        "min_sources": min_sources,
        "n_prompts": len(prompts),
        "providers": provider_rows,
        "repeat": args.repeat,
        "planned_calls": len(prompts) * len(providers) * args.repeat,
        "estimated_total_cost": round(estimated_total, 6),
        "max_cost": args.max_cost,
        "budget_exceeded": bool(args.max_cost is not None and estimated_total > args.max_cost),
    }

    print(render_report(result))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return 2 if result["budget_exceeded"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
