#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.enrichment.domain_summary import (
    build_domain_summary,
    render_domain_summary_markdown,
    write_domain_summary_csv,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export domain-level enrichment indicators")
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("--csv-out", type=Path)
    parser.add_argument("--md-out", type=Path)
    parser.add_argument("--min-occurrences", type=int, default=1)
    parser.add_argument("--md-max-rows", type=int, default=80)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.jsonl.exists():
        raise SystemExit(f"Missing JSONL file: {args.jsonl}")

    rows = build_domain_summary(args.jsonl, min_occurrences=args.min_occurrences)
    if args.csv_out:
        write_domain_summary_csv(rows, args.csv_out)
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(
            render_domain_summary_markdown(rows, args.jsonl, max_rows=args.md_max_rows),
            encoding="utf-8",
        )
    if not args.csv_out and not args.md_out:
        print(render_domain_summary_markdown(rows, args.jsonl, max_rows=args.md_max_rows))
    else:
        print(f"Exported {len(rows)} domain rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
