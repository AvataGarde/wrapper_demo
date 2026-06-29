#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import CONFIG_DIR
from src.enrichment.source_policy_import import (
    load_existing_policy,
    merge_policy_entries,
    read_policy_template_csv,
    write_policy_yaml,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import completed source policy CSV rows into source_policies.yaml")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--config", type=Path, default=CONFIG_DIR / "source_policies.yaml")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.csv.exists():
        raise SystemExit(f"Missing CSV file: {args.csv}")

    entries = read_policy_template_csv(args.csv)
    existing = load_existing_policy(args.config)
    merged = merge_policy_entries(existing, entries)

    print(f"Importable policy rows: {len(entries)}")
    for domain, entry in entries[:20]:
        fields = ", ".join(sorted((entry.get("policy") or {}).keys()))
        print(f"- {domain}: {fields}")
    if len(entries) > 20:
        print(f"... {len(entries) - 20} more")

    if args.dry_run:
        print("Dry run only; no file written.")
        return 0

    write_policy_yaml(merged, args.config)
    print(f"Wrote {args.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
