#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analysis.embeddings import Embedder
from src.storage import OUTPUTS_DIR, list_runs, load


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compute query/answer/source embeddings to CSV")
    parser.add_argument("--date")
    parser.add_argument("--provider")
    parser.add_argument("--out")
    parser.add_argument("--model", default="all-MiniLM-L6-v2")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paths = list_runs(date=args.date, provider=args.provider)
    if not paths:
        print("No runs found.")
        return 1

    rows = []
    texts = []
    for path in paths:
        response = load(path)
        rows.append({"entity_type": "query", "entity_id": response.prompt_id, "path": path})
        texts.append(response.prompt_text)
        rows.append({"entity_type": "answer", "entity_id": f"{response.prompt_id}:{response.provider}:{response.attempt_no}", "path": path})
        texts.append(response.answer)
        for idx, source in enumerate(response.cited_sources, start=1):
            rows.append({
                "entity_type": "source",
                "entity_id": source.resolved_url or source.url,
                "path": path,
                "rank": idx,
            })
            texts.append(" ".join(part for part in [source.title, source.snippet, source.resolved_url or source.url] if part))

    vectors = Embedder(model_name=args.model).encode(texts)
    out_path = Path(args.out) if args.out else OUTPUTS_DIR / f"embeddings_{args.date or 'all'}.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        fieldnames = list(rows[0].keys()) + ["model", "vector"]
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row, vector in zip(rows, vectors):
            writer.writerow({**row, "model": args.model, "vector": " ".join(f"{v:.8f}" for v in vector)})

    print(f"Embeddings written to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
