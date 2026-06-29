#!/usr/bin/env python3
"""Import a portable DB transfer bundle produced by export_db_transfer_bundle.py."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any, Iterable

import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.validation import apply_validation
from src.db import get_conn, init_db
from src.schema import StandardResponse
from src.storage import save_to_db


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
    parser.add_argument("bundle", type=Path)
    parser.add_argument(
        "--update-existing-raw",
        action="store_true",
        help="Re-import raw responses even when the target run already exists.",
    )
    parser.add_argument("--skip-raw", action="store_true")
    parser.add_argument("--skip-source-documents", action="store_true")
    parser.add_argument("--skip-source-enrichments", action="store_true")
    parser.add_argument("--skip-source-occurrence-enrichments", action="store_true")
    parser.add_argument("--skip-metrics-run", action="store_true")
    parser.add_argument("--progress-every", type=int, default=1000)
    return parser.parse_args()


def read_jsonl_gz(path: Path) -> Iterable[dict[str, Any]]:
    if not path.exists():
        return
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def run_id_for_key(conn, row: dict[str, Any]) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM runs
            WHERE query_id = %s
              AND provider = %s
              AND attempt_no = %s
            """,
            (row.get("query_id"), row.get("provider"), row.get("attempt_no")),
        )
        result = cur.fetchone()
        return int(result[0]) if result else None


def source_occurrence_id_for_row(conn, run_id: int, row: dict[str, Any]) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM source_occurrences
            WHERE run_id = %s
              AND normalized_url = %s
              AND source_role = %s
              AND (rank IS NOT DISTINCT FROM %s)
            ORDER BY id
            LIMIT 1
            """,
            (run_id, row.get("normalized_url"), row.get("source_role"), row.get("rank")),
        )
        result = cur.fetchone()
        return int(result[0]) if result else None


def import_raw_responses(conn, bundle: Path, *, update_existing: bool, progress_every: int) -> dict[str, int]:
    counts = {"imported": 0, "skipped_existing": 0, "failed": 0}
    for index, row in enumerate(read_jsonl_gz(bundle / "raw_responses.jsonl.gz"), start=1):
        exists = run_id_for_key(conn, row) is not None
        if exists and not update_existing:
            counts["skipped_existing"] += 1
            continue
        try:
            response = apply_validation(StandardResponse.model_validate(row["payload"]))
            save_to_db(response, conn=conn)
            counts["imported"] += 1
        except Exception as exc:
            counts["failed"] += 1
            print(f"FAIL raw {row.get('query_id')} {row.get('provider')} {row.get('attempt_no')}: {exc}")
        if progress_every and index % progress_every == 0:
            print(f"raw progress {index}: {counts}")
            conn.commit()
    conn.commit()
    return counts


def import_source_documents(conn, bundle: Path, progress_every: int) -> dict[str, int]:
    counts = {"upserted": 0}
    assignments = ", ".join(f"{col} = EXCLUDED.{col}" for col in SOURCE_DOCUMENT_COLUMNS[1:])
    with conn.cursor() as cur:
        for index, row in enumerate(read_jsonl_gz(bundle / "source_documents.jsonl.gz"), start=1):
            if not row.get("normalized_url"):
                continue
            payload = {col: row.get(col) for col in SOURCE_DOCUMENT_COLUMNS}
            cur.execute(
                f"""
                INSERT INTO source_documents ({', '.join(SOURCE_DOCUMENT_COLUMNS)})
                VALUES (%(normalized_url)s, %(fetched_at)s, %(fetch_status)s, %(http_status)s,
                        %(canonical_url)s, %(content_hash)s, %(title)s, %(main_text)s,
                        %(metadata_json)s::jsonb)
                ON CONFLICT (normalized_url) DO UPDATE
                SET {assignments}
                """,
                {**payload, "metadata_json": json.dumps(payload.get("metadata_json") or {})},
            )
            counts["upserted"] += 1
            if progress_every and index % progress_every == 0:
                print(f"source_documents progress {index}")
                conn.commit()
    conn.commit()
    return counts


def import_source_enrichments(conn, bundle: Path, progress_every: int) -> dict[str, int]:
    counts = {"upserted": 0}
    assignments = ", ".join(f"{col} = EXCLUDED.{col}" for col in SOURCE_ENRICHMENT_COLUMNS[1:])
    value_placeholders = ", ".join(f"%({col})s" for col in SOURCE_ENRICHMENT_COLUMNS[:-1])
    with conn.cursor() as cur:
        for index, row in enumerate(read_jsonl_gz(bundle / "source_enrichments.jsonl.gz"), start=1):
            if not row.get("normalized_url"):
                continue
            payload = {col: row.get(col) for col in SOURCE_ENRICHMENT_COLUMNS}
            cur.execute(
                f"""
                INSERT INTO source_enrichments ({', '.join(SOURCE_ENRICHMENT_COLUMNS)})
                VALUES ({value_placeholders}, %(metadata_json)s::jsonb)
                ON CONFLICT (normalized_url) DO UPDATE
                SET {assignments}
                """,
                {**payload, "metadata_json": json.dumps(payload.get("metadata_json") or {})},
            )
            counts["upserted"] += 1
            if progress_every and index % progress_every == 0:
                print(f"source_enrichments progress {index}")
                conn.commit()
    conn.commit()
    return counts


def import_source_occurrence_enrichments(conn, bundle: Path, progress_every: int) -> dict[str, int]:
    counts = {"upserted": 0, "missing_run": 0}
    with conn.cursor() as cur:
        for index, row in enumerate(read_jsonl_gz(bundle / "source_occurrence_enrichments.jsonl.gz"), start=1):
            run_id = run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            source_occurrence_id = source_occurrence_id_for_row(conn, run_id, row)
            payload = {col: row.get(col) for col in SOURCE_OCCURRENCE_ENRICHMENT_COLUMNS}
            payload.update(
                {
                    "run_id": run_id,
                    "source_occurrence_id": source_occurrence_id,
                    "metadata_json": json.dumps(payload.get("metadata_json") or {}),
                }
            )
            cur.execute(
                """
                INSERT INTO source_occurrence_enrichments (
                    source_occurrence_id, run_id, normalized_url, source_role, rank,
                    attribution_status, attribution_score, overlap_status, verbatim_ratio,
                    near_verbatim_ratio, max_sentence_similarity, manual_review_required,
                    metadata_json
                )
                VALUES (
                    %(source_occurrence_id)s, %(run_id)s, %(normalized_url)s,
                    %(source_role)s, %(rank)s, %(attribution_status)s,
                    %(attribution_score)s, %(overlap_status)s, %(verbatim_ratio)s,
                    %(near_verbatim_ratio)s, %(max_sentence_similarity)s,
                    %(manual_review_required)s, %(metadata_json)s::jsonb
                )
                ON CONFLICT (run_id, normalized_url, source_role, rank) DO UPDATE
                SET source_occurrence_id = EXCLUDED.source_occurrence_id,
                    attribution_status = EXCLUDED.attribution_status,
                    attribution_score = EXCLUDED.attribution_score,
                    overlap_status = EXCLUDED.overlap_status,
                    verbatim_ratio = EXCLUDED.verbatim_ratio,
                    near_verbatim_ratio = EXCLUDED.near_verbatim_ratio,
                    max_sentence_similarity = EXCLUDED.max_sentence_similarity,
                    manual_review_required = EXCLUDED.manual_review_required,
                    metadata_json = EXCLUDED.metadata_json
                """,
                payload,
            )
            counts["upserted"] += 1
            if progress_every and index % progress_every == 0:
                print(f"source_occurrence_enrichments progress {index}: {counts}")
                conn.commit()
    conn.commit()
    return counts


def import_metrics_run(conn, bundle: Path, progress_every: int) -> dict[str, int]:
    counts = {"upserted": 0, "missing_run": 0}
    assignments = ", ".join(f"{col} = EXCLUDED.{col}" for col in METRICS_RUN_COLUMNS)
    value_placeholders = ", ".join(f"%({col})s" for col in METRICS_RUN_COLUMNS[:-1])
    with conn.cursor() as cur:
        for index, row in enumerate(read_jsonl_gz(bundle / "metrics_run.jsonl.gz"), start=1):
            run_id = run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            payload = {col: row.get(col) for col in METRICS_RUN_COLUMNS}
            payload.update({"run_id": run_id, "metrics_json": json.dumps(payload.get("metrics_json") or {})})
            cur.execute(
                f"""
                INSERT INTO metrics_run (run_id, {', '.join(METRICS_RUN_COLUMNS)})
                VALUES (%(run_id)s, {value_placeholders}, %(metrics_json)s::jsonb)
                ON CONFLICT (run_id) DO UPDATE
                SET {assignments}
                """,
                payload,
            )
            counts["upserted"] += 1
            if progress_every and index % progress_every == 0:
                print(f"metrics_run progress {index}: {counts}")
                conn.commit()
    conn.commit()
    return counts


def db_counts(conn) -> dict[str, int]:
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for table in (
            "runs",
            "raw_responses",
            "source_occurrences",
            "source_documents",
            "source_enrichments",
            "source_occurrence_enrichments",
            "metrics_run",
            "embedding_cache",
            "source_relevance_metrics",
            "source_pool_metrics",
            "source_selection_metrics",
        ):
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table] = int(cur.fetchone()[0])
    return counts


def main() -> int:
    args = parse_args()
    bundle = args.bundle.resolve()
    if not bundle.exists():
        raise SystemExit(f"Bundle directory not found: {bundle}")

    conn = get_conn()
    try:
        init_db(conn=conn)
        result = {"before": db_counts(conn)}
        if not args.skip_raw:
            result["raw_responses"] = import_raw_responses(
                conn,
                bundle,
                update_existing=args.update_existing_raw,
                progress_every=args.progress_every,
            )
        if not args.skip_source_documents:
            result["source_documents"] = import_source_documents(conn, bundle, args.progress_every)
        if not args.skip_source_enrichments:
            result["source_enrichments"] = import_source_enrichments(conn, bundle, args.progress_every)
        if not args.skip_source_occurrence_enrichments:
            result["source_occurrence_enrichments"] = import_source_occurrence_enrichments(conn, bundle, args.progress_every)
        if not args.skip_metrics_run:
            result["metrics_run"] = import_metrics_run(conn, bundle, args.progress_every)
        result["after"] = db_counts(conn)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
