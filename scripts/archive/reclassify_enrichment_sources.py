#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analysis.metrics import compute_run_metrics
from src.db import get_conn, init_db, is_database_configured
from src.domains import is_internal_source
from src.enrichment.classify import classify_source
from src.enrichment.jsonl import dumps_jsonl, iter_jsonl
from src.enrichment.pipeline import save_enrichment_to_db
from src.schema import StandardResponse
from src.storage import load

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
REPORT_DIR = OUTPUTS_DIR / "0608_report"
DATA_DIR = REPORT_DIR / "data"
INTERNAL_DOMAIN = "vertexaisearch.cloud.google.com"

INPUTS = {
    ("2026-05-27", "cited"): OUTPUTS_DIR / "enrichment_2026-05-27_cited_full_text_ready.jsonl",
    ("2026-05-27", "searched"): OUTPUTS_DIR / "enrichment_2026-05-27_searched_full_text_ready.jsonl",
    ("2026-06-07-main", "cited"): OUTPUTS_DIR / "enrichment_phase3-2026-06-07_cited_full.jsonl",
    ("2026-06-07-main", "searched"): OUTPUTS_DIR / "enrichment_phase3-2026-06-07_searched_full.jsonl",
    ("2026-06-07-rescue", "cited"): DATA_DIR / "enrichment_rescue_2026-06-07_cited.jsonl",
    ("2026-06-07-rescue", "searched"): DATA_DIR / "enrichment_rescue_2026-06-07_searched.jsonl",
}

OUTPUTS = {
    ("2026-05-27", "cited"): DATA_DIR / "enrichment_2026-05-27_cited_reclassified.jsonl",
    ("2026-05-27", "searched"): DATA_DIR / "enrichment_2026-05-27_searched_reclassified.jsonl",
    ("2026-06-07", "cited"): DATA_DIR / "enrichment_2026-06-07_cited_reclassified.jsonl",
    ("2026-06-07", "searched"): DATA_DIR / "enrichment_2026-06-07_searched_reclassified.jsonl",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reapply the current domain registry to generated enrichment data."
    )
    parser.add_argument("--canonical-0608", action="store_true", help="Build 0527 and canonical 0607 outputs.")
    parser.add_argument("--db", action="store_true", help="Backfill PostgreSQL generated enrichment tables.")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--commit-every", type=int, default=500)
    return parser.parse_args()


def _display_url(record: dict) -> str:
    doc = record.get("source_document") or {}
    source = record.get("source_enrichment") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    return (
        doc.get("normalized_url")
        or occurrence.get("normalized_url")
        or source.get("normalized_url")
        or source.get("resolved_url")
        or source.get("url")
        or ""
    )


def _is_internal_record(record: dict) -> bool:
    source = record.get("source_enrichment") or {}
    url = _display_url(record)
    domain = source.get("domain") or ""
    return (
        is_internal_source(url)
        or is_internal_source(domain)
        or INTERNAL_DOMAIN in url.lower()
        or domain.lower() == INTERNAL_DOMAIN
    )


def _clean_reason_list(values: list | None) -> list[str]:
    cleaned: list[str] = []
    for value in values or []:
        if value == "domain_category_uncertain":
            continue
        if value not in cleaned:
            cleaned.append(str(value))
    return cleaned


def refresh_review(existing: dict | None, category_uncertain: bool) -> dict:
    existing = copy.deepcopy(existing or {})
    reasons = existing.get("review_reasons") or {}
    high = _clean_reason_list(reasons.get("high"))
    medium = _clean_reason_list(reasons.get("medium"))
    low = _clean_reason_list(reasons.get("low"))
    if category_uncertain and "domain_category_uncertain" not in low:
        low.append("domain_category_uncertain")

    risk_level = "none"
    if high:
        risk_level = "high"
    elif medium:
        risk_level = "medium"
    elif low:
        risk_level = "low"

    return {
        "manual_review_required": risk_level in {"high", "medium"},
        "review_risk_level": risk_level,
        "review_reasons": {
            "high": high,
            "medium": medium,
            "low": low,
        },
        "review_reason_flat": high + medium + low,
    }


def reclassify_record(record: dict, classified_at: str) -> dict | None:
    if _is_internal_record(record):
        return None

    updated = copy.deepcopy(record)
    doc = updated.setdefault("source_document", {})
    source = updated.setdefault("source_enrichment", {})
    occurrence = updated.setdefault("source_occurrence_enrichment", {})
    url = _display_url(updated)
    classification = classify_source(url)

    for key in [
        "domain",
        "publisher",
        "category",
        "country",
        "outlet_type",
        "local_regional_national",
        "category_confidence",
    ]:
        source[key] = classification.get(key)
    source["ideology_marker"] = None

    source_metadata = source.setdefault("metadata_json", {})
    existing_review = source_metadata.get("review") or {}
    review = refresh_review(existing_review, bool(classification.get("manual_review_required")))
    source["manual_review_required"] = review["manual_review_required"]
    source_metadata["review"] = review
    source_metadata["source_category_reclassified"] = {
        "classified_at": classified_at,
        "registry": "domains.yaml",
        "raw_provider_json_unchanged": True,
    }

    occurrence_metadata = occurrence.setdefault("metadata_json", {})
    occurrence_metadata["review"] = review
    occurrence["manual_review_required"] = review["manual_review_required"]

    if doc.get("normalized_url") is None and occurrence.get("normalized_url"):
        doc["normalized_url"] = occurrence.get("normalized_url")

    return updated


def reclassify_jsonl(input_path: Path, output_path: Path, classified_at: str) -> tuple[int, int]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    skipped = 0
    with output_path.open("w", encoding="utf-8") as handle:
        for record in iter_jsonl(input_path):
            updated = reclassify_record(record, classified_at=classified_at)
            if updated is None:
                skipped += 1
                continue
            handle.write(dumps_jsonl(updated) + "\n")
            kept += 1
    return kept, skipped


def _provider_prompt_key(record: dict) -> tuple[str, str]:
    return (str(record.get("provider") or ""), str(record.get("prompt_id") or ""))


def merge_reclassified_jsonl(
    main_path: Path,
    rescue_path: Path,
    output_path: Path,
    classified_at: str,
) -> tuple[int, int, int]:
    rescue_records: list[dict] = []
    rescue_keys: set[tuple[str, str]] = set()
    skipped = 0
    for record in iter_jsonl(rescue_path):
        updated = reclassify_record(record, classified_at=classified_at)
        if updated is None:
            skipped += 1
            continue
        rescue_records.append(updated)
        rescue_keys.add(_provider_prompt_key(updated))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    kept_main = 0
    with output_path.open("w", encoding="utf-8") as handle:
        for record in iter_jsonl(main_path):
            if _provider_prompt_key(record) in rescue_keys:
                continue
            updated = reclassify_record(record, classified_at=classified_at)
            if updated is None:
                skipped += 1
                continue
            handle.write(dumps_jsonl(updated) + "\n")
            kept_main += 1
        for record in rescue_records:
            handle.write(dumps_jsonl(record) + "\n")
    return kept_main, len(rescue_records), skipped


def _response_for_path(path: str, cache: dict[str, StandardResponse | None]) -> StandardResponse | None:
    if path not in cache:
        try:
            cache[path] = load(path)
        except Exception:
            cache[path] = None
    return cache[path]


def _find_run_id(conn, response: StandardResponse | None) -> int | None:
    if response is None:
        return None
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM runs
            WHERE query_id = %s
              AND provider = %s
              AND attempt_no = %s
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (response.prompt_id, response.provider, response.attempt_no),
        )
        row = cur.fetchone()
    return row[0] if row else None


def save_outputs_to_db(paths: Iterable[Path], commit_every: int = 500) -> int:
    if not is_database_configured():
        raise SystemExit("Database is not configured.")

    conn = get_conn()
    path_cache: dict[str, StandardResponse | None] = {}
    saved = 0
    try:
        init_db(conn=conn)
        cleanup_internal_sources(conn)
        for path in paths:
            for record in iter_jsonl(path):
                response = _response_for_path(str(record.get("path") or ""), path_cache)
                run_id = _find_run_id(conn, response)
                save_enrichment_to_db(conn, record, run_id=run_id)
                saved += 1
                if commit_every and saved % commit_every == 0:
                    conn.commit()
        reclassify_all_db_source_enrichments(conn)
        save_canonical_metrics_to_db(conn)
        conn.commit()
    finally:
        conn.close()
    return saved


def cleanup_internal_sources(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM source_occurrence_enrichments
            WHERE normalized_url ILIKE %s
            """,
            (f"%{INTERNAL_DOMAIN}%",),
        )
        cur.execute(
            """
            DELETE FROM source_enrichments
            WHERE normalized_url ILIKE %s OR domain = %s
            """,
            (f"%{INTERNAL_DOMAIN}%", INTERNAL_DOMAIN),
        )
        cur.execute(
            """
            DELETE FROM source_documents
            WHERE normalized_url ILIKE %s
            """,
            (f"%{INTERNAL_DOMAIN}%",),
        )


def reclassify_all_db_source_enrichments(conn) -> int:
    updated = 0
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT normalized_url, metadata_json
            FROM source_enrichments
            ORDER BY normalized_url
            """
        )
        rows = cur.fetchall()
        for normalized_url, metadata_json in rows:
            if is_internal_source(normalized_url):
                continue
            classification = classify_source(normalized_url)
            metadata = metadata_json or {}
            review = refresh_review(
                metadata.get("review") or {},
                bool(classification.get("manual_review_required")),
            )
            metadata["review"] = review
            metadata["source_category_reclassified"] = {
                "classified_at": datetime.now(timezone.utc).isoformat(),
                "registry": "domains.yaml",
                "raw_provider_json_unchanged": True,
            }
            cur.execute(
                """
                UPDATE source_enrichments
                SET domain = %s,
                    publisher = %s,
                    category = %s,
                    country = %s,
                    outlet_type = %s,
                    local_regional_national = %s,
                    ideology_marker = NULL,
                    category_confidence = %s,
                    manual_review_required = %s,
                    metadata_json = %s::jsonb
                WHERE normalized_url = %s
                """,
                (
                    classification.get("domain"),
                    classification.get("publisher"),
                    classification.get("category"),
                    classification.get("country"),
                    classification.get("outlet_type"),
                    classification.get("local_regional_national"),
                    classification.get("category_confidence"),
                    review["manual_review_required"],
                    json.dumps(metadata),
                    normalized_url,
                ),
            )
            updated += 1
        cur.execute("UPDATE source_enrichments SET ideology_marker = NULL")
    return updated


def _canonical_0527_paths() -> list[str]:
    folder = OUTPUTS_DIR / "2026-05-27"
    return [str(path) for path in sorted(folder.glob("*.json"))]


def _canonical_0607_paths() -> list[str]:
    main_path = OUTPUTS_DIR / "batches" / "phase3-2026-06-07.json"
    rescue_path = OUTPUTS_DIR / "batches" / "rescue-anthropic-credit-2026-06-07.json"
    main = json.loads(main_path.read_text(encoding="utf-8"))
    rescue = json.loads(rescue_path.read_text(encoding="utf-8"))
    rescue_by_prompt = {
        job.get("prompt_id"): job
        for job in rescue.get("jobs", [])
        if job.get("provider") == "anthropic" and job.get("path")
    }
    paths: list[str] = []
    for job in main.get("jobs", []):
        if job.get("provider") == "anthropic" and job.get("status") == "failed":
            rescue_job = rescue_by_prompt.get(job.get("prompt_id"))
            if rescue_job and rescue_job.get("status") != "failed":
                paths.append(rescue_job["path"])
            continue
        if job.get("path"):
            paths.append(job["path"])
    return paths


def save_canonical_metrics_to_db(conn) -> int:
    responses = [load(path) for path in _canonical_0527_paths() + _canonical_0607_paths()]
    rows = [compute_run_metrics(response) for response in responses]
    saved = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(
                """
                SELECT id FROM runs
                WHERE query_id = %s AND provider = %s AND attempt_no = %s
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (row["prompt_id"], row["provider"], row["attempt_no"]),
            )
            found = cur.fetchone()
            if not found:
                continue
            run_id = found[0]
            cur.execute(
                """
                INSERT INTO metrics_run (
                    run_id, n_searched, n_cited, cited_searched_ratio, n_unique_domains,
                    domain_shannon_entropy, domain_hhi, effective_number_of_domains,
                    category_spread, local_regional_share, mainstream_share,
                    institutional_share, metrics_json
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (run_id) DO UPDATE
                SET n_searched = EXCLUDED.n_searched,
                    n_cited = EXCLUDED.n_cited,
                    cited_searched_ratio = EXCLUDED.cited_searched_ratio,
                    n_unique_domains = EXCLUDED.n_unique_domains,
                    domain_shannon_entropy = EXCLUDED.domain_shannon_entropy,
                    domain_hhi = EXCLUDED.domain_hhi,
                    effective_number_of_domains = EXCLUDED.effective_number_of_domains,
                    category_spread = EXCLUDED.category_spread,
                    local_regional_share = EXCLUDED.local_regional_share,
                    mainstream_share = EXCLUDED.mainstream_share,
                    institutional_share = EXCLUDED.institutional_share,
                    metrics_json = EXCLUDED.metrics_json
                """,
                (
                    run_id,
                    row["n_searched"],
                    row["n_cited"],
                    row["cited_searched_ratio"],
                    row["n_unique_domains"],
                    row["domain_shannon_entropy"],
                    row["domain_hhi"],
                    row["effective_number_of_domains"],
                    row["category_spread"],
                    row["local_regional_share"],
                    row["mainstream_share"],
                    row["institutional_share"],
                    json.dumps(row),
                ),
            )
            saved += 1
    return saved


def run_canonical_0608(out_dir: Path, db: bool, commit_every: int) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    classified_at = datetime.now(timezone.utc).isoformat()
    output_paths = {
        key: out_dir / path.name
        for key, path in OUTPUTS.items()
    }

    for key in [("2026-05-27", "cited"), ("2026-05-27", "searched")]:
        kept, skipped = reclassify_jsonl(INPUTS[key], output_paths[key], classified_at)
        print(f"{output_paths[key]} records={kept} skipped_internal={skipped}")

    for pool in ["cited", "searched"]:
        kept_main, kept_rescue, skipped = merge_reclassified_jsonl(
            INPUTS[("2026-06-07-main", pool)],
            INPUTS[("2026-06-07-rescue", pool)],
            output_paths[("2026-06-07", pool)],
            classified_at,
        )
        print(
            f"{output_paths[('2026-06-07', pool)]} "
            f"main_records={kept_main} rescue_records={kept_rescue} skipped_internal={skipped}"
        )

    if db:
        saved = save_outputs_to_db(output_paths.values(), commit_every=commit_every)
        print(f"DB enrichment rows upserted from canonical outputs: {saved}")
    return 0


def main() -> int:
    args = parse_args()
    if not args.canonical_0608:
        raise SystemExit("Only --canonical-0608 mode is currently supported.")
    return run_canonical_0608(args.out_dir, db=args.db, commit_every=args.commit_every)


if __name__ == "__main__":
    raise SystemExit(main())
