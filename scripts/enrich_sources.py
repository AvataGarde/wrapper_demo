#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db import get_conn, init_db, is_database_configured
from src.collection.runner import load_manifest
from src.enrichment.jsonl import dumps_jsonl
from src.enrichment.pipeline import (
    enrich_url,
    find_run_id,
    iter_response_source_occurrences,
    save_enrichment_to_db,
)
from src.enrichment.text_basis import build_analysis_text_basis, metadata_payload
from src.schema import extract_domain, normalize_url
from src.storage import OUTPUTS_DIR, list_runs, load


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Enrich cited or searched source URLs")
    parser.add_argument("--date")
    parser.add_argument("--provider")
    parser.add_argument("--batch-name", help="Enrich run paths from a batch manifest")
    parser.add_argument("--paths", nargs="+", help="Explicit JSON run paths to enrich")
    parser.add_argument("--source-role", choices=["cited", "searched", "both"], default="cited")
    parser.add_argument("--out")
    parser.add_argument("--db", action="store_true")
    parser.add_argument("--no-fetch", action="store_true")
    parser.add_argument("--limit", type=int, help="Stop after N source records")
    parser.add_argument("--no-cache", action="store_true", help="Ignore fetch and robots caches")
    parser.add_argument("--fetch-timeout", type=int, default=15)
    parser.add_argument("--robots-timeout", type=int, default=10)
    parser.add_argument("--resume", action="store_true", help="Append to --out and skip existing enrichment_key records")
    parser.add_argument("--fail-fast", action="store_true", help="Stop on the first enrichment error")
    parser.add_argument("--commit-every", type=int, default=50)
    parser.add_argument("--progress-every", type=int, default=25)
    return parser.parse_args()


def select_run_paths(args: argparse.Namespace) -> list[str]:
    if args.batch_name:
        manifest = load_manifest(args.batch_name)
        paths = [job.get("path") for job in manifest.get("jobs", []) if job.get("path")]
    elif args.paths:
        paths = args.paths
    else:
        paths = list_runs(date=args.date, provider=args.provider)
    if args.provider and (args.batch_name or args.paths):
        filtered: list[str] = []
        for path in paths:
            try:
                if load(path).provider == args.provider:
                    filtered.append(path)
            except Exception:
                continue
        return filtered
    return paths


def occurrence_key(path: str, occurrence) -> str:
    display_url = occurrence.resolved_url or occurrence.url
    return "|".join([
        str(path),
        occurrence.source_role or "",
        str(occurrence.rank or ""),
        normalize_url(display_url),
    ])


def load_completed_keys(out_path: Path) -> set[str]:
    completed: set[str] = set()
    if not out_path.exists():
        return completed
    with out_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = payload.get("enrichment_key")
            if key:
                completed.add(key)
                continue
            occurrence = payload.get("source_occurrence_enrichment") or {}
            doc = payload.get("source_document") or {}
            legacy_key = "|".join([
                str(payload.get("path") or ""),
                str(occurrence.get("source_role") or ""),
                str(occurrence.get("rank") or ""),
                str(doc.get("normalized_url") or occurrence.get("normalized_url") or ""),
            ])
            completed.add(legacy_key)
    return completed


def error_record(path: str, response, occurrence, exc: Exception) -> dict:
    display_url = occurrence.resolved_url or occurrence.url
    normalized = normalize_url(display_url)
    domain = occurrence.domain or extract_domain(display_url)
    error_text = f"{type(exc).__name__}: {exc}"
    source_snippet = occurrence.snippet or occurrence.cited_text
    analysis_text_basis = build_analysis_text_basis(
        main_text="",
        source_snippet=source_snippet,
        title=occurrence.title,
        url=normalized,
        domain=domain,
    )
    analysis_text_metadata = metadata_payload(analysis_text_basis)
    review = {
        "manual_review_required": True,
        "review_risk_level": "high",
        "review_reasons": {"high": ["enrichment_exception"], "medium": [], "low": []},
        "review_reason_flat": ["enrichment_exception"],
    }
    return {
        "path": path,
        "provider": response.provider,
        "prompt_id": response.prompt_id,
        "enrichment_key": occurrence_key(path, occurrence),
        "enrichment_error": error_text,
        "source_document": {
            "normalized_url": normalized,
            "fetched_at": None,
            "fetch_status": "enrichment_error",
            "http_status": None,
            "canonical_url": None,
            "content_hash": None,
            "title": occurrence.title,
            "main_text": "",
            "metadata_json": {
                "url": occurrence.url,
                "resolved_url": occurrence.resolved_url,
                "error": error_text,
                **analysis_text_metadata,
            },
        },
        "source_enrichment": {
            "domain": domain,
            "publisher": None,
            "category": "other",
            "country": None,
            "outlet_type": None,
            "local_regional_national": None,
            "ideology_marker": None,
            "category_confidence": "unknown",
            "copyright_notice": None,
            "license_url": None,
            "license_type": None,
            "license_status": "unknown",
            "is_accessible_for_free": None,
            "paywall_status": "unknown",
            "robots_allowed": None,
            "ai_bot_blocked": None,
            "tdm_reservation": "unknown",
            "partner_status": "unknown",
            "attribution_status": "unknown",
            "verbatim_ratio": 0.0,
            "manual_review_required": True,
            "confidence": "enrichment_error",
            "metadata_json": {
                "uncertainty_flags": ["enrichment_exception"],
                "review": review,
                "error": error_text,
            },
        },
        "source_occurrence_enrichment": {
            "normalized_url": normalized,
            "source_role": occurrence.source_role,
            "rank": occurrence.rank,
            "source_visibility": occurrence.source_visibility,
            "citation_marker": occurrence.citation_marker,
            "attribution_status": "unknown",
            "attribution_score": 0.0,
            "attribution_evidence": [],
            "overlap_status": "unknown",
            "verbatim_ratio": 0.0,
            "verbatim_ratio_13gram": 0.0,
            "near_verbatim_ratio": 0.0,
            "max_sentence_similarity": 0.0,
            "source_snippet_overlap": 0.0,
            "matched_sentences": [],
            "answer_sentence_count": 0,
            "source_sentence_count": 0,
            "manual_review_required": True,
            "metadata_json": {
                "source_snippet": source_snippet,
                "title_hint": occurrence.title,
                "error": error_text,
                "review": review,
                **analysis_text_metadata,
            },
            "analysis_text_basis": analysis_text_basis["analysis_text_basis"],
            "analysis_text_chars": analysis_text_basis["analysis_text_chars"],
            "content_available_for_analysis": analysis_text_basis["content_available_for_analysis"],
            "text_available_for_analysis": analysis_text_basis["text_available_for_analysis"],
        },
    }


def main() -> int:
    args = parse_args()
    paths = select_run_paths(args)
    if not paths:
        print("No runs found.")
        return 1

    out_path = Path(args.out) if args.out else (
        OUTPUTS_DIR / f"enrichment_{args.batch_name or args.date or 'all'}__{args.source_role}.jsonl"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    conn = None
    if args.db:
        if not is_database_configured():
            raise SystemExit("Database is not configured.")
        conn = get_conn()
        init_db(conn=conn)

    completed_keys = load_completed_keys(out_path) if args.resume else set()
    mode = "a" if args.resume else "w"
    count = 0
    skipped = 0
    errors = 0
    try:
        with out_path.open(mode, encoding="utf-8") as f:
            for path in paths:
                response = load(path)
                run_id = find_run_id(conn, response) if conn is not None else None
                for occurrence in iter_response_source_occurrences(response, source_role=args.source_role):
                    key = occurrence_key(path, occurrence)
                    if key in completed_keys:
                        skipped += 1
                        continue
                    try:
                        record = enrich_url(
                            occurrence.resolved_url or occurrence.url,
                            answer=response.answer,
                            title_hint=occurrence.title,
                            source_snippet=occurrence.snippet or occurrence.cited_text,
                            citation_marker=occurrence.citation_marker,
                            source_role=occurrence.source_role,
                            source_visibility=occurrence.source_visibility,
                            rank=occurrence.rank,
                            fetch=not args.no_fetch,
                            use_cache=not args.no_cache,
                            fetch_timeout=args.fetch_timeout,
                            robots_timeout=args.robots_timeout,
                        )
                    except Exception as exc:
                        if args.fail_fast:
                            raise
                        errors += 1
                        record = error_record(path, response, occurrence, exc)
                    payload = {
                        "path": path,
                        "provider": response.provider,
                        "prompt_id": response.prompt_id,
                        "enrichment_key": key,
                        **record,
                    }
                    f.write(dumps_jsonl(payload) + "\n")
                    completed_keys.add(key)
                    if conn is not None:
                        save_enrichment_to_db(conn, record, run_id=run_id)
                    count += 1
                    if conn is not None and args.commit_every and count % args.commit_every == 0:
                        conn.commit()
                    if args.progress_every and count % args.progress_every == 0:
                        print(f"Processed {count} sources (skipped={skipped}, errors={errors})", flush=True)
                    if args.limit and count >= args.limit:
                        raise StopIteration
        if conn is not None:
            conn.commit()
    except StopIteration:
        if conn is not None:
            conn.commit()
    finally:
        if conn is not None:
            conn.close()

    print(f"Enriched {count} sources -> {out_path} (skipped={skipped}, errors={errors})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
