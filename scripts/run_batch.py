#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.runner import default_batch_name, load_or_create_manifest, run_manifest
from src.collection.providers import dedupe_providers
from src.prompts import filter_prompts, get_prompt, load_prompts
from src.wrapper import PROVIDERS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a resumable LLM audit batch")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt", metavar="PROMPT_ID")
    group.add_argument("--topic", metavar="TOPIC")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--provider", nargs="+", choices=list(PROVIDERS.keys()))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--retrieval-mode", choices=["web_search", "no_search"], default="web_search")
    parser.add_argument("--batch-name", default=None)
    parser.add_argument("--save", choices=["file", "db", "both", "off"], default="file")
    parser.add_argument("--dry-run", action="store_true", help="Create/print the plan without contacting provider APIs")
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


def main() -> int:
    args = parse_args()
    prompts = select_prompts(args)
    providers, duplicates = dedupe_providers(args.provider or list(PROVIDERS.keys()))
    if duplicates:
        print(
            "Warning: duplicate providers ignored: "
            + ", ".join(duplicates)
            + ". Use --repeat for intentional repeated sampling."
        )
    batch_name = args.batch_name or default_batch_name()
    if args.dry_run:
        print("Dry run: no provider APIs will be called.")
        print(f"Batch name: {batch_name}")
        print(f"Prompts: {len(prompts)}")
        print(f"Providers: {', '.join(providers)}")
        print(f"Repeat: {args.repeat}")
        print(f"Planned calls: {len(prompts) * len(providers) * args.repeat}")
        return 0

    manifest = load_or_create_manifest(
        batch_name=batch_name,
        prompts=prompts,
        providers=providers,
        repeat=args.repeat,
        retrieval_mode=args.retrieval_mode,
    )
    summary = run_manifest(manifest, save_mode=args.save, resume=True)
    print("\nBatch summary")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
