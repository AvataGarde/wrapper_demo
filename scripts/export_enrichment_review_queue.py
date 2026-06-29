#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.enrichment.review_queue import (
    build_review_rows,
    render_review_markdown,
    write_review_csv,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a human-review queue from enrichment JSONL")
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("--csv-out", type=Path)
    parser.add_argument("--md-out", type=Path)
    parser.add_argument(
        "--risk",
        action="append",
        choices=["high", "medium", "low", "none", "unknown"],
        help="Risk level to include. Repeatable. Defaults to high.",
    )
    parser.add_argument(
        "--reason",
        action="append",
        help="Only include rows whose review reason contains this substring. Repeatable.",
    )
    parser.add_argument("--limit", type=int)
    parser.add_argument("--md-max-rows", type=int, default=80)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.jsonl.exists():
        raise SystemExit(f"Missing JSONL file: {args.jsonl}")
    risk_levels = set(args.risk or ["high"])
    rows = build_review_rows(
        args.jsonl,
        risk_levels=risk_levels,
        reason_contains=args.reason,
        limit=args.limit,
    )

    if args.csv_out:
        write_review_csv(rows, args.csv_out)
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(
            render_review_markdown(rows, args.jsonl, max_rows=args.md_max_rows),
            encoding="utf-8",
        )
    if not args.csv_out and not args.md_out:
        print(render_review_markdown(rows, args.jsonl, max_rows=args.md_max_rows))
    else:
        print(f"Exported {len(rows)} review rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
