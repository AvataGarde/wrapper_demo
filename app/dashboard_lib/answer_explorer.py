from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd

from app.dashboard_lib.package_loader import BatchScope, DashboardPackage, PROJECT_ROOT
from src.enrichment.classify import classify_source


FRAMING_ORDER = ("neutral", "left", "right", "outlets-national", "outlets-local")
SOURCE_ROLES = ("cited", "searched")


@dataclass(frozen=True)
class AnswerRecord:
    run_key: str
    package: str
    week: str
    collection: str
    batch_name: str
    provider: str
    prompt_id: str
    topic: str
    framing: str
    prompt_text: str
    repeat_index: int
    attempt_no: int
    status: str
    path: str
    model: str
    timestamp: str
    retrieval_mode: str
    answer: str
    source_selection_justification: str
    n_cited: int
    n_searched: int
    errors: tuple[str, ...]
    sources: tuple[dict[str, Any], ...]


def split_topic_framing(prompt_id: str, framing: str | None = None) -> tuple[str, str]:
    prompt_id = str(prompt_id or "")
    framing = str(framing or "").strip()
    if framing and prompt_id.endswith(f"-{framing}"):
        return prompt_id[: -(len(framing) + 1)], framing
    for candidate in sorted(FRAMING_ORDER, key=len, reverse=True):
        suffix = f"-{candidate}"
        if prompt_id.endswith(suffix):
            return prompt_id[: -len(suffix)], candidate
    if "-" in prompt_id:
        topic, guessed = prompt_id.rsplit("-", 1)
        return topic, framing or guessed
    return prompt_id, framing or "unknown"


def _int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "" or (isinstance(value, float) and math.isnan(value)):
            return default
        return int(float(value))
    except Exception:
        return default


def _string(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value)


def _domain_from_url(value: str) -> str:
    parsed = urlparse(value or "")
    host = parsed.netloc or parsed.path.split("/")[0]
    return host.lower().removeprefix("www.")


def _classification_for_source(url: str, domain: str) -> dict[str, Any]:
    target = url or domain
    if not target:
        return {}
    try:
        return classify_source(target)
    except Exception:
        return {}


def _path_name(value: str | Path) -> str:
    return str(value or "").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


def resolve_run_path(raw_path: str | Path, batch_name: str = "", project_root: Path = PROJECT_ROOT) -> Path:
    raw = str(raw_path or "")
    if raw:
        candidate = Path(raw)
        if candidate.exists():
            return candidate

    normalized = raw.replace("\\", "/")
    filename = _path_name(normalized)
    if not filename:
        return Path(raw)

    dates: list[str] = []
    parts = normalized.split("/")
    for index, part in enumerate(parts[:-1]):
        if part == "outputs" and index + 1 < len(parts):
            dates.append(parts[index + 1])
    for token in batch_name.split("-"):
        if len(token) == 10 and token.count("-") == 2:
            dates.append(token)
    if batch_name.startswith("phase3-"):
        maybe_date = batch_name.removeprefix("phase3-")[:10]
        if maybe_date.count("-") == 2:
            dates.append(maybe_date)

    for date in dict.fromkeys(dates):
        candidate = project_root / "outputs" / date / filename
        if candidate.exists():
            return candidate

    outputs = project_root / "outputs"
    if outputs.exists():
        for candidate in outputs.glob(f"*/{filename}"):
            if candidate.exists():
                return candidate
    return project_root / "outputs" / filename


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return json.loads(path.read_text(encoding="utf-8-sig"))


def _load_batch_manifest(batch_name: str, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return _load_json(project_root / "outputs" / "batches" / f"{batch_name}.json")


def _repeat_lookup_from_sources(package: DashboardPackage) -> dict[tuple[str, str, str, int], int]:
    csv_path = package.root / "data" / "source_category" / "source_occurrences_all.csv"
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return {}
    columns = ["batch_name", "provider", "prompt_id", "attempt_no", "repeat_index"]
    try:
        df = pd.read_csv(csv_path, usecols=columns)
    except Exception:
        return {}
    lookup: dict[tuple[str, str, str, int], int] = {}
    for row in df.dropna(subset=["batch_name", "provider", "prompt_id", "attempt_no"]).itertuples(index=False):
        key = (
            str(row.batch_name),
            str(row.provider),
            str(row.prompt_id),
            _int(row.attempt_no),
        )
        lookup.setdefault(key, _int(row.repeat_index))
    return lookup


def _fallback_repeat_lookup(scope: BatchScope, jobs: list[dict[str, Any]]) -> dict[tuple[str, str, str, int], int]:
    logical = list(scope.logical_repeats) or list(range(scope.repeat_start, scope.repeat_start + 99))
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for job in jobs:
        grouped[(str(job.get("provider") or ""), str(job.get("prompt_id") or ""))].append(job)

    lookup: dict[tuple[str, str, str, int], int] = {}
    for (provider, prompt_id), group in grouped.items():
        for index, job in enumerate(sorted(group, key=lambda item: _int(item.get("attempt_no")))):
            repeat_index = logical[min(index, len(logical) - 1)] if logical else scope.repeat_start + index
            lookup[(scope.batch_name, provider, prompt_id, _int(job.get("attempt_no")))] = repeat_index
    return lookup


def _source_rows_from_raw(raw: dict[str, Any]) -> list[dict[str, Any]]:
    occurrence_rows = raw.get("source_occurrences")
    if isinstance(occurrence_rows, list) and occurrence_rows:
        return [dict(item) for item in occurrence_rows if isinstance(item, dict)]

    rows: list[dict[str, Any]] = []
    for role in SOURCE_ROLES:
        key = f"{role}_sources"
        for rank, item in enumerate(raw.get(key) or [], start=1):
            if not isinstance(item, dict):
                continue
            row = dict(item)
            row.setdefault("source_role", role)
            row.setdefault("rank", rank)
            rows.append(row)
    return rows


def _source_row(row: dict[str, Any], *, record_key: str, role_hint: str = "") -> dict[str, Any]:
    url = _string(row.get("resolved_url") or row.get("url") or row.get("normalized_url"))
    title = _string(row.get("title")) or "(untitled source)"
    source_role = _string(row.get("source_role") or role_hint or "source")
    domain = _string(row.get("domain")) or _domain_from_url(url)
    classification = _classification_for_source(url, domain)
    category = _string(row.get("category")) or _string(classification.get("category")) or "other"
    publisher = _string(row.get("publisher")) or _string(classification.get("publisher"))
    snapshot_path = _string(
        row.get("snapshot_path")
        or row.get("screenshot_path")
        or row.get("snapshot")
        or row.get("screenshot")
    )
    return {
        "record_key": record_key,
        "source_role": source_role,
        "rank": _int(row.get("rank")),
        "title": title,
        "website": domain,
        "domain": domain,
        "url": url,
        "normalized_url": _string(row.get("normalized_url") or url),
        "snippet": _string(row.get("snippet")),
        "published_date": _string(row.get("published_date")),
        "citation_marker": _string(row.get("citation_marker")),
        "cited_text": _string(row.get("cited_text")),
        "category": category,
        "publisher": publisher,
        "snapshot_path": snapshot_path,
        "snapshot_available": bool(snapshot_path),
    }


def _record_from_job(
    package: DashboardPackage,
    scope: BatchScope,
    job: dict[str, Any],
    repeat_lookup: dict[tuple[str, str, str, int], int],
    project_root: Path,
) -> AnswerRecord | None:
    provider = _string(job.get("provider"))
    prompt_id = _string(job.get("prompt_id") or (job.get("prompt") or {}).get("id"))
    attempt_no = _int(job.get("attempt_no"))
    key = (scope.batch_name, provider, prompt_id, attempt_no)
    repeat_index = repeat_lookup.get(key, scope.repeat_start)
    path = resolve_run_path(_string(job.get("path")), scope.batch_name, project_root)
    raw = _load_json(path)
    if not raw and not job.get("path"):
        return None

    prompt = job.get("prompt") or {}
    framing = _string(raw.get("framing") or prompt.get("framing"))
    topic = _string(prompt.get("topic"))
    fallback_topic, fallback_framing = split_topic_framing(prompt_id, framing)
    topic = topic or fallback_topic
    framing = framing or fallback_framing
    prompt_text = _string(raw.get("prompt_text") or prompt.get("text"))
    answer = _string(raw.get("answer"))
    record_key = f"{package.name}|{scope.batch_name}|{provider}|{prompt_id}|{attempt_no}"
    sources = tuple(_source_row(row, record_key=record_key) for row in _source_rows_from_raw(raw))
    cited_count = sum(1 for row in sources if row.get("source_role") == "cited") or _int(job.get("n_cited"))
    searched_count = sum(1 for row in sources if row.get("source_role") == "searched") or _int(job.get("n_searched"))
    errors = tuple(_string(error) for error in job.get("errors") or [])

    return AnswerRecord(
        run_key=record_key,
        package=package.name,
        week=package.period_label,
        collection=package.week.collection_label,
        batch_name=scope.batch_name,
        provider=provider,
        prompt_id=prompt_id,
        topic=topic,
        framing=framing,
        prompt_text=prompt_text,
        repeat_index=repeat_index,
        attempt_no=attempt_no,
        status=_string(job.get("status") or raw.get("validation_status")),
        path=str(path),
        model=_string(raw.get("model")),
        timestamp=_string(raw.get("timestamp") or job.get("timestamp")),
        retrieval_mode=_string(raw.get("retrieval_mode") or job.get("retrieval_mode")),
        answer=answer,
        source_selection_justification=_string(raw.get("source_selection_justification")),
        n_cited=cited_count,
        n_searched=searched_count,
        errors=errors,
        sources=sources,
    )


def load_answer_records(package: DashboardPackage, project_root: Path = PROJECT_ROOT) -> list[AnswerRecord]:
    repeat_lookup = _repeat_lookup_from_sources(package)
    records: list[AnswerRecord] = []
    for scope in package.batch_scope:
        manifest = _load_batch_manifest(scope.batch_name, project_root)
        jobs = [dict(job) for job in manifest.get("jobs") or [] if isinstance(job, dict)]
        fallback_lookup = _fallback_repeat_lookup(scope, jobs)
        scoped_lookup = dict(fallback_lookup)
        scoped_lookup.update(repeat_lookup)
        for job in jobs:
            record = _record_from_job(package, scope, job, scoped_lookup, project_root)
            if record is not None:
                records.append(record)
    return records


def records_dataframe(records: list[AnswerRecord]) -> pd.DataFrame:
    rows = []
    for record in records:
        rows.append(
            {
                "run_key": record.run_key,
                "week": record.week,
                "collection": record.collection,
                "batch_name": record.batch_name,
                "provider": record.provider,
                "topic": record.topic,
                "framing": record.framing,
                "prompt_id": record.prompt_id,
                "prompt_text": record.prompt_text,
                "repeat_index": record.repeat_index,
                "attempt_no": record.attempt_no,
                "status": record.status,
                "model": record.model,
                "timestamp": record.timestamp,
                "retrieval_mode": record.retrieval_mode,
                "n_cited": record.n_cited,
                "n_searched": record.n_searched,
                "answer_chars": len(record.answer),
                "answer_preview": record.answer[:220].replace("\n", " "),
                "path": record.path,
            }
        )
    return pd.DataFrame(rows)


def sources_dataframe(records: list[AnswerRecord]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for record in records:
        for source in record.sources:
            source_row = {
                "run_key": record.run_key,
                "provider": record.provider,
                "topic": record.topic,
                "framing": record.framing,
                "prompt_id": record.prompt_id,
                "repeat_index": record.repeat_index,
                "attempt_no": record.attempt_no,
            }
            source_row.update(source)
            rows.append(source_row)
    return pd.DataFrame(rows)


def metadata_csv(records: list[AnswerRecord]) -> bytes:
    return records_dataframe(records).to_csv(index=False).encode("utf-8")


def records_jsonl(records: list[AnswerRecord]) -> bytes:
    lines = []
    for record in records:
        lines.append(
            json.dumps(
                {
                    "run_key": record.run_key,
                    "week": record.week,
                    "collection": record.collection,
                    "batch_name": record.batch_name,
                    "provider": record.provider,
                    "topic": record.topic,
                    "framing": record.framing,
                    "prompt_id": record.prompt_id,
                    "prompt_text": record.prompt_text,
                    "repeat_index": record.repeat_index,
                    "attempt_no": record.attempt_no,
                    "status": record.status,
                    "model": record.model,
                    "timestamp": record.timestamp,
                    "retrieval_mode": record.retrieval_mode,
                    "answer": record.answer,
                    "source_selection_justification": record.source_selection_justification,
                    "n_cited": record.n_cited,
                    "n_searched": record.n_searched,
                    "errors": list(record.errors),
                    "sources": list(record.sources),
                    "path": record.path,
                },
                ensure_ascii=False,
            )
        )
    return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")


def record_by_key(records: list[AnswerRecord], run_key: str) -> AnswerRecord | None:
    for record in records:
        if record.run_key == run_key:
            return record
    return records[0] if records else None
