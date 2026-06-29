#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.runner import load_manifest, run_manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Resume a pending LLM audit batch")
    parser.add_argument("--batch-name", required=True)
    parser.add_argument("--save", choices=["file", "db", "both", "off"], default="file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    manifest = load_manifest(args.batch_name)
    summary = run_manifest(manifest, save_mode=args.save, resume=True)
    print("\nBatch summary")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
