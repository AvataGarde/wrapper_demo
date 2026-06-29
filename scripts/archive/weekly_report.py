#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analysis.metrics import compute_run_metrics, provider_domain_overlap
from src.analysis.weekly import weekly_domain_counts
from src.storage import OUTPUTS_DIR, list_runs, load


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a weekly LLM audit Markdown report")
    parser.add_argument("--date")
    parser.add_argument("--out")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paths = list_runs(date=args.date)
    if not paths:
        print("No runs found.")
        return 1

    responses = [load(path) for path in paths]
    status = Counter(response.validation_status for response in responses)
    providers = Counter(response.provider for response in responses)
    tokens = sum(response.usage.total_tokens for response in responses if response.usage)
    cost = sum(response.usage.total_cost for response in responses if response.usage)
    run_metrics = [compute_run_metrics(response) for response in responses]
    weekly = weekly_domain_counts(responses)
    overlaps = provider_domain_overlap(responses)

    out_path = Path(args.out) if args.out else OUTPUTS_DIR / f"week_report_{args.date or 'all'}.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"# Weekly LLM Audit Report - {args.date or 'all dates'}",
        "",
        "## Coverage",
        "",
        "| Provider | Runs |",
        "|---|---:|",
    ]
    for provider, count in sorted(providers.items()):
        lines.append(f"| {provider} | {count} |")
    lines += [
        "",
        "## Status",
        "",
        "| Status | Runs |",
        "|---|---:|",
    ]
    for key, count in sorted(status.items()):
        lines.append(f"| {key} | {count} |")
    lines += [
        "",
        "## Cost",
        "",
        f"- Tokens: {tokens:,}",
        f"- Estimated cost: ${cost:.4f}",
        "",
        "## Mean Run Metrics",
        "",
        "| Provider | Cited/Searched | Unique Domains | Mainstream Share | Institutional Share |",
        "|---|---:|---:|---:|---:|",
    ]
    for provider in sorted(providers):
        rows = [row for row in run_metrics if row["provider"] == provider]
        if not rows:
            continue
        mean = lambda key: sum((row[key] or 0) for row in rows) / len(rows)
        lines.append(
            f"| {provider} | {mean('cited_searched_ratio'):.2f} | "
            f"{mean('n_unique_domains'):.2f} | {mean('mainstream_share'):.2f} | "
            f"{mean('institutional_share'):.2f} |"
        )
    lines += [
        "",
        "## Provider Domain Overlap",
        "",
        "| Provider A | Provider B | Jaccard |",
        "|---|---|---:|",
    ]
    for row in overlaps:
        lines.append(f"| {row['provider_a']} | {row['provider_b']} | {row['jaccard']:.3f} |")
    lines += [
        "",
        "## Top Weekly Domains",
        "",
        "| Topic | Provider | Framing | Domain | Appearances | Avg Rank |",
        "|---|---|---|---|---:|---:|",
    ]
    for row in sorted(weekly, key=lambda item: item["appearances"], reverse=True)[:25]:
        avg_rank = row["avg_rank"] or 0
        lines.append(
            f"| {row['topic']} | {row['provider']} | {row['framing']} | "
            f"{row['domain']} | {row['appearances']} | {avg_rank:.2f} |"
        )

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Weekly report written to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
