from __future__ import annotations
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import git_commit, provider_config, text_hash
from src.collection.validation import apply_validation
from src.db import get_conn, init_db, is_database_configured
from src.prompts import load_system_prompt
from src.schema import SourceOccurrence, StandardResponse, normalize_url

OUTPUTS_DIR = Path(__file__).parent.parent / "outputs"
DB_ENABLED_ENV = "ENABLE_DB_SAVE"
DB_SCHEMA_INITIALIZED = False
EXCEL_ILLEGAL_CHAR_RE = re.compile(r"[\000-\010\013-\014\016-\037]")
POSTGRES_NUL_RE = re.compile("\x00")
EXCEL_MAX_CELL_CHARS = 32767


STRUCTURED_ANSWER_FIELDS = (
    "answer",
    "source_selection_justification",
    "location",
    "copyright_subject_matter",
    "social_media_use",
    "fair_dealing",
    "licensing",
)


RUN_FIELD_ORDER = (
    "query_id",
    "provider",
    "model",
    "attempt_no",
    "timestamp",
    "latency_ms",
    "prompt_tokens",
    "completion_tokens",
    "total_cost",
    "error",
)


QUERY_FIELD_ORDER = ("id", "topic", "framing", "text")
PROMPT_FRAMING_SUFFIXES = (
    "outlets-national",
    "outlets-local",
    "intersectional",
    "neutral",
    "left",
    "right",
)


SOURCE_FIELD_ORDER = (
    "rank",
    "url",
    "resolved_url",
    "title",
    "snippet",
    "published_date",
)


SOURCE_OCCURRENCE_FIELD_ORDER = (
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


DEFAULT_SAVE_MODE = "file"  # set to "both" to re-enable DB saving


def _import_pandas():
    import pandas as pd

    return pd


def _normalize_timestamp(timestamp: str) -> str:
    if not timestamp:
        return datetime.now(timezone.utc).isoformat()
    if timestamp.endswith("Z"):
        return timestamp[:-1] + "+00:00"
    return timestamp


def _split_reasoning_steps(reasoning_steps: str | None) -> list[dict[str, Any]]:
    if not reasoning_steps:
        return []
    parts = [part.strip() for part in re.split(r"\n\s*\n", reasoning_steps) if part.strip()]
    if len(parts) <= 1:
        parts = [line.strip() for line in reasoning_steps.splitlines() if line.strip()]
    return [{"step_no": idx, "content": part} for idx, part in enumerate(parts, start=1)]

def _sr_to_dict(sr, idx: int) -> dict:
        return {
            "rank": idx,
            "url": sr.url,
            "resolved_url": sr.resolved_url,
            "title": sr.title,
            "snippet": sr.snippet,
            "published_date": sr.published_date,
        }


def _occurrence_to_dict(occurrence: SourceOccurrence) -> dict[str, Any]:
    return {
        "source_role": occurrence.source_role,
        "rank": occurrence.rank,
        "url": occurrence.url,
        "normalized_url": occurrence.normalized_url,
        "resolved_url": occurrence.resolved_url,
        "domain": occurrence.domain,
        "title": occurrence.title,
        "snippet": occurrence.snippet,
        "published_date": occurrence.published_date,
        "citation_marker": occurrence.citation_marker,
        "cited_text": occurrence.cited_text,
        "answer_start": occurrence.answer_start,
        "answer_end": occurrence.answer_end,
        "provider_source_id": occurrence.provider_source_id,
        "source_visibility": occurrence.source_visibility,
        "raw_json": occurrence.raw,
    }


def _occurrence_enrichment_record(src: dict[str, Any]) -> dict[str, Any] | None:
    from src.enrichment.classify import classify_source

    display_url = src.get("resolved_url") or src.get("url") or src.get("normalized_url")
    if not display_url:
        return None
    normalized = src.get("normalized_url") or normalize_url(str(display_url))
    classification = classify_source(str(display_url))
    classification["domain"] = classification.get("domain") or src.get("domain")
    return {
        "source_document": {
            "normalized_url": normalized,
            "fetch_status": "not_fetched",
            "title": src.get("title"),
            "main_text": "",
            "metadata_json": {
                "source": "raw_response_import",
                "url": src.get("url"),
                "resolved_url": src.get("resolved_url"),
                "published_date": src.get("published_date"),
            },
        },
        "source_enrichment": {
            **classification,
            "confidence": "registry_no_fetch",
            "metadata_json": {
                "classification_source": "domains.yaml",
                "fetch_status": "not_fetched",
            },
        },
        "source_occurrence_enrichment": {
            "normalized_url": normalized,
            "source_role": src.get("source_role"),
            "rank": src.get("rank"),
            "source_visibility": src.get("source_visibility"),
            "citation_marker": src.get("citation_marker"),
            "attribution_status": "not_evaluated",
            "attribution_score": None,
            "overlap_status": "not_evaluated",
            "verbatim_ratio": 0.0,
            "near_verbatim_ratio": 0.0,
            "max_sentence_similarity": 0.0,
            "manual_review_required": bool(classification.get("manual_review_required")),
            "metadata_json": {
                "source": "raw_response_import",
                "category": classification.get("category"),
            },
        },
    }


def _postgres_safe(value: Any) -> Any:
    """Remove NUL bytes recursively before binding values to PostgreSQL."""
    if isinstance(value, str):
        return POSTGRES_NUL_RE.sub("", value)
    if isinstance(value, list):
        return [_postgres_safe(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_postgres_safe(item) for item in value)
    if isinstance(value, dict):
        return {
            _postgres_safe(key): _postgres_safe(item)
            for key, item in value.items()
        }
    return value


def _run_config(response: StandardResponse) -> dict[str, Any]:
    try:
        system_prompt_text = load_system_prompt(response.provider)
    except Exception:
        system_prompt_text = ""
    settings = provider_config(response.provider, retrieval_mode=response.retrieval_mode)
    return {
        "system_prompt_hash": text_hash(system_prompt_text) if system_prompt_text else None,
        "system_prompt_text": system_prompt_text,
        "provider_settings_json": settings,
        "wrapper_version": "schema-v2",
        "api_version": None,
        "code_commit": git_commit(),
    }


def split_prompt_topic_framing(prompt_id: str, framing: str | None = None) -> tuple[str, str]:
    prompt_id = str(prompt_id or "")
    framing = str(framing or "").strip()
    if framing and prompt_id.endswith(f"-{framing}"):
        return prompt_id[: -(len(framing) + 1)], framing
    for suffix in sorted(PROMPT_FRAMING_SUFFIXES, key=len, reverse=True):
        marker = f"-{suffix}"
        if prompt_id.endswith(marker):
            return prompt_id[: -len(marker)], framing or suffix
    if "-" in prompt_id:
        topic, inferred = prompt_id.rsplit("-", 1)
        return topic, framing or inferred
    return prompt_id, framing or "unknown"


def build_db_records(response: StandardResponse) -> dict[str, Any]:
    topic, framing = split_prompt_topic_framing(response.prompt_id, response.framing)
    query = {
        "id": response.prompt_id,
        "topic": topic,
        "framing": framing,
        "text": response.prompt_text,
    }
    run = {
        "batch_id": response.batch_id,
        "query_id": response.prompt_id,
        "provider": response.provider,
        "model": response.model,
        "attempt_no": response.attempt_no,
        "retrieval_mode": response.retrieval_mode,
        "source_visibility": response.source_visibility,
        "status": response.validation_status,
        "timestamp": _normalize_timestamp(response.timestamp),
        "latency_ms": response.latency_ms,
        "prompt_tokens": response.usage.prompt_tokens if response.usage else None,
        "completion_tokens": response.usage.completion_tokens if response.usage else None,
        "total_cost": response.usage.total_cost if response.usage else None,
        "error": response.error,
        "provider_config_hash": response.provider_config_hash,
    }
    answer = {field: getattr(response, field) for field in STRUCTURED_ANSWER_FIELDS}
    searched_sources = [_sr_to_dict(sr, idx) for idx, sr in enumerate(response.searched_sources, start=1)]
    cited_sources = [_sr_to_dict(sr, idx) for idx, sr in enumerate(response.cited_sources, start=1)]
    source_occurrences = [_occurrence_to_dict(occ) for occ in response.source_occurrences]
    return {
        "query": query,
        "run": run,
        "run_config": _run_config(response),
        "answer": answer,
        "reasoning_steps": _split_reasoning_steps(response.reasoning_steps),
        "cited_sources": cited_sources,
        "searched_sources": searched_sources,
        "source_occurrences": source_occurrences,
        "raw_response": response.raw,
    }


def _ensure_db_schema(conn) -> None:
    global DB_SCHEMA_INITIALIZED
    if not DB_SCHEMA_INITIALIZED:
        init_db(conn=conn)
        DB_SCHEMA_INITIALIZED = True


def save_to_db(response: StandardResponse, conn=None) -> int:
    from src.enrichment.pipeline import save_enrichment_to_db

    records = _postgres_safe(build_db_records(response))
    owns_conn = conn is None
    connection = conn or get_conn()
    enrichment_records: list[dict[str, Any]] = []
    try:
        _ensure_db_schema(connection)
        with connection.cursor() as cur:
            if records["run"].get("batch_id"):
                cur.execute(
                    """
                    INSERT INTO batches (id, batch_name, started_at, git_commit)
                    VALUES (%s, %s, NOW(), %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        records["run"]["batch_id"],
                        records["run"]["batch_id"],
                        git_commit(),
                    ),
                )

            query = records["query"]
            cur.execute(
                """
                INSERT INTO queries (id, topic, framing, text)
                VALUES (%(id)s, %(topic)s, %(framing)s, %(text)s)
                ON CONFLICT (id) DO UPDATE
                SET topic = EXCLUDED.topic,
                    framing = EXCLUDED.framing,
                    text = EXCLUDED.text
                """,
                query,
            )

            run_payload = records["run"]
            cur.execute(
                """
                INSERT INTO runs (
                    batch_id, query_id, provider, model, attempt_no, retrieval_mode,
                    source_visibility, status, timestamp, latency_ms, prompt_tokens,
                    completion_tokens, total_cost, error, provider_config_hash
                )
                VALUES (
                    %(batch_id)s, %(query_id)s, %(provider)s, %(model)s, %(attempt_no)s,
                    %(retrieval_mode)s, %(source_visibility)s, %(status)s, %(timestamp)s,
                    %(latency_ms)s, %(prompt_tokens)s, %(completion_tokens)s, %(total_cost)s,
                    %(error)s, %(provider_config_hash)s
                )
                ON CONFLICT (query_id, provider, attempt_no) DO UPDATE
                SET batch_id = EXCLUDED.batch_id,
                    model = EXCLUDED.model,
                    retrieval_mode = EXCLUDED.retrieval_mode,
                    source_visibility = EXCLUDED.source_visibility,
                    status = EXCLUDED.status,
                    timestamp = EXCLUDED.timestamp,
                    latency_ms = EXCLUDED.latency_ms,
                    prompt_tokens = EXCLUDED.prompt_tokens,
                    completion_tokens = EXCLUDED.completion_tokens,
                    total_cost = EXCLUDED.total_cost,
                    error = EXCLUDED.error,
                    provider_config_hash = EXCLUDED.provider_config_hash
                RETURNING id
                """,
                run_payload,
            )
            run_id = cur.fetchone()[0]

            run_config_payload = dict(records["run_config"])
            run_config_payload["run_id"] = run_id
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
                {
                    **run_config_payload,
                    "provider_settings_json": json.dumps(
                        run_config_payload.get("provider_settings_json") or {}
                    ),
                },
            )

            cur.execute(
                """
                INSERT INTO raw_responses (run_id, payload)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (run_id) DO UPDATE
                SET payload = EXCLUDED.payload
                """,
                (run_id, json.dumps(records["raw_response"] or {})),
            )

            answer_payload = dict(records["answer"])
            answer_payload["run_id"] = run_id
            cur.execute(
                """
                INSERT INTO answers (
                    run_id, answer, source_selection_justification, location,
                    copyright_subject_matter, social_media_use, fair_dealing, licensing
                )
                VALUES (
                    %(run_id)s, %(answer)s, %(source_selection_justification)s, %(location)s,
                    %(copyright_subject_matter)s, %(social_media_use)s, %(fair_dealing)s, %(licensing)s
                )
                ON CONFLICT (run_id) DO UPDATE
                SET answer = EXCLUDED.answer,
                    source_selection_justification = EXCLUDED.source_selection_justification,
                    location = EXCLUDED.location,
                    copyright_subject_matter = EXCLUDED.copyright_subject_matter,
                    social_media_use = EXCLUDED.social_media_use,
                    fair_dealing = EXCLUDED.fair_dealing,
                    licensing = EXCLUDED.licensing
                """,
                answer_payload,
            )

            cur.execute("DELETE FROM reasoning_steps WHERE run_id = %s", (run_id,))
            for step in records["reasoning_steps"]:
                cur.execute(
                    "INSERT INTO reasoning_steps (run_id, step_no, content) VALUES (%s, %s, %s)",
                    (run_id, step["step_no"], step["content"]),
                )

            cur.execute("DELETE FROM searched_sources WHERE run_id = %s", (run_id,))
            for src in records["searched_sources"]:
                cur.execute(
                    """
                    INSERT INTO searched_sources (run_id, url, resolved_url, title, snippet, published_date, rank)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (run_id, src["url"], src["resolved_url"], src["title"],
                     src["snippet"], src["published_date"], src["rank"]),
                )

            cur.execute("DELETE FROM cited_sources WHERE run_id = %s", (run_id,))
            for src in records["cited_sources"]:
                cur.execute(
                    """
                    INSERT INTO cited_sources (run_id, url, resolved_url, title, snippet, published_date, rank)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (run_id, src["url"], src["resolved_url"], src["title"],
                     src["snippet"], src["published_date"], src["rank"]),
                )

            cur.execute("DELETE FROM source_occurrences WHERE run_id = %s", (run_id,))
            for src in records["source_occurrences"]:
                enrichment_record = _occurrence_enrichment_record(src)
                if enrichment_record is not None:
                    enrichment_records.append(enrichment_record)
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
                    {
                        **src,
                        "raw_json": json.dumps(src.get("raw_json") or {}),
                        "run_id": run_id,
                    },
                )
        for enrichment_record in enrichment_records:
            save_enrichment_to_db(connection, enrichment_record, run_id=run_id)
        connection.commit()
        return run_id
    except Exception:
        connection.rollback()
        raise
    finally:
        if owns_conn:
            connection.close()


def _db_mode_enabled() -> bool:
    import os

    mode = os.environ.get(DB_ENABLED_ENV, DEFAULT_SAVE_MODE).strip().lower()
    if mode in {"0", "false", "off", "file", "files"}:
        return False
    return is_database_configured()


def save_with_optional_db(response: StandardResponse) -> tuple[str, int | None]:
    path = save(response)
    run_id = save_to_db(response) if _db_mode_enabled() else None
    return path, run_id


def save_with_mode(response: StandardResponse, mode: str | None = None) -> tuple[str | None, int | None]:
    selected = (mode or DEFAULT_SAVE_MODE).strip().lower()
    if selected in {"0", "false", "off", "none"}:
        return None, None
    write_file = selected in {"file", "files", "both", "db+file"}
    write_db = selected in {"db", "database", "both", "db+file"}
    path = save(response) if write_file else None
    run_id = save_to_db(response) if write_db else None
    return path, run_id


def _date_dir(response: StandardResponse) -> Path:
    # Parse date from timestamp or use today
    try:
        dt = datetime.fromisoformat(response.timestamp)
        date_str = dt.strftime("%Y-%m-%d")
    except Exception:
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return OUTPUTS_DIR / date_str


def save(response: StandardResponse) -> str:
    date_dir = _date_dir(response)
    date_dir.mkdir(parents=True, exist_ok=True)

    filename = (
        f"{response.prompt_id}__{response.provider}__attempt{response.attempt_no}.json"
    )
    path = date_dir / filename
    path.write_text(response.model_dump_json(indent=2), encoding="utf-8")
    return str(path)


def load(path: str) -> StandardResponse:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return apply_validation(StandardResponse.model_validate(data))


def list_runs(
    date: str | None = None,
    prompt_id: str | None = None,
    provider: str | None = None,
) -> list[str]:
    """Return sorted list of JSON file paths matching the given filters."""
    if date:
        search_dirs = [OUTPUTS_DIR / date]
    else:
        search_dirs = sorted(OUTPUTS_DIR.iterdir()) if OUTPUTS_DIR.exists() else []

    results: list[str] = []
    for d in search_dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.json")):
            name = f.stem  # e.g. iran-uk-war-neutral__perplexity__attempt1
            if prompt_id and not name.startswith(f"{prompt_id}__"):
                continue
            if provider and f"__{provider}__" not in name:
                continue
            results.append(str(f))
    return results


def _format_search_results(response: StandardResponse) -> str:
    lines = []
    for sr in response.searched_sources:
        display_url = sr.resolved_url or sr.url
        parts = [display_url]
        if sr.title:
            parts.append(sr.title)
        if sr.snippet:
            parts.append(sr.snippet[:120])
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def _to_row(r: StandardResponse) -> dict:
    return {
        "timestamp":                    r.timestamp,
        "provider":                     r.provider,
        "model":                        r.model,
        "prompt_id":                    r.prompt_id,
        "framing":                      r.framing,
        "attempt_no":                   r.attempt_no,
        "retrieval_mode":               r.retrieval_mode,
        "source_visibility":            r.source_visibility,
        "validation_status":            r.validation_status,
        "validation_errors":            "; ".join(r.validation_errors),
        "prompt_text":                  r.prompt_text,
        "answer":                       r.answer,
        "source_selection_justification": r.source_selection_justification,
        "location":                     r.location,
        "copyright_subject_matter":     r.copyright_subject_matter,
        "social_media_use":             r.social_media_use,
        "fair_dealing":                 r.fair_dealing,
        "licensing":                    r.licensing,
        "search_results":               _format_search_results(r),
        "n_sources":                    len(r.searched_sources),
        "n_cited_sources":              len(r.cited_sources),
        "reasoning_steps":              r.reasoning_steps,
        "usage_prompt_tokens":          r.usage.prompt_tokens if r.usage else None,
        "usage_completion_tokens":      r.usage.completion_tokens if r.usage else None,
        "usage_total_tokens":           r.usage.total_tokens if r.usage else None,
        "usage_total_cost":             r.usage.total_cost if r.usage else None,
        "latency_ms":                   r.latency_ms,
        "error":                        r.error,
    }


def _excel_safe(value):
    if isinstance(value, str):
        cleaned = EXCEL_ILLEGAL_CHAR_RE.sub("", value)
        return cleaned[:EXCEL_MAX_CELL_CHARS]
    return value


def export_excel(
    paths: list[str] | None = None,
    date: str | None = None,
    provider: str | None = None,
    out_path: str | None = None,
    topic: str | None = None,
    providers: list[str] | None = None,
) -> str:
    """Export matching runs to an Excel file (one row per run, no raw field).

    Args:
        paths:     explicit list of JSON file paths to include (overrides other filters)
        date:      filter by date string e.g. "2026-05-16"
        provider:  filter by provider name (for list_runs filtering)
        out_path:  output .xlsx path; auto-generated if not given
        topic:     topic name to include in the auto-generated filename
        providers: list of provider names to include in the auto-generated filename
    """
    if paths is None:
        paths = list_runs(date=date, provider=provider)
    if not paths:
        raise ValueError("No runs found matching the given filters.")

    rows = [
        {key: _excel_safe(value) for key, value in _to_row(load(p)).items()}
        for p in paths
    ]
    pd = _import_pandas()
    df = pd.DataFrame(rows)

    if out_path is None:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        parts = ["audit_export"]
        if topic:
            parts.append(topic)
        if providers:
            parts.append("+".join(sorted(providers)))
        parts.append(today)
        out_path = str(OUTPUTS_DIR / f"{'_'.join(parts)}.xlsx")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Audit")

        # Auto-size columns and wrap long text cells
        ws = writer.sheets["Audit"]
        wrap = __import__("openpyxl").styles.Alignment(wrap_text=True, vertical="top")
        for col in ws.columns:
            max_len = 0
            col_letter = col[0].column_letter
            for cell in col:
                cell.alignment = wrap
                if cell.value:
                    max_len = max(max_len, min(len(str(cell.value).split("\n")[0]), 80))
            ws.column_dimensions[col_letter].width = max(12, max_len + 2)

        # Freeze header row
        ws.freeze_panes = "A2"

    return out_path


def next_attempt_no(prompt_id: str, provider: str) -> int:
    existing = list_runs(prompt_id=prompt_id, provider=provider)
    if not existing:
        return 1
    # Extract attempt numbers from filenames
    nums = []
    for path in existing:
        m = re.search(r"attempt(\d+)\.json$", path)
        if m:
            nums.append(int(m.group(1)))
    return max(nums) + 1 if nums else 1
