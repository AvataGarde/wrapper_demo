#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.panel import select_stability_panel
from src.collection.providers import dedupe_providers
from src.collection.runner import manifest_path, write_manifest
from src.config import git_commit
from src.cost_estimation import average_provider_costs_from_paths, load_cost_profile
from src.prompts import load_prompts
from src.storage import list_runs, next_attempt_no
from src.wrapper import PROVIDERS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plan a stratified prompt panel for within-provider stability repeats"
    )
    parser.add_argument("--panel-size", type=int, default=15)
    parser.add_argument("--extra-repeat", type=int, default=2)
    parser.add_argument("--provider", nargs="+", choices=list(PROVIDERS.keys()))
    parser.add_argument("--seed", type=int, default=20260527)
    parser.add_argument("--profile", default="official_week1_2026_06_09")
    parser.add_argument("--batch-name")
    parser.add_argument("--csv-out", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--write-manifest", action="store_true")
    return parser.parse_args()


def panel_rows(prompts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "prompt_id": prompt["id"],
            "topic": prompt.get("topic"),
            "framing": prompt.get("framing"),
            "text": prompt.get("text"),
        }
        for prompt in prompts
    ]


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["prompt_id", "topic", "framing", "text"])
        writer.writeheader()
        writer.writerows(rows)


def build_manifest(
    batch_name: str,
    prompts: list[dict[str, Any]],
    providers: list[str],
    extra_repeat: int,
) -> dict[str, Any]:
    counters: dict[tuple[str, str], int] = defaultdict(int)
    starts = {
        (prompt["id"], provider): next_attempt_no(prompt["id"], provider)
        for prompt in prompts
        for provider in providers
    }
    jobs: list[dict[str, Any]] = []
    for _ in range(extra_repeat):
        for prompt in prompts:
            for provider in providers:
                key = (prompt["id"], provider)
                attempt_no = starts[key] + counters[key]
                counters[key] += 1
                jobs.append({
                    "prompt": prompt,
                    "prompt_id": prompt["id"],
                    "provider": provider,
                    "attempt_no": attempt_no,
                    "retrieval_mode": "web_search",
                    "status": "pending",
                    "path": None,
                    "run_id": None,
                    "errors": [],
                    "stability_panel": True,
                })
    return {
        "batch_name": batch_name,
        "batch_id": batch_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "started_at": None,
        "ended_at": None,
        "git_commit": git_commit(),
        "retrieval_mode": "web_search",
        "repeat": extra_repeat,
        "providers": providers,
        "n_prompts": len(prompts),
        "panel_size": len(prompts),
        "jobs": jobs,
    }


def render_report(result: dict[str, Any]) -> str:
    lines = [
        "# Stability Panel Plan",
        "",
        f"- Panel prompts: {result['panel_size']}",
        f"- Extra repeat per prompt/provider: {result['extra_repeat']}",
        f"- Planned calls: {result['planned_calls']}",
        f"- Estimated cost: ${result['estimated_cost']:.2f}",
        f"- Cost basis: official billing profile when available; token rates/profile fallback otherwise",
        "",
        "## Framing Balance",
    ]
    for framing, count in sorted(result["framing_counts"].items()):
        lines.append(f"- {framing}: {count}")
    lines += [
        "",
        "## Selected Prompts",
        "| prompt_id | topic | framing |",
        "| --- | --- | --- |",
    ]
    for row in result["panel"]:
        lines.append(f"| {row['prompt_id']} | {row['topic']} | {row['framing']} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    providers, duplicates = dedupe_providers(args.provider or list(PROVIDERS.keys()))
    if duplicates:
        print(
            "Warning: duplicate providers ignored: " + ", ".join(duplicates),
            file=sys.stderr,
        )
    prompts = select_stability_panel(load_prompts(), panel_size=args.panel_size, seed=args.seed)
    rows = panel_rows(prompts)
    profile = load_cost_profile(args.profile)
    history_dates = list(profile.get("history_dates") or [])
    if not history_dates and profile.get("history_date"):
        history_dates = [profile["history_date"]]
    paths = []
    if history_dates:
        for history_date in history_dates:
            paths.extend(list_runs(date=history_date))
    else:
        paths = list_runs()
    avg_costs = average_provider_costs_from_paths(
        paths,
        profile=profile,
    )
    estimated_cost = sum(avg_costs.get(provider, 0.0) for provider in providers) * len(prompts) * args.extra_repeat
    batch_name = args.batch_name or f"stability-panel-{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%SZ')}"
    manifest_file = None
    if args.write_manifest:
        manifest_file = str(write_manifest(build_manifest(
            batch_name=batch_name,
            prompts=prompts,
            providers=providers,
            extra_repeat=args.extra_repeat,
        )))
    elif prompts:
        manifest_file = str(manifest_path(batch_name))

    result = {
        "profile": args.profile,
        "cost_basis": "official_billing_profile_token_rates_fallback",
        "seed": args.seed,
        "panel_size": len(prompts),
        "extra_repeat": args.extra_repeat,
        "providers": providers,
        "planned_calls": len(prompts) * len(providers) * args.extra_repeat,
        "estimated_cost": round(estimated_cost, 6),
        "topic_counts": dict(Counter(row["topic"] for row in rows)),
        "framing_counts": dict(Counter(row["framing"] for row in rows)),
        "manifest_path": manifest_file,
        "panel": rows,
    }
    if args.csv_out:
        write_csv(rows, args.csv_out)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(render_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
