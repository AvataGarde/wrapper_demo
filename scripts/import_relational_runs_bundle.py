#!/usr/bin/env python3
"""Import relational run rows exported by export_relational_runs_bundle.py."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any, Iterable

import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db import get_conn, init_db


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
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--progress-every", type=int, default=1000)
    return parser.parse_args()


def read_jsonl_gz(path: Path) -> Iterable[dict[str, Any]]:
    if not path.exists():
        return
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def run_key(row: dict[str, Any]) -> tuple[str, str, int]:
    return (str(row.get("query_id")), str(row.get("provider")), int(row.get("attempt_no") or 0))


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
            run_key(row),
        )
        result = cur.fetchone()
        return int(result[0]) if result else None


def import_queries(conn, bundle: Path) -> int:
    count = 0
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / "queries.jsonl.gz"):
            payload = {col: row.get(col) for col in QUERY_COLUMNS}
            cur.execute(
                """
                INSERT INTO queries (id, topic, framing, text, prompt_version)
                VALUES (%(id)s, %(topic)s, %(framing)s, %(text)s, %(prompt_version)s)
                ON CONFLICT (id) DO UPDATE
                SET topic = EXCLUDED.topic,
                    framing = EXCLUDED.framing,
                    text = EXCLUDED.text,
                    prompt_version = EXCLUDED.prompt_version
                """,
                payload,
            )
            count += 1
    conn.commit()
    return count


def import_runs(conn, bundle: Path, progress_every: int) -> dict[str, Any]:
    counts: dict[str, Any] = {"inserted": 0, "skipped_existing": 0, "run_ids": {}}
    columns = ", ".join(RUN_COLUMNS)
    values = ", ".join(f"%({col})s" for col in RUN_COLUMNS)
    with conn.cursor() as cur:
        for index, row in enumerate(read_jsonl_gz(bundle / "runs.jsonl.gz"), start=1):
            existing = run_id_for_key(conn, row)
            key = "|".join(map(str, run_key(row)))
            if existing is not None:
                counts["skipped_existing"] += 1
                counts["run_ids"][key] = existing
                continue
            payload = {col: row.get(col) for col in RUN_COLUMNS}
            cur.execute(
                f"""
                INSERT INTO runs ({columns})
                VALUES ({values})
                RETURNING id
                """,
                payload,
            )
            run_id = int(cur.fetchone()[0])
            counts["inserted"] += 1
            counts["run_ids"][key] = run_id
            if progress_every and index % progress_every == 0:
                print(f"runs progress {index}: inserted={counts['inserted']}")
                conn.commit()
    conn.commit()
    return counts


def _jsonb_payload(row: dict[str, Any], column: str) -> str:
    return json.dumps(row.get(column) or {}, ensure_ascii=False)


def import_run_configs(conn, bundle: Path, run_ids: dict[str, int]) -> dict[str, int]:
    counts = {"upserted": 0, "missing_run": 0}
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / "run_configs.jsonl.gz"):
            key = "|".join(map(str, run_key(row)))
            run_id = run_ids.get(key) or run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            payload = {col: row.get(col) for col in RUN_CONFIG_COLUMNS}
            payload.update({"run_id": run_id, "provider_settings_json": _jsonb_payload(row, "provider_settings_json")})
            cur.execute(
                """
                INSERT INTO run_configs (
                    run_id, system_prompt_hash, system_prompt_text, provider_settings_json,
                    wrapper_version, api_version, code_commit
                )
                VALUES (
                    %(run_id)s, %(system_prompt_hash)s, %(system_prompt_text)s,
                    %(provider_settings_json)s::jsonb, %(wrapper_version)s, %(api_version)s,
                    %(code_commit)s
                )
                ON CONFLICT (run_id) DO UPDATE
                SET system_prompt_hash = EXCLUDED.system_prompt_hash,
                    system_prompt_text = EXCLUDED.system_prompt_text,
                    provider_settings_json = EXCLUDED.provider_settings_json,
                    wrapper_version = EXCLUDED.wrapper_version,
                    api_version = EXCLUDED.api_version,
                    code_commit = EXCLUDED.code_commit
                """,
                payload,
            )
            counts["upserted"] += 1
    conn.commit()
    return counts


def import_raw_responses(conn, bundle: Path, run_ids: dict[str, int]) -> dict[str, int]:
    counts = {"upserted": 0, "missing_run": 0}
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / "raw_responses.jsonl.gz"):
            key = "|".join(map(str, run_key(row)))
            run_id = run_ids.get(key) or run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            cur.execute(
                """
                INSERT INTO raw_responses (run_id, payload)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (run_id) DO UPDATE
                SET payload = EXCLUDED.payload
                """,
                (run_id, json.dumps(row.get("payload") or {}, ensure_ascii=False)),
            )
            counts["upserted"] += 1
    conn.commit()
    return counts


def import_answers(conn, bundle: Path, run_ids: dict[str, int]) -> dict[str, int]:
    counts = {"upserted": 0, "missing_run": 0}
    values = ", ".join(f"%({col})s" for col in ANSWER_COLUMNS)
    assignments = ", ".join(f"{col} = EXCLUDED.{col}" for col in ANSWER_COLUMNS)
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / "answers.jsonl.gz"):
            key = "|".join(map(str, run_key(row)))
            run_id = run_ids.get(key) or run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            payload = {col: row.get(col) for col in ANSWER_COLUMNS}
            payload["run_id"] = run_id
            cur.execute(
                f"""
                INSERT INTO answers (run_id, {', '.join(ANSWER_COLUMNS)})
                VALUES (%(run_id)s, {values})
                ON CONFLICT (run_id) DO UPDATE
                SET {assignments}
                """,
                payload,
            )
            counts["upserted"] += 1
    conn.commit()
    return counts


def import_reasoning_steps(conn, bundle: Path, run_ids: dict[str, int]) -> dict[str, int]:
    counts = {"inserted": 0, "missing_run": 0}
    touched: set[int] = set()
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / "reasoning_steps.jsonl.gz"):
            key = "|".join(map(str, run_key(row)))
            run_id = run_ids.get(key) or run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            if run_id not in touched:
                cur.execute("DELETE FROM reasoning_steps WHERE run_id = %s", (run_id,))
                touched.add(run_id)
            cur.execute(
                """
                INSERT INTO reasoning_steps (run_id, step_no, content)
                VALUES (%s, %s, %s)
                """,
                (run_id, row.get("step_no"), row.get("content")),
            )
            counts["inserted"] += 1
    conn.commit()
    return counts


def import_sources(conn, bundle: Path, table: str, run_ids: dict[str, int]) -> dict[str, int]:
    counts = {"inserted": 0, "missing_run": 0}
    touched: set[int] = set()
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / f"{table}.jsonl.gz"):
            key = "|".join(map(str, run_key(row)))
            run_id = run_ids.get(key) or run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            if run_id not in touched:
                cur.execute(f"DELETE FROM {table} WHERE run_id = %s", (run_id,))
                touched.add(run_id)
            payload = {col: row.get(col) for col in SOURCE_COLUMNS}
            payload["run_id"] = run_id
            cur.execute(
                f"""
                INSERT INTO {table} (run_id, url, resolved_url, title, snippet, published_date, rank)
                VALUES (%(run_id)s, %(url)s, %(resolved_url)s, %(title)s, %(snippet)s, %(published_date)s, %(rank)s)
                """,
                payload,
            )
            counts["inserted"] += 1
    conn.commit()
    return counts


def import_source_occurrences(conn, bundle: Path, run_ids: dict[str, int]) -> dict[str, int]:
    counts = {"inserted": 0, "missing_run": 0}
    touched: set[int] = set()
    with conn.cursor() as cur:
        for row in read_jsonl_gz(bundle / "source_occurrences.jsonl.gz"):
            key = "|".join(map(str, run_key(row)))
            run_id = run_ids.get(key) or run_id_for_key(conn, row)
            if run_id is None:
                counts["missing_run"] += 1
                continue
            if run_id not in touched:
                cur.execute("DELETE FROM source_occurrences WHERE run_id = %s", (run_id,))
                touched.add(run_id)
            payload = {col: row.get(col) for col in SOURCE_OCCURRENCE_COLUMNS}
            payload.update({"run_id": run_id, "raw_json": _jsonb_payload(row, "raw_json")})
            cur.execute(
                """
                INSERT INTO source_occurrences (
                    run_id, source_role, rank, url, normalized_url, resolved_url, domain,
                    title, snippet, published_date, citation_marker, cited_text,
                    answer_start, answer_end, provider_source_id, source_visibility, raw_json
                )
                VALUES (
                    %(run_id)s, %(source_role)s, %(rank)s, %(url)s, %(normalized_url)s,
                    %(resolved_url)s, %(domain)s, %(title)s, %(snippet)s,
                    %(published_date)s, %(citation_marker)s, %(cited_text)s,
                    %(answer_start)s, %(answer_end)s, %(provider_source_id)s,
                    %(source_visibility)s, %(raw_json)s::jsonb
                )
                """,
                payload,
            )
            counts["inserted"] += 1
    conn.commit()
    return counts


def db_counts(conn) -> dict[str, int]:
    counts = {}
    with conn.cursor() as cur:
        for table in (
            "runs",
            "answers",
            "raw_responses",
            "searched_sources",
            "cited_sources",
            "source_occurrences",
            "source_occurrence_enrichments",
            "metrics_run",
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
        before = db_counts(conn)
        query_count = import_queries(conn, bundle)
        run_result = import_runs(conn, bundle, args.progress_every)
        run_ids = run_result.pop("run_ids")
        result = {
            "before": before,
            "queries": query_count,
            "runs": run_result,
            "run_configs": import_run_configs(conn, bundle, run_ids),
            "raw_responses": import_raw_responses(conn, bundle, run_ids),
            "answers": import_answers(conn, bundle, run_ids),
            "reasoning_steps": import_reasoning_steps(conn, bundle, run_ids),
            "searched_sources": import_sources(conn, bundle, "searched_sources", run_ids),
            "cited_sources": import_sources(conn, bundle, "cited_sources", run_ids),
            "source_occurrences": import_source_occurrences(conn, bundle, run_ids),
        }
        result["after"] = db_counts(conn)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
