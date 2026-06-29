#!/usr/bin/env python3
"""Export a portable PostgreSQL data bundle for nlp3 backfill.

The bundle is JSONL/GZip rather than a pg_dump so it can be imported by natural
keys even when local and server run IDs differ.
"""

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
DEFAULT_OUT = PROJECT_ROOT / "outputs" / "db_transfer_bundle"

SOURCE_DOCUMENT_COLUMNS = (
    "normalized_url",
    "fetched_at",
    "fetch_status",
    "http_status",
    "canonical_url",
    "content_hash",
    "title",
    "main_text",
    "metadata_json",
)

SOURCE_ENRICHMENT_COLUMNS = (
    "normalized_url",
    "domain",
    "publisher",
    "category",
    "country",
    "outlet_type",
    "local_regional_national",
    "ideology_marker",
    "category_confidence",
    "copyright_notice",
    "license_url",
    "license_type",
    "license_status",
    "is_accessible_for_free",
    "paywall_status",
    "robots_allowed",
    "ai_bot_blocked",
    "tdm_reservation",
    "partner_status",
    "attribution_status",
    "verbatim_ratio",
    "manual_review_required",
    "confidence",
    "metadata_json",
)

SOURCE_OCCURRENCE_ENRICHMENT_COLUMNS = (
    "normalized_url",
    "source_role",
    "rank",
    "attribution_status",
    "attribution_score",
    "overlap_status",
    "verbatim_ratio",
    "near_verbatim_ratio",
    "max_sentence_similarity",
    "manual_review_required",
    "metadata_json",
)

METRICS_RUN_COLUMNS = (
    "n_searched",
    "n_cited",
    "cited_searched_ratio",
    "n_unique_domains",
    "domain_shannon_entropy",
    "domain_hhi",
    "effective_number_of_domains",
    "category_spread",
    "local_regional_share",
    "mainstream_share",
    "institutional_share",
    "metrics_json",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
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


def _row_dict(columns: tuple[str, ...], row: tuple[Any, ...]) -> dict[str, Any]:
    return dict(zip(columns, row))


def export_raw_responses(conn, out_dir: Path) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.query_id, r.provider, r.attempt_no, r.batch_id, r.timestamp, rr.payload
                FROM runs r
                JOIN raw_responses rr ON rr.run_id = r.id
                ORDER BY r.timestamp, r.query_id, r.provider, r.attempt_no
                """
            )
            for query_id, provider, attempt_no, batch_id, timestamp, payload in cur:
                yield {
                    "query_id": query_id,
                    "provider": provider,
                    "attempt_no": attempt_no,
                    "batch_id": batch_id,
                    "timestamp": timestamp,
                    "payload": payload,
                }

    return _write_jsonl_gz(out_dir / "raw_responses.jsonl.gz", rows())


def export_table(conn, out_dir: Path, table: str, columns: tuple[str, ...]) -> int:
    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY 1")
            for row in cur:
                yield _row_dict(columns, row)

    return _write_jsonl_gz(out_dir / f"{table}.jsonl.gz", rows())


def export_source_occurrence_enrichments(conn, out_dir: Path) -> int:
    columns = (
        "query_id",
        "provider",
        "attempt_no",
        "batch_id",
        *SOURCE_OCCURRENCE_ENRICHMENT_COLUMNS,
    )

    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT r.query_id, r.provider, r.attempt_no, r.batch_id,
                       {', '.join('soe.' + col for col in SOURCE_OCCURRENCE_ENRICHMENT_COLUMNS)}
                FROM source_occurrence_enrichments soe
                JOIN runs r ON r.id = soe.run_id
                ORDER BY r.query_id, r.provider, r.attempt_no, soe.source_role, soe.rank, soe.normalized_url
                """
            )
            for row in cur:
                yield _row_dict(columns, row)

    return _write_jsonl_gz(out_dir / "source_occurrence_enrichments.jsonl.gz", rows())


def export_metrics_run(conn, out_dir: Path) -> int:
    columns = ("query_id", "provider", "attempt_no", "batch_id", *METRICS_RUN_COLUMNS)

    def rows() -> Iterable[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT r.query_id, r.provider, r.attempt_no, r.batch_id,
                       {', '.join('m.' + col for col in METRICS_RUN_COLUMNS)}
                FROM metrics_run m
                JOIN runs r ON r.id = m.run_id
                ORDER BY r.query_id, r.provider, r.attempt_no
                """
            )
            for row in cur:
                yield _row_dict(columns, row)

    return _write_jsonl_gz(out_dir / "metrics_run.jsonl.gz", rows())


def table_count(conn, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {table}")
        return int(cur.fetchone()[0])


def main() -> int:
    args = parse_args()
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    conn = get_conn(connect_timeout=10)
    try:
        counts["raw_responses"] = export_raw_responses(conn, out_dir)
        counts["source_documents"] = export_table(conn, out_dir, "source_documents", SOURCE_DOCUMENT_COLUMNS)
        counts["source_enrichments"] = export_table(conn, out_dir, "source_enrichments", SOURCE_ENRICHMENT_COLUMNS)
        counts["source_occurrence_enrichments"] = export_source_occurrence_enrichments(conn, out_dir)
        counts["metrics_run"] = export_metrics_run(conn, out_dir)
        for table in (
            "runs",
            "answers",
            "source_occurrences",
            "embedding_cache",
            "source_relevance_metrics",
            "source_pool_metrics",
            "source_selection_metrics",
        ):
            counts[f"db_count_{table}"] = table_count(conn, table)
    finally:
        conn.close()

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "bundle_dir": str(out_dir),
        "counts": counts,
        "notes": [
            "Raw responses are imported by query_id/provider/attempt_no.",
            "Run-linked metrics are imported by natural run keys, not source DB IDs.",
            "Embedding tables were counted but not exported because the current local database has no embedding rows.",
        ],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
