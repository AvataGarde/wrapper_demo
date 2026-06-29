#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.providers import dedupe_providers
from src.collection.runner import manifest_path, write_manifest
from src.collection.validation import validate_response
from src.config import git_commit, minimum_web_sources
from src.cost_estimation import average_provider_costs_from_paths, load_cost_profile
from src.storage import list_runs, load, next_attempt_no
from src.wrapper import PROVIDERS


DEFAULT_RESCUE_ERRORS = {
    "provider_error",
    "empty_answer",
    "empty_searched_sources",
    "empty_cited_sources",
    "empty_gemini_grounding",
    "low_source_count",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plan a targeted rescue batch for low-source or partial historical runs"
    )
    parser.add_argument("--date", required=True)
    parser.add_argument("--provider", nargs="+", choices=list(PROVIDERS.keys()))
    parser.add_argument("--batch-name", default=None)
    parser.add_argument("--profile", default="observed_2026_05_27")
    parser.add_argument("--min-sources", type=int, default=None)
    parser.add_argument(
        "--include-error",
        action="append",
        help="Validation error prefix to rescue. Repeatable. Defaults to hard quality errors.",
    )
    parser.add_argument(
        "--include-redirect",
        action="store_true",
        help="Also rescue gemini_unresolved_grounding_redirect cases.",
    )
    parser.add_argument("--write-manifest", action="store_true")
    parser.add_argument("--json-out", type=Path)
    return parser.parse_args()


def error_prefix(error: str) -> str:
    return error.split(":", 1)[0]


def source_count(response) -> int:
    if response.provider == "gemini":
        return max(len(response.searched_sources), len(response.cited_sources))
    return len(response.searched_sources)


def should_rescue(response, rescue_errors: set[str]) -> tuple[bool, list[str]]:
    matched = [error for error in response.validation_errors if error_prefix(error) in rescue_errors]
    return bool(response.error or matched), matched


def build_manifest(batch_name: str, jobs: list[dict[str, Any]]) -> dict[str, Any]:
    counters: dict[tuple[str, str], int] = defaultdict(int)
    starts = {
        (job["prompt_id"], job["provider"]): next_attempt_no(job["prompt_id"], job["provider"])
        for job in jobs
    }
    manifest_jobs = []
    for job in jobs:
        key = (job["prompt_id"], job["provider"])
        attempt_no = starts[key] + counters[key]
        counters[key] += 1
        manifest_jobs.append({
            "prompt": job["prompt"],
            "prompt_id": job["prompt_id"],
            "provider": job["provider"],
            "attempt_no": attempt_no,
            "retrieval_mode": job["retrieval_mode"],
            "status": "pending",
            "path": None,
            "run_id": None,
            "errors": [],
            "rescue_from_path": job["path"],
            "rescue_reasons": job["rescue_reasons"],
        })
    return {
        "batch_name": batch_name,
        "batch_id": batch_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "started_at": None,
        "ended_at": None,
        "git_commit": git_commit(),
        "retrieval_mode": "web_search",
        "repeat": 1,
        "providers": sorted({job["provider"] for job in manifest_jobs}),
        "n_prompts": len({job["prompt_id"] for job in manifest_jobs}),
        "jobs": manifest_jobs,
    }


def main() -> int:
    args = parse_args()
    providers = None
    if args.provider:
        providers, duplicates = dedupe_providers(args.provider)
        if duplicates:
            print(
                "Warning: duplicate providers ignored: " + ", ".join(duplicates),
                file=sys.stderr,
            )
    min_sources = args.min_sources if args.min_sources is not None else minimum_web_sources()
    rescue_errors = set(args.include_error or DEFAULT_RESCUE_ERRORS)
    if args.include_redirect:
        rescue_errors.add("gemini_unresolved_grounding_redirect")

    paths = list_runs(date=args.date)
    jobs = []
    reason_counts = Counter()
    provider_counts = Counter()
    for path in paths:
        response = load(path)
        if providers and response.provider not in providers:
            continue
        validation = validate_response(response, min_web_sources=min_sources)
        response.validation_status = validation.status
        response.validation_errors = validation.errors
        rescue, reasons = should_rescue(response, rescue_errors)
        if not rescue:
            continue
        reason_counts.update(error_prefix(reason) for reason in reasons)
        if response.error and not any(error_prefix(reason) == "provider_error" for reason in reasons):
            reason_counts["provider_error"] += 1
        provider_counts[response.provider] += 1
        jobs.append({
            "path": path,
            "provider": response.provider,
            "prompt_id": response.prompt_id,
            "prompt": {
                "id": response.prompt_id,
                "text": response.prompt_text,
                "framing": response.framing,
            },
            "retrieval_mode": response.retrieval_mode,
            "source_count": source_count(response),
            "rescue_reasons": reasons or ([response.error] if response.error else []),
        })

    avg_costs = average_provider_costs_from_paths(
        paths,
        profile=load_cost_profile(args.profile),
    )
    estimated_cost = sum(avg_costs.get(job["provider"], 0.0) for job in jobs)
    batch_name = args.batch_name or f"rescue-{args.date}-{datetime.now(timezone.utc).strftime('%H%M%SZ')}"
    manifest = build_manifest(batch_name, jobs) if jobs else None
    manifest_file = None
    if manifest and args.write_manifest:
        manifest_file = str(write_manifest(manifest))

    result = {
        "date": args.date,
        "profile": args.profile,
        "cost_basis": "token_rates_from_pricing_yaml_profile_fallback",
        "min_sources": min_sources,
        "rescue_errors": sorted(rescue_errors),
        "jobs": len(jobs),
        "provider_counts": dict(provider_counts),
        "reason_counts": dict(reason_counts),
        "estimated_cost": round(estimated_cost, 6),
        "manifest_path": manifest_file or (str(manifest_path(batch_name)) if manifest else None),
    }

    print("# Rescue Batch Plan")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
