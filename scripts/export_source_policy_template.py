#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.enrichment.policy_template import build_policy_template_rows, write_policy_template_csv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a CSV template for manual source policy review")
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("--csv-out", type=Path, required=True)
    parser.add_argument("--min-occurrences", type=int, default=2)
    parser.add_argument(
        "--priority",
        action="append",
        choices=["high", "medium", "low"],
        help="Priority to include. Repeatable. Defaults to high and medium.",
    )
    parser.add_argument("--limit", type=int)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.jsonl.exists():
        raise SystemExit(f"Missing JSONL file: {args.jsonl}")
    rows = build_policy_template_rows(
        args.jsonl,
        min_occurrences=args.min_occurrences,
        priority=set(args.priority or ["high", "medium"]),
        limit=args.limit,
    )
    write_policy_template_csv(rows, args.csv_out)
    print(f"Exported {len(rows)} policy template rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
