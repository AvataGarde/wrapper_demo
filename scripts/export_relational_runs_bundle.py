#!/usr/bin/env python3
"""Export relational run rows that cannot be rebuilt from raw_responses.payload."""

from __future__ import annotations

import argparse
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db import get_conn


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = PROJECT_ROOT / "outputs" / "db_relational_runs_bundle"

QUERY_COLUMNS = ("id", "topic", "framing", "text", "prompt_version")
RUN_COLUMNS = (
    "query_id",
    "provider",
    "model",
    "attempt_no",
    "batch_id",
    "retrieval_mode",
    "source_visibility",
    "status",
    "timestamp",
    "latency_ms",
    "prompt_tokens",
    "completion_tokens",
    "total_cost",
    "error",
    "provider_config_hash",
)
RUN_CONFIG_COLUMNS = (
    "system_prompt_hash",
    "system_prompt_text",
    "provider_settings_json",
    "wrapper_version",
    "api_version",
    "code_commit",
)
ANSWER_COLUMNS = (
    "answer",
    "source_selection_justification",
    "location",
    "copyright_subject_matter",
    "social_media_use",
    "fair_dealing",
    "licensing",
)
SOURCE_COLUMNS = ("url", "resolved_url", "title", "snippet", "published_date", "rank")
SOURCE_OCCURRENCE_COLUMNS = (
    "source_role",
    "rank",
    "url",
    "normalized_url",
    "resolved_url",
    "domain",
    "title",
    "snippet",
    "published_date",
    "citation_marker",
    "cited_text",
    "answer_start",
    "answer_end",
    "provider_source_id",
    "source_visibility",
    "raw_json",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--where",
        default="r.batch_id IS NULL",
        help="SQL predicate over alias r. Defaults to local-only batch_id IS NULL runs.",
    )
    return parser.parse_args()


def _json_default(value: Any) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _write_jsonl_gz(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    count = 0
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, default=_json_default))
            handle.write("\n")
            count += 1
    return count


def run_key_select(alias: str = "r") -> str:
    return f"{alias}.query_id, {alias}.provider, {alias}.attempt_no"


def run_key_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    return {"query_id": row[0], "provider": row[1], "attempt_no": row[2]}


def export_queries(conn, out_dir: Path, where: str) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT DISTINCT q.id, q.topic, q.framing, q.text, q.prompt_version
                FROM queries q
                JOIN runs r ON r.query_id = q.id
                WHERE {where}
                ORDER BY q.id
                """
            )
            for row in cur:
                yield dict(zip(QUERY_COLUMNS, row))

    return _write_jsonl_gz(out_dir / "queries.jsonl.gz", rows())


def export_runs(conn, out_dir: Path, where: str) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {', '.join('r.' + col for col in RUN_COLUMNS)}
                FROM runs r
                WHERE {where}
                ORDER BY r.timestamp, r.query_id, r.provider, r.attempt_no
                """
            )
            for row in cur:
                yield dict(zip(RUN_COLUMNS, row))

    return _write_jsonl_gz(out_dir / "runs.jsonl.gz", rows())


def export_run_linked(conn, out_dir: Path, table: str, columns: tuple[str, ...], where: str) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {run_key_select('r')}, {', '.join('t.' + col for col in columns)}
                FROM {table} t
                JOIN runs r ON r.id = t.run_id
                WHERE {where}
                ORDER BY r.query_id, r.provider, r.attempt_no
                """
            )
            for row in cur:
                payload = run_key_dict(row[:3])
                payload.update(dict(zip(columns, row[3:])))
                yield payload

    return _write_jsonl_gz(out_dir / f"{table}.jsonl.gz", rows())


def export_sources(conn, out_dir: Path, table: str, where: str) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {run_key_select('r')}, {', '.join('s.' + col for col in SOURCE_COLUMNS)}
                FROM {table} s
                JOIN runs r ON r.id = s.run_id
                WHERE {where}
                ORDER BY r.query_id, r.provider, r.attempt_no, s.rank
                """
            )
            for row in cur:
                payload = run_key_dict(row[:3])
                payload.update(dict(zip(SOURCE_COLUMNS, row[3:])))
                yield payload

    return _write_jsonl_gz(out_dir / f"{table}.jsonl.gz", rows())


def export_source_occurrences(conn, out_dir: Path, where: str) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {run_key_select('r')}, {', '.join('s.' + col for col in SOURCE_OCCURRENCE_COLUMNS)}
                FROM source_occurrences s
                JOIN runs r ON r.id = s.run_id
                WHERE {where}
                ORDER BY r.query_id, r.provider, r.attempt_no, s.source_role, s.rank, s.normalized_url
                """
            )
            for row in cur:
                payload = run_key_dict(row[:3])
                payload.update(dict(zip(SOURCE_OCCURRENCE_COLUMNS, row[3:])))
                yield payload

    return _write_jsonl_gz(out_dir / "source_occurrences.jsonl.gz", rows())


def main() -> int:
    args = parse_args()
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    conn = get_conn(connect_timeout=10)
    try:
        counts["queries"] = export_queries(conn, out_dir, args.where)
        counts["runs"] = export_runs(conn, out_dir, args.where)
        counts["run_configs"] = export_run_linked(conn, out_dir, "run_configs", RUN_CONFIG_COLUMNS, args.where)
        counts["raw_responses"] = export_run_linked(conn, out_dir, "raw_responses", ("payload",), args.where)
        counts["answers"] = export_run_linked(conn, out_dir, "answers", ANSWER_COLUMNS, args.where)
        counts["reasoning_steps"] = export_run_linked(conn, out_dir, "reasoning_steps", ("step_no", "content"), args.where)
        counts["searched_sources"] = export_sources(conn, out_dir, "searched_sources", args.where)
        counts["cited_sources"] = export_sources(conn, out_dir, "cited_sources", args.where)
        counts["source_occurrences"] = export_source_occurrences(conn, out_dir, args.where)
    finally:
        conn.close()

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "where": args.where,
        "counts": counts,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
