#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.db import get_conn, init_db, is_database_configured
from src.enrichment.jsonl import dumps_jsonl, iter_jsonl
from src.enrichment.pipeline import find_run_id, save_enrichment_to_db
from src.enrichment.text_basis import apply_analysis_text_basis
from src.storage import load


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Add analysis_text_basis metadata to existing enrichment JSONL records"
    )
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--db", action="store_true")
    parser.add_argument("--commit-every", type=int, default=500)
    parser.add_argument("--progress-every", type=int, default=1000)
    return parser.parse_args()


def default_out_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}_text_ready{path.suffix}")


def run_id_for_record(conn, record: dict, cache: dict[str, int | None]) -> int | None:
    path = record.get("path")
    if not path:
        return None
    if path not in cache:
        cache[path] = find_run_id(conn, load(path))
    return cache[path]


def main() -> int:
    args = parse_args()
    if not args.jsonl.exists():
        raise SystemExit(f"Missing JSONL file: {args.jsonl}")

    out_path = args.out or default_out_path(args.jsonl)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    conn = None
    if args.db:
        if not is_database_configured():
            raise SystemExit("Database is not configured.")
        conn = get_conn()
        init_db(conn=conn)

    total = 0
    content_or_snippet = 0
    text_available = 0
    missing = 0
    run_cache: dict[str, int | None] = {}
    try:
        with out_path.open("w", encoding="utf-8") as handle:
            for record in iter_jsonl(args.jsonl):
                updated = apply_analysis_text_basis(record)
                occurrence = updated.get("source_occurrence_enrichment") or {}
                total += 1
                if occurrence.get("content_available_for_analysis"):
                    content_or_snippet += 1
                if occurrence.get("text_available_for_analysis"):
                    text_available += 1
                else:
                    missing += 1
                handle.write(dumps_jsonl(updated) + "\n")

                if conn is not None:
                    run_id = run_id_for_record(conn, updated, run_cache)
                    save_enrichment_to_db(conn, updated, run_id=run_id)
                    if args.commit_every and total % args.commit_every == 0:
                        conn.commit()
                if args.progress_every and total % args.progress_every == 0:
                    print(f"Backfilled {total} records", flush=True)
        if conn is not None:
            conn.commit()
    finally:
        if conn is not None:
            conn.close()

    content_rate = content_or_snippet / total if total else 0.0
    text_rate = text_available / total if total else 0.0
    print(
        "Backfilled "
        f"{total} records -> {out_path} "
        f"(content_or_snippet_rate={content_rate:.6f}, "
        f"text_available_rate={text_rate:.6f}, missing={missing})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
