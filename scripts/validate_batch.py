#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.runner import load_manifest, write_manifest
from src.collection.validation import validate_response
from src.storage import list_runs, load


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate saved LLM audit runs")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--batch-name")
    source.add_argument("--date")
    source.add_argument("--paths", nargs="+")
    parser.add_argument("--provider")
    parser.add_argument("--write-manifest", action="store_true")
    parser.add_argument("--fail-on-partial", action="store_true")
    return parser.parse_args()


def validate_paths(paths: list[str]) -> tuple[Counter, dict[str, Counter]]:
    totals: Counter = Counter()
    by_provider: dict[str, Counter] = defaultdict(Counter)
    for path in paths:
        response = load(path)
        result = validate_response(response)
        totals[result.status] += 1
        by_provider[response.provider][result.status] += 1
        if result.status != "ok":
            print(f"{result.status.upper()} {path}: {'; '.join(result.errors)}")
    return totals, by_provider


def main() -> int:
    args = parse_args()
    manifest = None
    paths: list[str] = []

    if args.batch_name:
        manifest = load_manifest(args.batch_name)
        for job in manifest["jobs"]:
            if job.get("path"):
                paths.append(job["path"])
    elif args.date:
        paths = list_runs(date=args.date, provider=args.provider)
    else:
        paths = [str(Path(path).resolve()) for path in args.paths]

    if not paths and manifest:
        totals = Counter(job.get("status", "pending") for job in manifest["jobs"])
        print(dict(totals))
        return 0 if not args.fail_on_partial or not (totals.get("partial") or totals.get("failed")) else 2

    totals, by_provider = validate_paths(paths)
    print("\nValidation summary")
    print(dict(totals))
    for provider, counts in sorted(by_provider.items()):
        print(provider, dict(counts))

    if manifest and args.write_manifest:
        path_to_job = {job.get("path"): job for job in manifest["jobs"] if job.get("path")}
        for path in paths:
            response = load(path)
            result = validate_response(response)
            job = path_to_job.get(path)
            if job:
                job["status"] = result.status
                job["errors"] = result.errors
        write_manifest(manifest)

    has_bad = totals.get("partial", 0) or totals.get("failed", 0)
    return 2 if args.fail_on_partial and has_bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
