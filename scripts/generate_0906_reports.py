#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from itertools import combinations
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.analysis.diversity import effective_number, hhi, jaccard, shannon_entropy
from src.cost_estimation import load_cost_profile
from src.domains import extract_domain, get_metadata, is_internal_source
from src.enrichment.jsonl import dumps_jsonl, iter_jsonl
from src.schema import Search_Result, StandardResponse, normalize_url
from src.storage import load
from src.wrapper import PROVIDERS

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
DEFAULT_OUT_DIR = OUTPUTS_DIR / "9_6_2026_report"
DEFAULT_COST_PROFILE = "official_week1_2026_06_09"
CHARTS_DIR_FOR_MARKDOWN = DEFAULT_OUT_DIR / "charts"
PROVIDER_ORDER = list(PROVIDERS.keys())
SOURCE_POOLS = ("searched", "cited")
ENRICHMENT_ATTRIBUTES = [
    "fetch_status",
    "license_status",
    "paywall_status",
    "robots_ai_status",
    "tdm_reservation",
    "partner_status",
    "attribution_status",
    "overlap_status",
    "review_risk_level",
    "analysis_text_basis",
]


@dataclass(frozen=True)
class BatchSpec:
    batch_name: str
    repeat_start: int
    enrichment_prefix: str


@dataclass
class RunRecord:
    batch_name: str
    repeat_index: int
    job_index: int
    job: dict[str, Any]
    response: StandardResponse | None
    path: Path | None

    @property
    def provider(self) -> str:
        return self.job.get("provider") or (self.response.provider if self.response else "unknown")

    @property
    def prompt_id(self) -> str:
        return self.job.get("prompt_id") or (self.response.prompt_id if self.response else "")

    @property
    def attempt_no(self) -> int | None:
        value = self.job.get("attempt_no")
        try:
            return int(value)
        except Exception:
            return self.response.attempt_no if self.response else None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate consolidated 4-repeat Week-1 reports.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--cost-profile", default=DEFAULT_COST_PROFILE)
    parser.add_argument(
        "--batch",
        action="append",
        nargs=3,
        metavar=("BATCH_NAME", "REPEAT_START", "ENRICHMENT_PREFIX"),
        help=(
            "Batch scope. May be repeated. Default combines phase3-2026-06-08 "
            "repeat_start=1 and phase3-2026-06-09-r4 repeat_start=4."
        ),
    )
    return parser.parse_args()


def default_batch_specs() -> list[BatchSpec]:
    return [
        BatchSpec("phase3-2026-06-08", 1, "phase3-2026-06-08"),
        BatchSpec("phase3-2026-06-09-r4", 4, "phase3-2026-06-09-r4"),
    ]


def logical_repeat_index(job_position: int, jobs_per_repeat: int, repeat_start: int) -> int:
    if job_position < 1:
        raise ValueError("job_position is 1-based and must be >= 1")
    if jobs_per_repeat < 1:
        raise ValueError("jobs_per_repeat must be >= 1")
    return repeat_start + ((job_position - 1) // jobs_per_repeat)


def jaccard_score(left: Iterable[str], right: Iterable[str]) -> float:
    return jaccard(left, right)


def tv_distance(left: Counter, right: Counter) -> float:
    total_left = sum(left.values())
    total_right = sum(right.values())
    if not total_left and not total_right:
        return 0.0
    if not total_left or not total_right:
        return 1.0
    keys = set(left) | set(right)
    return 0.5 * sum(
        abs((left.get(key, 0) / total_left) - (right.get(key, 0) / total_right))
        for key in keys
    )


def pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.{digits}f}%"


def fmt_float(value: float | int | None, digits: int = 3) -> str:
    if value is None:
        return "-"
    if isinstance(value, int):
        return str(value)
    return f"{value:.{digits}f}"


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def seconds_between(start: str | None, end: str | None) -> float | None:
    start_dt = parse_dt(start)
    end_dt = parse_dt(end)
    if not start_dt or not end_dt:
        return None
    return max((end_dt - start_dt).total_seconds(), 0.0)


def human_duration(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    seconds = int(round(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def ensure_dirs(out_dir: Path) -> dict[str, Path]:
    dirs = {
        "root": out_dir,
        "data": out_dir / "data",
        "charts": out_dir / "charts",
        "reports": out_dir / "reports",
        "source_and_enrichment": out_dir / "source_and_enrichment",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def remove_deprecated_report_artifacts(dirs: dict[str, Path]) -> None:
    for path in [
        dirs["charts"] / "cost_by_provider_repeat.png",
        dirs["data"] / "collection_cost_by_provider_repeat.csv",
    ]:
        if path.exists():
            path.unlink()


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_matrix_csv(
    path: Path,
    row_name: str,
    rows: dict[str, Counter],
    ordered_columns: list[str] | None = None,
) -> list[str]:
    columns = ordered_columns or sorted(
        {key for counter in rows.values() for key in counter},
        key=lambda value: -sum(counter.get(value, 0) for counter in rows.values()),
    )
    fieldnames = [row_name] + columns + ["total"]
    table_rows = []
    for row_key, counter in rows.items():
        row = {row_name: row_key}
        for column in columns:
            row[column] = counter.get(column, 0)
        row["total"] = sum(counter.values())
        table_rows.append(row)
    write_csv(path, table_rows, fieldnames=fieldnames)
    return columns


def source_url(source: Search_Result) -> str:
    return source.resolved_url or source.url or ""


def real_source_url(source: Search_Result) -> str:
    url = source_url(source)
    return url if url and not is_internal_source(url) else ""


def metadata_for_url(url: str) -> dict[str, Any]:
    return get_metadata(url) if url else {"category": "other"}


def is_unknown_source_url(url: str) -> bool:
    if not url or is_internal_source(url):
        return False
    meta = get_metadata(url)
    return meta.get("category") == "other" and not meta.get("_matched_via")


def source_rows_for_response(
    response: StandardResponse,
    *,
    batch_name: str,
    repeat_index: int,
    source_role: str,
) -> list[dict[str, Any]]:
    sources = response.searched_sources if source_role == "searched" else response.cited_sources
    rows: list[dict[str, Any]] = []
    for rank, source in enumerate(sources, start=1):
        url = real_source_url(source)
        if not url:
            continue
        domain = extract_domain(url)
        meta = metadata_for_url(url)
        category = meta.get("category", "other")
        rows.append({
            "batch_name": batch_name,
            "repeat_index": repeat_index,
            "attempt_no": response.attempt_no,
            "provider": response.provider,
            "prompt_id": response.prompt_id,
            "framing": response.framing or "",
            "validation_status": response.validation_status,
            "source_role": source_role,
            "rank": rank,
            "url": source.url,
            "resolved_url": source.resolved_url or "",
            "normalized_url": normalize_url(url),
            "domain": domain,
            "title": source.title or "",
            "snippet": source.snippet or "",
            "published_date": source.published_date or "",
            "category": category,
            "publisher": meta.get("publisher", ""),
            "country": meta.get("country", ""),
            "outlet_type": meta.get("outlet_type", ""),
            "local_regional_national": meta.get("local_regional_national", ""),
            "category_confidence": meta.get("confidence", ""),
            "manual_review_required": category == "other" and meta.get("confidence") != "reviewed_other",
            "is_unknown_domain": is_unknown_source_url(url),
            "source_visibility": response.source_visibility,
        })
    return rows


def resolve_manifest_path(raw_path: str | None) -> Path | None:
    """Resolve batch-manifest paths across Windows/Linux project copies."""
    if not raw_path:
        return None
    path = Path(raw_path)
    if path.exists():
        return path

    normalized = str(raw_path).replace("\\", "/")
    lower = normalized.lower()
    marker = "/outputs/"
    if marker in lower:
        suffix = normalized[lower.index(marker) + len(marker):]
        candidate = OUTPUTS_DIR / suffix
        if candidate.exists():
            return candidate
    if lower.startswith("outputs/"):
        candidate = PROJECT_ROOT / normalized
        if candidate.exists():
            return candidate
    return path


def manifest_path_keys(raw_path: str | None) -> set[str]:
    """Return lookup keys for raw and remapped run paths."""
    if not raw_path:
        return set()
    keys = {str(raw_path).lower(), str(raw_path).replace("\\", "/").lower()}
    raw = Path(raw_path)
    keys.add(str(raw.resolve()).lower())
    resolved = resolve_manifest_path(raw_path)
    if resolved is not None:
        keys.add(str(resolved).lower())
        keys.add(str(resolved.resolve()).lower())
    return keys


def load_batch_scope(batch_specs: list[BatchSpec]) -> tuple[list[dict], list[RunRecord], dict[str, dict]]:
    manifests: list[dict] = []
    records: list[RunRecord] = []
    path_map: dict[str, dict] = {}
    for spec in batch_specs:
        manifest_path = OUTPUTS_DIR / "batches" / f"{spec.batch_name}.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifests.append(manifest)
        jobs = manifest.get("jobs", [])
        providers = manifest.get("providers") or sorted({job.get("provider") for job in jobs})
        n_prompts = int(manifest.get("n_prompts") or max(1, len(jobs) // max(1, int(manifest.get("repeat") or 1))))
        jobs_per_repeat = max(1, n_prompts * len(providers))
        for job_position, job in enumerate(jobs, start=1):
            repeat_index = logical_repeat_index(job_position, jobs_per_repeat, spec.repeat_start)
            path = resolve_manifest_path(job.get("path"))
            response = None
            if path and path.exists():
                response = load(str(path))
            record = RunRecord(
                batch_name=spec.batch_name,
                repeat_index=repeat_index,
                job_index=job_position,
                job=job,
                response=response,
                path=path,
            )
            records.append(record)
            if path:
                meta = {
                    "batch_name": spec.batch_name,
                    "repeat_index": repeat_index,
                    "attempt_no": record.attempt_no,
                    "provider": record.provider,
                    "prompt_id": record.prompt_id,
                    "validation_status": job.get("status"),
                }
                for path_key in manifest_path_keys(job.get("path")):
                    path_map[path_key] = meta
                for path_key in manifest_path_keys(str(path)):
                    path_map[path_key] = meta
    return manifests, records, path_map


UNKNOWN_REVIEW_FIELDS = [
    "domain",
    "total_occurrences",
    "searched_occurrences",
    "cited_occurrences",
    "unique_urls",
    "unique_prompts",
    "first_repeat",
    "last_repeat",
    "repeat1",
    "repeat2",
    "repeat3",
    "repeat4",
    "perplexity",
    "openai",
    "gemini",
    "anthropic",
    "top_provider",
    "top_pool",
    "suggested_category",
    "collaborator_category",
    "collaborator_publisher",
    "collaborator_notes",
    "remove",
]


def unknown_domain_rows(source_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in source_rows:
        if not row.get("is_unknown_domain"):
            continue
        domain = str(row["domain"])
        record = grouped.setdefault(domain, {
            "domain": domain,
            "total_occurrences": 0,
            "searched_occurrences": 0,
            "cited_occurrences": 0,
            "unique_urls_set": set(),
            "unique_prompts_set": set(),
            "repeat_counts": Counter(),
            "provider_counts": Counter(),
            "pool_counts": Counter(),
            "first_repeat": int(row["repeat_index"]),
            "last_repeat": int(row["repeat_index"]),
        })
        repeat_index = int(row["repeat_index"])
        source_role = str(row["source_role"])
        provider = str(row["provider"])
        record["total_occurrences"] += 1
        record[f"{source_role}_occurrences"] += 1
        record["unique_urls_set"].add(row.get("normalized_url") or row.get("url") or "")
        record["unique_prompts_set"].add(row.get("prompt_id") or "")
        record["repeat_counts"][repeat_index] += 1
        record["provider_counts"][provider] += 1
        record["pool_counts"][source_role] += 1
        record["first_repeat"] = min(record["first_repeat"], repeat_index)
        record["last_repeat"] = max(record["last_repeat"], repeat_index)

    rows = []
    for record in grouped.values():
        provider_counts = record["provider_counts"]
        pool_counts = record["pool_counts"]
        top_provider = provider_counts.most_common(1)[0][0] if provider_counts else ""
        top_pool = pool_counts.most_common(1)[0][0] if pool_counts else ""
        rows.append({
            "domain": record["domain"],
            "total_occurrences": record["total_occurrences"],
            "searched_occurrences": record["searched_occurrences"],
            "cited_occurrences": record["cited_occurrences"],
            "unique_urls": len({url for url in record["unique_urls_set"] if url}),
            "unique_prompts": len({prompt for prompt in record["unique_prompts_set"] if prompt}),
            "first_repeat": record["first_repeat"],
            "last_repeat": record["last_repeat"],
            "repeat1": record["repeat_counts"].get(1, 0),
            "repeat2": record["repeat_counts"].get(2, 0),
            "repeat3": record["repeat_counts"].get(3, 0),
            "repeat4": record["repeat_counts"].get(4, 0),
            "perplexity": provider_counts.get("perplexity", 0),
            "openai": provider_counts.get("openai", 0),
            "gemini": provider_counts.get("gemini", 0),
            "anthropic": provider_counts.get("anthropic", 0),
            "top_provider": top_provider,
            "top_pool": top_pool,
            "suggested_category": "",
            "collaborator_category": "",
            "collaborator_publisher": "",
            "collaborator_notes": "",
            "remove": "",
        })
    return sorted(rows, key=lambda row: (-int(row["total_occurrences"]), str(row["domain"])))


def add_provenance_to_enrichment_record(
    record: dict[str, Any],
    path_map: dict[str, dict],
    source_role: str,
) -> dict[str, Any]:
    meta = None
    for path_key in manifest_path_keys(record.get("path")):
        meta = path_map.get(path_key)
        if meta:
            break
    enriched = dict(record)
    if meta:
        enriched.update({
            "batch_name": meta["batch_name"],
            "repeat_index": meta["repeat_index"],
            "attempt_no": meta["attempt_no"],
            "run_validation_status": meta.get("validation_status"),
        })
    else:
        enriched.setdefault("batch_name", "")
        enriched.setdefault("repeat_index", "")
        enriched.setdefault("attempt_no", "")
        enriched.setdefault("run_validation_status", "")
    enriched["source_role"] = source_role
    return enriched


def setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.labelsize": 9,
        "figure.dpi": 140,
    })
    return plt


def save_bar_chart(
    path: Path,
    labels: list[str],
    values: list[float],
    *,
    title: str,
    xlabel: str = "count",
    color: str = "#3b6ea8",
) -> None:
    if not labels:
        return
    plt = setup_matplotlib()
    height = max(3.2, 0.34 * len(labels) + 1.2)
    fig, ax = plt.subplots(figsize=(8, height))
    positions = list(range(len(labels)))
    ax.barh(positions, values, color=color)
    ax.set_yticks(positions, labels)
    ax.invert_yaxis()
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def save_stacked_percent_chart(
    path: Path,
    rows: dict[str, Counter],
    *,
    title: str,
    max_segments: int = 7,
) -> list[str]:
    if not rows:
        return []
    plt = setup_matplotlib()
    labels = list(rows.keys())
    all_values = Counter()
    for counter in rows.values():
        all_values.update(counter)
    segments = [value for value, _count in all_values.most_common(max_segments)]
    remaining_values = [value for value in all_values if value not in segments]
    if remaining_values:
        segments.append("other_values")

    fig, ax = plt.subplots(figsize=(9, max(3, 0.42 * len(labels) + 1.4)))
    left = [0.0] * len(labels)
    colors = [
        "#4c78a8", "#f58518", "#54a24b", "#e45756", "#72b7b2",
        "#b279a2", "#ff9da6", "#9d755d",
    ]
    for segment_index, segment in enumerate(segments):
        values = []
        for label in labels:
            total = sum(rows[label].values())
            if total == 0:
                values.append(0.0)
            elif segment == "other_values":
                values.append(sum(rows[label].get(value, 0) for value in remaining_values) / total)
            else:
                values.append(rows[label].get(segment, 0) / total)
        ax.barh(
            labels,
            values,
            left=left,
            label=segment,
            color=colors[segment_index % len(colors)],
        )
        left = [base + value for base, value in zip(left, values)]
    ax.set_xlim(0, 1)
    ax.set_xlabel("share")
    ax.set_title(title)
    ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize=8)
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return segments


def official_cost_rows(profile: dict[str, Any], provider_repeat_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    providers = profile.get("providers") or {}
    rows: list[dict[str, Any]] = []
    calls_by_provider = Counter()
    for row in provider_repeat_rows:
        provider = row["provider"]
        calls_by_provider[provider] += int(row["calls"])
    for provider in PROVIDER_ORDER:
        payload = providers.get(provider) or {}
        official_usd = payload.get("total_cost_usd", payload.get("total_cost"))
        if official_usd is None:
            continue
        official_usd = float(official_usd)
        planned_calls = int(payload.get("planned_calls") or calls_by_provider.get(provider, 0))
        rows.append({
            "provider": provider,
            "official_cost_usd": round(official_usd, 6),
            "official_native_cost": payload.get("total_cost_native", ""),
            "official_native_currency": payload.get("native_currency", "USD"),
            "planned_calls": planned_calls,
            "billed_requests_or_searches": payload.get("billed_requests", payload.get("web_search_count", "")),
            "input_tokens_official": payload.get("input_tokens", ""),
            "output_tokens_official": payload.get("output_tokens", ""),
            "official_avg_per_planned_call_usd": round(official_usd / planned_calls, 6) if planned_calls else 0.0,
            "cost_basis": payload.get("cost_basis") or profile.get("cost_basis") or "",
            "notes": "; ".join(profile.get("notes") or []),
        })
    return rows


def public_batch_timing_rows(batch_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "batch_name": row["batch_name"],
            "planned_calls": row["planned_calls"],
            "repeat": row["repeat"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "elapsed": row["elapsed"],
            "tokens": row["tokens"],
        }
        for row in batch_rows
    ]


def public_provider_repeat_rows(provider_repeat_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "repeat_index": row["repeat_index"],
            "provider": row["provider"],
            "ok": row["ok"],
            "partial": row["partial"],
            "failed": row["failed"],
            "pending": row["pending"],
            "calls": row["calls"],
            "tokens": row["tokens"],
            "avg_latency_ms": row["avg_latency_ms"],
        }
        for row in provider_repeat_rows
    ]


def cost_time_tables(
    manifests: list[dict],
    records: list[RunRecord],
    official_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status_counter = Counter(record.job.get("status") or "pending" for record in records)
    cost_total = sum(float(record.job.get("cost") or 0.0) for record in records)
    tokens_total = sum(int(record.job.get("tokens") or 0) for record in records)
    latencies = [float(record.job.get("latency_ms")) for record in records if record.job.get("latency_ms") is not None]
    durations = [seconds_between(manifest.get("started_at"), manifest.get("ended_at")) for manifest in manifests]
    durations = [duration for duration in durations if duration is not None]
    batch_rows = []
    for manifest in manifests:
        jobs = manifest.get("jobs", [])
        duration = seconds_between(manifest.get("started_at"), manifest.get("ended_at"))
        batch_rows.append({
            "batch_name": manifest.get("batch_name"),
            "planned_calls": len(jobs),
            "repeat": manifest.get("repeat"),
            "started_at": manifest.get("started_at"),
            "ended_at": manifest.get("ended_at"),
            "elapsed": human_duration(duration),
            "cost_usd": round(sum(float(job.get("cost") or 0.0) for job in jobs), 6),
            "tokens": sum(int(job.get("tokens") or 0) for job in jobs),
        })

    by_repeat_provider: dict[tuple[int, str], dict[str, Any]] = defaultdict(
        lambda: {"ok": 0, "partial": 0, "failed": 0, "pending": 0, "cost_usd": 0.0, "tokens": 0, "latency_ms": []}
    )
    for record in records:
        key = (record.repeat_index, record.provider)
        bucket = by_repeat_provider[key]
        status = record.job.get("status") or "pending"
        bucket[status] = bucket.get(status, 0) + 1
        bucket["cost_usd"] += float(record.job.get("cost") or 0.0)
        bucket["tokens"] += int(record.job.get("tokens") or 0)
        if record.job.get("latency_ms") is not None:
            bucket["latency_ms"].append(float(record.job["latency_ms"]))

    provider_repeat_rows = []
    for (repeat_index, provider), bucket in sorted(by_repeat_provider.items()):
        lat = bucket["latency_ms"]
        calls = sum(int(bucket.get(status, 0)) for status in ("ok", "partial", "failed", "pending"))
        provider_repeat_rows.append({
            "repeat_index": repeat_index,
            "provider": provider,
            "ok": bucket.get("ok", 0),
            "partial": bucket.get("partial", 0),
            "failed": bucket.get("failed", 0),
            "pending": bucket.get("pending", 0),
            "calls": calls,
            "cost_usd": round(bucket["cost_usd"], 6),
            "tokens": bucket["tokens"],
            "avg_latency_ms": round(mean(lat), 3) if lat else "",
            "avg_cost_per_call": round(bucket["cost_usd"] / calls, 6) if calls else 0.0,
        })

    official_profile = official_profile or {}
    official_rows = official_cost_rows(official_profile, provider_repeat_rows) if official_profile else []
    official_total_usd = sum(float(row["official_cost_usd"]) for row in official_rows)
    wrapper_delta_usd = official_total_usd - cost_total if official_rows else 0.0

    return {
        "status_counter": status_counter,
        "total_cost": official_total_usd if official_rows else cost_total,
        "official_total_cost_usd": official_total_usd if official_rows else None,
        "wrapper_estimated_total_cost_usd": cost_total,
        "official_minus_wrapper_delta_usd": wrapper_delta_usd if official_rows else None,
        "official_to_wrapper_ratio": (official_total_usd / cost_total) if official_rows and cost_total else None,
        "total_tokens": tokens_total,
        "total_calls": len(records),
        "avg_cost_per_call": (official_total_usd if official_rows else cost_total) / len(records) if records else 0.0,
        "wrapper_avg_cost_per_call": cost_total / len(records) if records else 0.0,
        "avg_latency_ms": mean(latencies) if latencies else None,
        "sum_elapsed_seconds": sum(durations),
        "batch_rows": batch_rows,
        "provider_repeat_rows": provider_repeat_rows,
        "official_cost_rows": official_rows,
    }


def build_source_rows(records: list[RunRecord]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in records:
        response = record.response
        if response is None or response.validation_status == "failed" or response.error:
            continue
        for pool in SOURCE_POOLS:
            rows.extend(source_rows_for_response(
                response,
                batch_name=record.batch_name,
                repeat_index=record.repeat_index,
                source_role=pool,
            ))
    return rows


def category_domain_tables(source_rows: list[dict[str, Any]]) -> dict[str, Any]:
    category_counts: dict[tuple[str, str, int], Counter] = defaultdict(Counter)
    domain_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    all_category_counts: dict[str, Counter] = defaultdict(Counter)
    all_domain_counts: dict[str, Counter] = defaultdict(Counter)
    provider_category_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    provider_domain_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for row in source_rows:
        pool = row["source_role"]
        provider = row["provider"]
        repeat_index = int(row["repeat_index"])
        category = row["category"]
        domain = row["domain"]
        category_counts[(pool, provider, repeat_index)][category] += 1
        all_category_counts[pool][category] += 1
        provider_category_counts[(pool, provider)][category] += 1
        if category != "other":
            domain_counts[(pool, provider)][domain] += 1
            all_domain_counts[pool][domain] += 1
            provider_domain_counts[(pool, provider)][domain] += 1

    top_category_rows = []
    for pool in SOURCE_POOLS:
        total = sum(all_category_counts[pool].values())
        for category, count in all_category_counts[pool].most_common():
            top_category_rows.append({
                "source_role": pool,
                "category": category,
                "count": count,
                "share": round(count / total, 6) if total else 0.0,
            })

    top_domain_rows = []
    for pool in SOURCE_POOLS:
        total = sum(all_domain_counts[pool].values())
        for domain, count in all_domain_counts[pool].most_common():
            top_domain_rows.append({
                "source_role": pool,
                "domain": domain,
                "category": get_metadata(domain).get("category", "other"),
                "count": count,
                "share_excluding_other_category": round(count / total, 6) if total else 0.0,
            })

    provider_preference_rows = []
    for pool in SOURCE_POOLS:
        for provider in PROVIDER_ORDER:
            category_counter = provider_category_counts.get((pool, provider), Counter())
            domain_counter = provider_domain_counts.get((pool, provider), Counter())
            total_categories = sum(category_counter.values())
            total_domains = sum(domain_counter.values())
            for category, count in category_counter.most_common(12):
                provider_preference_rows.append({
                    "source_role": pool,
                    "provider": provider,
                    "type": "category",
                    "value": category,
                    "count": count,
                    "share": round(count / total_categories, 6) if total_categories else 0.0,
                })
            for domain, count in domain_counter.most_common(12):
                provider_preference_rows.append({
                    "source_role": pool,
                    "provider": provider,
                    "type": "domain_excluding_other_category",
                    "value": domain,
                    "count": count,
                    "share": round(count / total_domains, 6) if total_domains else 0.0,
                })

    drift_rows = []
    for pool in SOURCE_POOLS:
        for entity in ["ALL", *PROVIDER_ORDER]:
            for left, right in [(1, 2), (2, 3), (3, 4), (1, 4)]:
                if entity == "ALL":
                    left_counts = Counter()
                    right_counts = Counter()
                    for provider in PROVIDER_ORDER:
                        left_counts.update(category_counts.get((pool, provider, left), Counter()))
                        right_counts.update(category_counts.get((pool, provider, right), Counter()))
                else:
                    left_counts = category_counts.get((pool, entity, left), Counter())
                    right_counts = category_counts.get((pool, entity, right), Counter())
                if not left_counts and not right_counts:
                    continue
                distance = tv_distance(left_counts, right_counts)
                drift_rows.append({
                    "source_role": pool,
                    "entity": entity,
                    "repeat_pair": f"{left}-{right}",
                    "n_occurrences_a": sum(left_counts.values()),
                    "n_occurrences_b": sum(right_counts.values()),
                    "tv_distance": round(distance, 6),
                    "tv_distance_pct_points": round(distance * 100, 3),
                })

    return {
        "top_category_rows": top_category_rows,
        "top_domain_rows": top_domain_rows,
        "provider_preference_rows": provider_preference_rows,
        "drift_rows": drift_rows,
        "all_category_counts": all_category_counts,
        "all_domain_counts": all_domain_counts,
        "provider_category_counts": provider_category_counts,
        "provider_domain_counts": provider_domain_counts,
    }


def stability_tables(source_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    domain_sets: dict[tuple[str, str, str, int], set[str]] = defaultdict(set)
    url_sets: dict[tuple[str, str, str, int], set[str]] = defaultdict(set)
    for row in source_rows:
        key = (row["source_role"], row["provider"], row["prompt_id"], int(row["repeat_index"]))
        domain_sets[key].add(row["domain"])
        url_sets[key].add(row["normalized_url"])

    pair_rows = []
    prompt_keys = sorted({(pool, provider, prompt) for (pool, provider, prompt, _repeat) in domain_sets})
    for pool, provider, prompt_id in prompt_keys:
        for left, right in combinations([1, 2, 3, 4], 2):
            left_domains = domain_sets.get((pool, provider, prompt_id, left), set())
            right_domains = domain_sets.get((pool, provider, prompt_id, right), set())
            left_urls = url_sets.get((pool, provider, prompt_id, left), set())
            right_urls = url_sets.get((pool, provider, prompt_id, right), set())
            if not left_domains and not right_domains:
                continue
            pair_rows.append({
                "source_role": pool,
                "provider": provider,
                "prompt_id": prompt_id,
                "repeat_a": left,
                "repeat_b": right,
                "domains_a": len(left_domains),
                "domains_b": len(right_domains),
                "domain_jaccard": round(jaccard_score(left_domains, right_domains), 6),
                "url_jaccard": round(jaccard_score(left_urls, right_urls), 6),
            })

    summary_rows = []
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in pair_rows:
        grouped[(row["source_role"], row["provider"])].append(row)
    for (pool, provider), rows in sorted(grouped.items()):
        domain_values = [float(row["domain_jaccard"]) for row in rows]
        url_values = [float(row["url_jaccard"]) for row in rows]
        summary_rows.append({
            "source_role": pool,
            "provider": provider,
            "n_prompt_pairs": len(rows),
            "mean_domain_jaccard": round(mean(domain_values), 6) if domain_values else 0.0,
            "median_domain_jaccard": round(median(domain_values), 6) if domain_values else 0.0,
            "pct_domain_jaccard_lt_0_25": round(sum(value < 0.25 for value in domain_values) / len(domain_values), 6) if domain_values else 0.0,
            "mean_url_jaccard": round(mean(url_values), 6) if url_values else 0.0,
            "median_url_jaccard": round(median(url_values), 6) if url_values else 0.0,
            "pct_url_jaccard_lt_0_25": round(sum(value < 0.25 for value in url_values) / len(url_values), 6) if url_values else 0.0,
            "pct_url_jaccard_zero": round(sum(value == 0 for value in url_values) / len(url_values), 6) if url_values else 0.0,
        })

    discovery_rows = []
    for pool in SOURCE_POOLS:
        seen_domains: set[str] = set()
        seen_urls: set[str] = set()
        seen_unknown_domains: set[str] = set()
        for repeat_index in [1, 2, 3, 4]:
            repeat_rows = [
                row for row in source_rows
                if row["source_role"] == pool and int(row["repeat_index"]) == repeat_index
            ]
            domains = {row["domain"] for row in repeat_rows}
            urls = {row["normalized_url"] for row in repeat_rows}
            unknowns = {row["domain"] for row in repeat_rows if row["is_unknown_domain"]}
            new_domains = domains - seen_domains
            new_urls = urls - seen_urls
            new_unknowns = unknowns - seen_unknown_domains
            seen_domains.update(domains)
            seen_urls.update(urls)
            seen_unknown_domains.update(unknowns)
            discovery_rows.append({
                "source_role": pool,
                "repeat_index": repeat_index,
                "source_occurrences": len(repeat_rows),
                "unique_domains_this_repeat": len(domains),
                "new_domains_this_repeat": len(new_domains),
                "cumulative_unique_domains": len(seen_domains),
                "unique_urls_this_repeat": len(urls),
                "new_urls_this_repeat": len(new_urls),
                "cumulative_unique_urls": len(seen_urls),
                "unknown_domains_this_repeat": len(unknowns),
                "new_unknown_domains_this_repeat": len(new_unknowns),
                "cumulative_unknown_domains": len(seen_unknown_domains),
            })

    diversity_rows = []
    overlap_rows = []
    for pool in SOURCE_POOLS:
        for repeat_index in [1, 2, 3, 4]:
            repeat_rows = [
                row for row in source_rows
                if row["source_role"] == pool and int(row["repeat_index"]) == repeat_index
            ]
            domains = [row["domain"] for row in repeat_rows]
            diversity_rows.append({
                "source_role": pool,
                "repeat_index": repeat_index,
                "domain_occurrences": len(domains),
                "unique_domains": len(set(domains)),
                "domain_shannon_entropy": round(shannon_entropy(domains), 6),
                "domain_hhi": round(hhi(domains), 6),
                "effective_number_of_domains": round(effective_number(domains), 6),
            })
            by_provider = {
                provider: {
                    row["domain"] for row in repeat_rows
                    if row["provider"] == provider
                }
                for provider in PROVIDER_ORDER
            }
            for left, right in combinations(PROVIDER_ORDER, 2):
                overlap_rows.append({
                    "source_role": pool,
                    "repeat_index": repeat_index,
                    "provider_a": left,
                    "provider_b": right,
                    "domains_a": len(by_provider[left]),
                    "domains_b": len(by_provider[right]),
                    "domain_jaccard": round(jaccard_score(by_provider[left], by_provider[right]), 6),
                })

    return {
        "pair_rows": pair_rows,
        "summary_rows": summary_rows,
        "discovery_rows": discovery_rows,
        "diversity_rows": diversity_rows,
        "overlap_rows": overlap_rows,
    }


def enrichment_attribute_value(record: dict[str, Any], attribute: str) -> str:
    doc = record.get("source_document") or {}
    source = record.get("source_enrichment") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    metadata = source.get("metadata_json") or {}
    occurrence_metadata = occurrence.get("metadata_json") or {}
    review = metadata.get("review") or occurrence_metadata.get("review") or {}
    if attribute == "fetch_status":
        return str(doc.get("fetch_status") or "unknown")
    if attribute == "license_status":
        return str(source.get("license_status") or "unknown")
    if attribute == "paywall_status":
        return str(source.get("paywall_status") or "unknown")
    if attribute == "robots_ai_status":
        if source.get("ai_bot_blocked") is True:
            return "ai_bot_blocked"
        if source.get("robots_allowed") is False:
            return "robots_disallowed"
        if source.get("robots_allowed") is True:
            return "robots_allowed"
        return "robots_unknown"
    if attribute == "tdm_reservation":
        return str(source.get("tdm_reservation") or "unknown")
    if attribute == "partner_status":
        return str(source.get("partner_status") or "unknown")
    if attribute == "attribution_status":
        return str(occurrence.get("attribution_status") or "unknown")
    if attribute == "overlap_status":
        return str(occurrence.get("overlap_status") or "unknown")
    if attribute == "review_risk_level":
        return str(review.get("review_risk_level") or "unknown")
    if attribute == "analysis_text_basis":
        return str(
            occurrence.get("analysis_text_basis")
            or occurrence_metadata.get("analysis_text_basis")
            or (doc.get("metadata_json") or {}).get("analysis_text_basis")
            or "unknown"
        )
    raise KeyError(attribute)


def merge_and_summarize_enrichment(
    batch_specs: list[BatchSpec],
    path_map: dict[str, dict],
    dirs: dict[str, Path],
) -> dict[str, Any]:
    by_provider: dict[tuple[str, str], dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    by_category: dict[tuple[str, str], dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    overall: dict[tuple[str, str], Counter] = defaultdict(Counter)
    high_priority_counter: Counter[tuple[str, str, str, str]] = Counter()
    total_by_pool: Counter[str] = Counter()
    records_by_provider_pool: Counter[tuple[str, str]] = Counter()

    merged_paths = {}
    for source_role in SOURCE_POOLS:
        out_path = dirs["source_and_enrichment"] / f"merged_enrichment_{source_role}.jsonl"
        merged_paths[source_role] = out_path
        with out_path.open("w", encoding="utf-8") as out_handle:
            for spec in batch_specs:
                in_path = OUTPUTS_DIR / f"enrichment_{spec.enrichment_prefix}_{source_role}_full.jsonl"
                for record in iter_jsonl(in_path):
                    enriched = add_provenance_to_enrichment_record(record, path_map, source_role)
                    out_handle.write(dumps_jsonl(enriched) + "\n")
                    provider = str(enriched.get("provider") or "unknown")
                    source = enriched.get("source_enrichment") or {}
                    category = str(source.get("category") or "other")
                    domain = str(source.get("domain") or "unknown")
                    total_by_pool[source_role] += 1
                    records_by_provider_pool[(source_role, provider)] += 1
                    for attribute in ENRICHMENT_ATTRIBUTES:
                        value = enrichment_attribute_value(enriched, attribute)
                        by_provider[(source_role, attribute)][provider][value] += 1
                        by_category[(source_role, attribute)][category][value] += 1
                        overall[(source_role, attribute)][value] += 1
                    metadata = source.get("metadata_json") or {}
                    review = metadata.get("review") or {}
                    risk = review.get("review_risk_level")
                    if risk in {"high", "medium"}:
                        high_priority_counter[(risk, provider, category, domain)] += 1

    provider_rows = []
    category_rows = []
    overall_rows = []
    for (pool, attribute), provider_counters in sorted(by_provider.items()):
        for provider, counter in sorted(provider_counters.items()):
            total = sum(counter.values())
            for value, count in counter.most_common():
                provider_rows.append({
                    "source_role": pool,
                    "attribute": attribute,
                    "provider": provider,
                    "value": value,
                    "count": count,
                    "share": round(count / total, 6) if total else 0.0,
                })
    for (pool, attribute), category_counters in sorted(by_category.items()):
        for category, counter in sorted(category_counters.items()):
            total = sum(counter.values())
            for value, count in counter.most_common():
                category_rows.append({
                    "source_role": pool,
                    "attribute": attribute,
                    "category": category,
                    "value": value,
                    "count": count,
                    "share": round(count / total, 6) if total else 0.0,
                })
    for (pool, attribute), counter in sorted(overall.items()):
        total = sum(counter.values())
        for value, count in counter.most_common():
            overall_rows.append({
                "source_role": pool,
                "attribute": attribute,
                "value": value,
                "count": count,
                "share": round(count / total, 6) if total else 0.0,
            })

    high_priority_rows = [
        {
            "review_risk_level": risk,
            "provider": provider,
            "category": category,
            "domain": domain,
            "occurrences": count,
        }
        for (risk, provider, category, domain), count in high_priority_counter.most_common(200)
    ]

    write_csv(dirs["data"] / "enrichment_attribute_by_provider.csv", provider_rows)
    write_csv(dirs["data"] / "enrichment_attribute_by_category.csv", category_rows)
    write_csv(dirs["data"] / "enrichment_attribute_overall.csv", overall_rows)
    write_csv(dirs["data"] / "high_priority_enrichment_review_queue.csv", high_priority_rows)

    return {
        "merged_paths": merged_paths,
        "by_provider": by_provider,
        "by_category": by_category,
        "overall": overall,
        "provider_rows": provider_rows,
        "category_rows": category_rows,
        "overall_rows": overall_rows,
        "high_priority_rows": high_priority_rows,
        "total_by_pool": total_by_pool,
        "records_by_provider_pool": records_by_provider_pool,
    }


def table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join("---:" if all(_is_number(row[idx]) for row in rows if idx < len(row)) else "---" for idx in range(len(headers))) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def _is_number(value: Any) -> bool:
    text = str(value).strip().replace("%", "").replace("$", "").replace(",", "")
    if text in {"", "-"}:
        return False
    try:
        float(text)
        return True
    except ValueError:
        return False


def local_image_uri(path: Path) -> str:
    return path.resolve().as_uri()


def chart_ref(name: str) -> str:
    return local_image_uri(CHARTS_DIR_FOR_MARKDOWN / name)


def generate_charts(
    dirs: dict[str, Path],
    cost_data: dict[str, Any],
    source_tables: dict[str, Any],
    unknown_rows: list[dict[str, Any]],
    stability: dict[str, list[dict[str, Any]]],
    enrichment: dict[str, Any],
) -> list[dict[str, str]]:
    charts: list[dict[str, str]] = []

    cost_rows = cost_data["provider_repeat_rows"]
    official_rows = cost_data.get("official_cost_rows") or []
    if official_rows:
        chart = dirs["charts"] / "official_cost_by_provider.png"
        save_bar_chart(
            chart,
            [row["provider"] for row in official_rows],
            [float(row["official_cost_usd"]) for row in official_rows],
            title="Official billed cost by provider",
            xlabel="USD",
            color="#8c6bb1",
        )
        charts.append({"name": "official_cost_by_provider", "path": chart.name, "csv": "official_cost_reconciliation.csv"})

    status_matrix = defaultdict(Counter)
    for row in cost_rows:
        key = f"R{row['repeat_index']} {row['provider']}"
        for status in ("ok", "partial", "failed"):
            status_matrix[key][status] += int(row[status])
    chart = dirs["charts"] / "status_counts_by_provider_repeat.png"
    save_stacked_percent_chart(chart, status_matrix, title="Status mix by provider and repeat")
    charts.append({"name": "status_counts_by_provider_repeat", "path": chart.name, "csv": "collection_status_latency_by_provider_repeat.csv"})

    for pool in ["searched", "cited"]:
        category_rows = [
            row for row in source_tables["top_category_rows"]
            if row["source_role"] == pool
        ][:15]
        chart = dirs["charts"] / f"top_categories_{pool}.png"
        save_bar_chart(
            chart,
            [row["category"] for row in category_rows],
            [row["count"] for row in category_rows],
            title=f"Top source categories ({pool})",
        )
        charts.append({"name": f"top_categories_{pool}", "path": chart.name, "csv": "source_category_counts.csv"})

    top_domain_rows = []
    for pool in SOURCE_POOLS:
        top_domain_rows.extend([
            row for row in source_tables["top_domain_rows"]
            if row["source_role"] == pool
        ][:10])
    chart = dirs["charts"] / "top_domains_excluding_other.png"
    save_bar_chart(
        chart,
        [f"{row['domain']} ({row['source_role']})" for row in top_domain_rows],
        [row["count"] for row in top_domain_rows],
        title="Top domains excluding category=other",
    )
    charts.append({"name": "top_domains_excluding_other", "path": chart.name, "csv": "source_domain_counts_excluding_other.csv"})

    provider_unknown = Counter()
    for row in unknown_rows:
        for provider in PROVIDER_ORDER:
            provider_unknown[provider] += int(row.get(provider, 0))
    chart = dirs["charts"] / "unknown_domains_by_provider.png"
    save_bar_chart(
        chart,
        PROVIDER_ORDER,
        [provider_unknown[provider] for provider in PROVIDER_ORDER],
        title="Unknown-domain occurrences by provider",
    )
    charts.append({"name": "unknown_domains_by_provider", "path": chart.name, "csv": "unknown_domains_for_review.csv"})

    discovery_rows = stability["discovery_rows"]
    new_unknown_labels = [f"{row['source_role']} R{row['repeat_index']}" for row in discovery_rows]
    chart = dirs["charts"] / "new_unknown_domains_by_repeat.png"
    save_bar_chart(
        chart,
        new_unknown_labels,
        [row["new_unknown_domains_this_repeat"] for row in discovery_rows],
        title="New unknown domains by repeat",
    )
    charts.append({"name": "new_unknown_domains_by_repeat", "path": chart.name, "csv": "domain_discovery_by_repeat.csv"})

    summary_rows = stability["summary_rows"]
    chart = dirs["charts"] / "intra_provider_jaccard.png"
    save_bar_chart(
        chart,
        [f"{row['provider']} {row['source_role']} domain" for row in summary_rows],
        [row["mean_domain_jaccard"] for row in summary_rows],
        title="Mean intra-provider domain Jaccard",
        xlabel="Jaccard",
        color="#54a24b",
    )
    charts.append({"name": "intra_provider_jaccard", "path": chart.name, "csv": "within_provider_stability_summary.csv"})

    drift_rows = [
        row for row in source_tables["drift_rows"]
        if row["entity"] == "ALL" and row["repeat_pair"] in {"1-2", "2-3", "3-4"}
    ]
    chart = dirs["charts"] / "category_drift_by_repeat.png"
    save_bar_chart(
        chart,
        [f"{row['source_role']} {row['repeat_pair']}" for row in drift_rows],
        [row["tv_distance_pct_points"] for row in drift_rows],
        title="Category drift between adjacent repeats",
        xlabel="TV distance (percentage points)",
        color="#e45756",
    )
    charts.append({"name": "category_drift_by_repeat", "path": chart.name, "csv": "category_drift_by_repeat.csv"})

    for attribute in ENRICHMENT_ATTRIBUTES:
        for pool in SOURCE_POOLS:
            rows = enrichment["by_provider"].get((pool, attribute), {})
            if not rows:
                continue
            chart = dirs["charts"] / f"enrichment_{attribute}_by_provider_{pool}.png"
            save_stacked_percent_chart(
                chart,
                dict(sorted(rows.items())),
                title=f"{attribute} by provider ({pool})",
            )
            charts.append({
                "name": f"enrichment_{attribute}_by_provider_{pool}",
                "path": chart.name,
                "csv": "enrichment_attribute_by_provider.csv",
            })

    return charts


def write_report(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def as_int(value: Any) -> int:
    try:
        return int(value)
    except Exception:
        return 0


def as_float(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def rows_matching(rows: list[dict[str, Any]], **criteria: Any) -> list[dict[str, Any]]:
    return [
        row for row in rows
        if all(row.get(key) == value for key, value in criteria.items())
    ]


def top_items_text(rows: list[dict[str, Any]], value_key: str, count_key: str = "count", limit: int = 3) -> str:
    parts = []
    for row in rows[:limit]:
        share = row.get("share")
        share_text = f", {pct(as_float(share))}" if share not in {"", None} else ""
        parts.append(f"`{row.get(value_key)}` ({row.get(count_key)}{share_text})")
    return "、".join(parts) if parts else "-"


def provider_top_preference_rows(
    source_tables: dict[str, Any],
    *,
    pool: str,
    value_type: str,
    limit_per_provider: int = 3,
) -> list[list[Any]]:
    rows = []
    for provider in PROVIDER_ORDER:
        provider_rows = [
            row for row in source_tables["provider_preference_rows"]
            if row["source_role"] == pool and row["provider"] == provider and row["type"] == value_type
            and not (value_type == "category" and row["value"] == "other")
        ][:limit_per_provider]
        rows.append([
            provider,
            "; ".join(f"{row['value']} ({pct(row['share'])})" for row in provider_rows) or "-",
        ])
    return rows


def provider_attribute_summary_rows(
    enrichment: dict[str, Any],
    *,
    pool: str,
    attribute: str,
    limit: int = 3,
) -> list[list[Any]]:
    rows = []
    provider_rows = enrichment["provider_rows"]
    for provider in PROVIDER_ORDER:
        subset = [
            row for row in provider_rows
            if row["source_role"] == pool and row["attribute"] == attribute and row["provider"] == provider
        ][:limit]
        rows.append([
            provider,
            "; ".join(f"{row['value']} ({pct(row['share'])})" for row in subset) or "-",
        ])
    return rows


def category_attribute_signal_rows(
    enrichment: dict[str, Any],
    *,
    pool: str,
    attribute: str,
    values: set[str] | None = None,
    limit: int = 12,
) -> list[list[Any]]:
    rows = [
        row for row in enrichment["category_rows"]
        if row["source_role"] == pool
        and row["attribute"] == attribute
        and (values is None or row["value"] in values)
    ]
    rows = sorted(rows, key=lambda row: as_int(row["count"]), reverse=True)[:limit]
    return [
        [row["category"], row["value"], row["count"], pct(row["share"])]
        for row in rows
    ]


def overall_attribute_rows(
    enrichment: dict[str, Any],
    *,
    pool: str,
    attribute: str,
    limit: int = 6,
) -> list[dict[str, Any]]:
    return [
        row for row in enrichment["overall_rows"]
        if row["source_role"] == pool and row["attribute"] == attribute
    ][:limit]


def overall_attribute_table(
    enrichment: dict[str, Any],
    *,
    pool: str,
    attribute: str,
    limit: int = 6,
) -> str:
    rows = overall_attribute_rows(enrichment, pool=pool, attribute=attribute, limit=limit)
    return table(
        ["value", "count", "share"],
        [[row["value"], row["count"], pct(row["share"])] for row in rows],
    )


def attribute_share(enrichment: dict[str, Any], *, pool: str, attribute: str, value: str) -> float:
    for row in enrichment["overall_rows"]:
        if row["source_role"] == pool and row["attribute"] == attribute and row["value"] == value:
            return as_float(row["share"])
    return 0.0


def attribute_count(enrichment: dict[str, Any], *, pool: str, attribute: str, value: str) -> int:
    for row in enrichment["overall_rows"]:
        if row["source_role"] == pool and row["attribute"] == attribute and row["value"] == value:
            return as_int(row["count"])
    return 0


def provider_with_max_share(enrichment: dict[str, Any], *, pool: str, attribute: str, value: str) -> tuple[str, float]:
    candidates = [
        (row["provider"], as_float(row["share"]))
        for row in enrichment["provider_rows"]
        if row["source_role"] == pool and row["attribute"] == attribute and row["value"] == value
    ]
    return max(candidates, key=lambda item: item[1]) if candidates else ("-", 0.0)


def paragraph(*sentences: str) -> str:
    return "\n\n".join(sentence.strip() for sentence in sentences if sentence.strip())


def generate_collection_report(dirs: dict[str, Path], cost_data: dict[str, Any]) -> None:
    status = cost_data["status_counter"]
    provider_rows = cost_data["provider_repeat_rows"]
    batch_rows = cost_data["batch_rows"]
    total_calls = cost_data["total_calls"]
    batch_table = table(
        ["batch_name", "planned_calls", "repeat", "elapsed", "tokens"],
        [
            [
                row["batch_name"],
                row["planned_calls"],
                row["repeat"],
                row["elapsed"],
                f"{row['tokens']:,}",
            ]
            for row in batch_rows
        ],
    )
    status_table = table(
        ["status", "count", "share"],
        [[key, value, pct(value / total_calls if total_calls else 0)] for key, value in status.most_common()],
    )
    provider_repeat_table = table(
        ["repeat", "provider", "ok", "partial", "failed", "calls", "tokens", "avg latency ms"],
        [
            [
                row["repeat_index"],
                row["provider"],
                row["ok"],
                row["partial"],
                row["failed"],
                row["calls"],
                f"{row['tokens']:,}",
                row["avg_latency_ms"],
            ]
            for row in provider_rows
        ],
    )
    official_rows = cost_data.get("official_cost_rows") or []
    official_table = table(
        [
            "provider",
            "official billed USD",
            "native",
            "planned calls",
            "billed requests/searches",
            "official avg per planned call",
            "cost basis",
        ],
        [
            [
                row["provider"],
                f"${row['official_cost_usd']:.6f}",
                (
                    f"{row['official_native_cost']} {row['official_native_currency']}"
                    if row.get("official_native_cost") not in {"", None}
                    else "-"
                ),
                row["planned_calls"],
                row["billed_requests_or_searches"],
                f"${row['official_avg_per_planned_call_usd']:.6f}",
                row["cost_basis"],
            ]
            for row in official_rows
        ],
    ) if official_rows else "_No official billing profile loaded._"
    official_total = cost_data.get("official_total_cost_usd")
    official_sentence = (
        f"官方账单/后台用量记录对应的总成本为 `${official_total:.6f}`。"
        if official_total is not None
        else f"总成本为 `${cost_data['total_cost']:.6f}`。"
    )
    by_provider_status: dict[str, Counter] = defaultdict(Counter)
    for row in provider_rows:
        provider = row["provider"]
        for key in ("ok", "partial", "failed"):
            by_provider_status[provider][key] += as_int(row[key])
    status_interpretation_rows = []
    for provider in PROVIDER_ORDER:
        counter = by_provider_status[provider]
        calls = sum(counter.values())
        status_interpretation_rows.append([
            provider,
            calls,
            pct(counter["ok"] / calls if calls else 0),
            pct(counter["partial"] / calls if calls else 0),
            pct(counter["failed"] / calls if calls else 0),
        ])
    partial_share = status["partial"] / total_calls if total_calls else 0
    ok_share = status["ok"] / total_calls if total_calls else 0
    content = f"""
# 01 Collection Cost and Time

## Scope And Cost Basis

本报告把 Week-1 的四个 logical repeats 合并计算。总计划单元是 `{total_calls}` 个 prompt-provider cells。{official_sentence}总 token 为 `{cost_data['total_tokens']:,}`，按官方账单成本平均每次 planned cell `${cost_data['avg_cost_per_call']:.4f}`。两个 collection 批次的实际采集耗时相加为 `{human_duration(cost_data['sum_elapsed_seconds'])}`；平均 provider latency 为 `{fmt_float(cost_data['avg_latency_ms'], 1)} ms`。

成本口径：本报告面向合作者，只使用 provider dashboard/billing CSV 或后台账单截图中的官方费用。Gemini 原始账单为 GBP；表中 USD 是按记录汇率换算后的横向比较值。manifest 中的 token-rate cost 不作为报告成本使用，因为它缺少 request、web search、cache、grounding 或 provider surcharge 等账单项目。

![Official cost by provider]({chart_ref('official_cost_by_provider.png')})

这张图和下面的 reconciliation table 共同回答“这四次 repeat 实际花了多少钱”。Anthropic 是最大成本来源，占总官方成本的 `{pct(34.26 / official_total if official_total else 0)}`；OpenAI、Gemini、Perplexity 依次更低。这里的 provider 差异不能简单用 output token 解释，因为 Anthropic 和 Perplexity 都包含 web/search 或 request 项，Gemini 是 Google billing dashboard 的总费用折算。对合作者而言，应该把这里的 `$63.597288` 当作 Week-1 四次 repeat 的成本基线，而不是用 response JSON 里的 token-rate 字段回推。

{official_table}

## Collection Status: What `ok`, `partial`, `failed` Mean

四次 repeat 的总体状态是 `ok={status['ok']}`、`partial={status['partial']}`、`failed={status['failed']}`。这意味着 `{pct(ok_share)}` 的 planned cells 完全通过 validator，`{pct(partial_share)}` 有可用 response 但未完全满足协议条件。这里最重要的解释是：`partial` 不是失败，也不是要丢弃的数据；它是一个质量标记，提示后续 source/category/enrichment 分析要把低 source count、grounding redirect、或 cited/searched 暴露不完整作为 caveat。

![Status counts by provider and repeat]({chart_ref('status_counts_by_provider_repeat.png')})

{status_table}

{table(['provider', 'calls', 'ok share', 'partial share', 'failed share'], status_interpretation_rows)}

- `ok`: provider 返回了可用 response，并且通过当前 collection validator。通常表示 source 数量、citation/grounding 结构和保存流程都满足本轮协议要求。
- `partial`: provider 返回了可用 response，文件也已保存，但至少一个验证条件没有完全满足。常见原因包括 `low_source_count`、Gemini grounding redirect 未完全解析、或 cited/searched source 暴露不完整。`partial` 仍纳入 source、domain、category 和 enrichment 分析，但解释 provider 差异时必须保留这个质量 caveat。
- `failed`: 本次 prompt-provider cell 没有可用于 source 分析的 response，通常来自 API exception、保存异常或 collection 中断。failed cell 不进入 source-level 和 enrichment-level 统计。

OpenAI 四次 repeat 全部通过，说明它在本轮 collection protocol 下最稳定。Perplexity 的 `partial` 占比最高，主要是低 source count，而不是没有答案；这会压低它的 source breadth，并影响与其他 provider 的 searched/cited 比较。Gemini 的 partial 则更多是 grounding/source 暴露形态造成的 caveat。Anthropic 多数可用，但不是全 ok，说明它在 source 数量和 validator 之间比 OpenAI 更不稳定。

## Timing And Latency

{batch_table}

{provider_repeat_table}

两个批次相加耗时 `10h 17m 19s`，其中前三次 repeat 用时 `7h 30m 23s`，第四次 repeat 用时 `2h 46m 55s`。按 provider-repeat 看，OpenAI latency 最低，Anthropic/Gemini/Perplexity 更慢。这个差异对研究设计有两个含义：第一，未来重复采集的 wall-clock bottleneck 不是 OpenAI，而是需要 web/grounding/search 的 provider；第二，成本和时间都支持 stop/go 设计，即先用 4 repeat 判断 source universe 是否还在显著变化，再决定是否增加第 5/6 次。
"""
    write_report(dirs["reports"] / "01_collection_cost_time.md", content)


def generate_unknown_report(
    dirs: dict[str, Path],
    unknown_rows: list[dict[str, Any]],
    stability: dict[str, list[dict[str, Any]]],
) -> None:
    total_domains = len(unknown_rows)
    total_occurrences = sum(int(row["total_occurrences"]) for row in unknown_rows)
    cited_domains = sum(1 for row in unknown_rows if int(row["cited_occurrences"]) > 0)
    cited_occurrences = sum(int(row["cited_occurrences"]) for row in unknown_rows)
    top_rows = unknown_rows[:30]
    provider_rows = []
    for provider in PROVIDER_ORDER:
        count = sum(int(row[provider]) for row in unknown_rows)
        provider_rows.append([provider, count, pct(count / total_occurrences if total_occurrences else 0)])
    repeat_rows = []
    for idx in [1, 2, 3, 4]:
        domains = sum(1 for row in unknown_rows if int(row[f"repeat{idx}"]) > 0)
        occurrences = sum(int(row[f"repeat{idx}"]) for row in unknown_rows)
        repeat_rows.append([idx, domains, occurrences])
    discovery_rows = [
        row for row in stability["discovery_rows"]
        if row["source_role"] in SOURCE_POOLS
    ]
    discovery_table_rows = [
        [
            row["source_role"],
            row["repeat_index"],
            row["unknown_domains_this_repeat"],
            row["new_unknown_domains_this_repeat"],
            row["cumulative_unknown_domains"],
        ]
        for row in discovery_rows
    ]
    top_provider = max(provider_rows, key=lambda row: as_int(row[1])) if provider_rows else ["-", 0, "0%"]
    cited_unknown_top = [
        row for row in unknown_rows
        if as_int(row["cited_occurrences"]) > 0
    ][:15]
    searched_only = sum(1 for row in unknown_rows if as_int(row["cited_occurrences"]) == 0)
    repeat4_new = sum(
        as_int(row["new_unknown_domains_this_repeat"])
        for row in discovery_rows
        if as_int(row["repeat_index"]) == 4
    )
    content = f"""
# 02 Unknown Domain Report

## What Counts As Unknown

当前四次 repeat 合并后仍有 `{total_domains}` 个 unresolved unknown domains，共 `{total_occurrences}` 次 occurrence；其中 `{cited_domains}` 个 domain 至少进入过 cited pool。完整人工标注队列在 `data/unknown_domains_for_review.csv`。

`unknown` 的定义是：domain 没有命中 `domains.yaml` 的明确 domain entry 或 suffix rule，并且不是内部 provider infrastructure。`reviewed_other` 不算 unresolved unknown。

这个数字不应该读成“模型错误率”。它混合了三件事：第一，`domains.yaml` 当前覆盖不完整；第二，不同 provider 的 search/citation universe 本来不同；第三，一些低频长尾 domain 只在一次 repeat 或一个 prompt 中出现。真正影响主结论的是其中高频、进入 cited pool、或集中在某个 provider 的 unknown，因为这些会改变 category share 和 provider preference 的解释。

## Provider Pattern And Registry Coverage Gap

![Unknown domains by provider]({chart_ref('unknown_domains_by_provider.png')})

{table(['provider', 'unknown occurrences', 'share'], provider_rows)}

`{top_provider[0]}` 贡献了最多 unknown occurrence，共 `{top_provider[1]}` 次，占 `{top_provider[2]}`。这个 provider 差异不能直接解释为“谁更差”，因为 unknown 首先是 registry 覆盖问题。更准确的说法是：各 provider 把我们带到了不同的 source universe，而当前 registry 对这些 universe 的覆盖程度不一样。因此 collaborator review 的目标不是批量打开所有 URL，而是先把高频 domain 的 actor category 补齐，让 source category 分析的 denominator 更可靠。

## Repeat Discovery And Diminishing Returns

![New unknown domains by repeat]({chart_ref('new_unknown_domains_by_repeat.png')})

{table(['repeat', 'unknown domains seen', 'unknown occurrences'], repeat_rows)}

{table(['pool', 'repeat', 'unknown domains seen', 'new unknown domains', 'cumulative unknown domains'], discovery_table_rows)}

到 repeat 4，searched+cited 合计仍新增 `{repeat4_new}` 个 unknown domains，说明长尾 source universe 没有完全停止扩张。但新增 unknown 的研究价值要和人工标注成本一起看：repeat 1 建立主体 universe，repeat 2-4 继续带来长尾补充；如果现在直接跑第 5/6 次，新增的很可能仍是低频长尾。相比之下，先分类高频和 cited unknown，会更快改善 category-level 结论。

## Triage Queue For Collaborators

{table(['domain', 'total', 'searched', 'cited', 'top provider', 'top pool'], [[row['domain'], row['total_occurrences'], row['searched_occurrences'], row['cited_occurrences'], row['top_provider'], row['top_pool']] for row in top_rows])}

{table(['domain', 'total', 'searched', 'cited', 'top provider', 'unique prompts'], [[row['domain'], row['total_occurrences'], row['searched_occurrences'], row['cited_occurrences'], row['top_provider'], row['unique_prompts']] for row in cited_unknown_top])}

共有 `{searched_only}` 个 unknown domain 只出现在 searched pool、没有进入 cited pool。这类 domain 对理解 search universe 很有价值，但对用户可见 citation universe 的即时影响较小。合作者标注建议按三层处理：先标 `cited_occurrences > 0` 且总频次高的 domain；再标只在 searched 高频出现、会影响 provider preference 的 domain；最后再处理一次性长尾。
"""
    write_report(dirs["reports"] / "02_unknown_domains.md", content)


def generate_source_category_report(
    dirs: dict[str, Path],
    source_tables: dict[str, Any],
    stability: dict[str, list[dict[str, Any]]],
) -> None:
    searched_categories = [
        row for row in source_tables["top_category_rows"]
        if row["source_role"] == "searched" and row["category"] != "other"
    ][:12]
    cited_categories = [
        row for row in source_tables["top_category_rows"]
        if row["source_role"] == "cited" and row["category"] != "other"
    ][:12]
    top_categories = searched_categories + cited_categories
    searched_domains = [
        row for row in source_tables["top_domain_rows"]
        if row["source_role"] == "searched"
    ][:15]
    cited_domains = [
        row for row in source_tables["top_domain_rows"]
        if row["source_role"] == "cited"
    ][:15]
    top_domains = searched_domains + cited_domains
    stability_rows = stability["summary_rows"]
    discovery_rows = stability["discovery_rows"]
    drift_rows = [
        row for row in source_tables["drift_rows"]
        if row["entity"] == "ALL"
    ]
    searched_top = searched_categories[0] if searched_categories else {}
    cited_top = cited_categories[0] if cited_categories else {}
    other_rows = {
        row["source_role"]: row for row in source_tables["top_category_rows"]
        if row["category"] == "other"
    }
    searched_other_share = as_float(other_rows.get("searched", {}).get("share"))
    cited_other_share = as_float(other_rows.get("cited", {}).get("share"))
    searched_pref_categories = provider_top_preference_rows(
        source_tables,
        pool="searched",
        value_type="category",
        limit_per_provider=4,
    )
    cited_pref_categories = provider_top_preference_rows(
        source_tables,
        pool="cited",
        value_type="category",
        limit_per_provider=4,
    )
    searched_pref_domains = provider_top_preference_rows(
        source_tables,
        pool="searched",
        value_type="domain_excluding_other_category",
        limit_per_provider=4,
    )
    cited_pref_domains = provider_top_preference_rows(
        source_tables,
        pool="cited",
        value_type="domain_excluding_other_category",
        limit_per_provider=4,
    )
    low_url_rows = sorted(stability_rows, key=lambda row: as_float(row["mean_url_jaccard"]))[:3]
    high_url_rows = sorted(stability_rows, key=lambda row: as_float(row["mean_url_jaccard"]), reverse=True)[:3]
    repeat4_discovery = [
        row for row in discovery_rows
        if as_int(row["repeat_index"]) == 4
    ]
    r14_drift = [
        row for row in drift_rows
        if row["repeat_pair"] == "1-4"
    ]
    content = f"""
# 03 Source Category Analysis

## Category Landscape: Searched Universe Versus Cited Universe

这里的 `source category` 是 source actor 类型，不是政治立场。内部 provider infrastructure 已过滤。除 `other` 之外，表格展示整体最常出现的 category/domain，以及 provider 在 searched/cited 两个 pool 中更偏好的 source 类型。

searched pool 更接近 provider 在回答过程中构造的候选信息宇宙；cited pool 更接近最终用户看见的 source universe。因此两者不能混在一起解释。当前结果里，searched 的最高非 other category 是 `{searched_top.get('category', '-')}`，占 `{pct(as_float(searched_top.get('share')))}`；cited 的最高非 other category 是 `{cited_top.get('category', '-')}`，占 `{pct(as_float(cited_top.get('share')))}`。这说明 source selection 不是简单从 searched 等比例抽样进入 cited：government 在 searched 中很强，但进入 cited 后相对占比下降；mainstream news、opinion magazine、thinktank/pollster 等更容易成为用户可见引用。

`other` 仍然很大：searched 中占 `{pct(searched_other_share)}`，cited 中占 `{pct(cited_other_share)}`。因此本节所有“excluding other”的结论应读作“在已分类来源中的模式”。unknown domain review 完成后，category share 会更稳，尤其是 cited pool。

![Top searched categories]({chart_ref('top_categories_searched.png')})

![Top cited categories]({chart_ref('top_categories_cited.png')})

{table(['pool', 'category', 'count', 'share'], [[row['source_role'], row['category'], row['count'], pct(row['share'])] for row in top_categories])}

从 searched 到 cited 的变化是本报告最重要的 substantive finding 之一：provider 搜到的材料中 government/official sources 很多，但最终引用并不只由官方来源支配。新闻、评论杂志、智库/民调和社交媒体在 cited pool 中的相对可见度上升，说明 answer construction 阶段存在 selection/filtering。后续做 media plurality 或 market impact 讨论时，应优先看 cited pool；做 provider gatekeeping 或 retrieval universe 讨论时，应看 searched pool。

## Domain-Level Actors Within Classified Sources

![Top domains excluding other]({chart_ref('top_domains_excluding_other.png')})

{table(['pool', 'domain', 'category', 'count', 'share within non-other'], [[row['source_role'], row['domain'], row['category'], row['count'], pct(row['share_excluding_other_category'])] for row in top_domains])}

domain 层比 category 层更能显示具体 actor 的集中度。searched 中 `gov.uk`、`theguardian.com`、`en.wikipedia.org`、`youtube.com` 等承担了很大份额；cited 中这些 actor 仍然重要，但不同 provider 会把不同 domain 推到用户可见层。这里不把 `other` domain 放进 top domain 图，是因为 unknown registry gap 会把许多尚未分类的 actor 混在一起；它们应先走 `02_unknown_domains.md` 的标注队列。

## Provider Preferences: Which Source Types Each System Leans On

下表不是总体排名，而是 provider 内部 share。它回答的是：同一个 provider 在自己的 source universe 里更偏向哪些 actor 类型和 domain。

{table(['provider', 'searched top categories'], searched_pref_categories)}

{table(['provider', 'cited top categories'], cited_pref_categories)}

{table(['provider', 'searched top domains excluding other'], searched_pref_domains)}

{table(['provider', 'cited top domains excluding other'], cited_pref_domains)}

Provider preference 的差异很大。OpenAI searched 明显偏 government 和 UK mainstream news；Perplexity searched 更偏 social-media、academic、thinktank/pollster；Gemini 的 visible universe 更偏 mainstream-news-uk、opinion-magazine 和 local-civic；Anthropic 则更混合，government、opinion、legal/professional、academic 都有一定份额。Gemini 的 searched/cited 需要额外保留 caveat：当前 grounding 输出让 searched 与 cited 更接近，因此 Gemini 的“searched universe”不一定等同于其他 provider 的 full retrieval universe。这意味着不能把四个 provider 合并成一个“LLM 平均来源结构”：它们不是同一个检索系统的随机样本，而是四套不同 source selection pipeline。

## Intra-Provider Difference Across Four Repeats

Jaccard 的计算方式是 `intersection / union`。如果两次 attempt 的 source set 完全一样，Jaccard = 1；如果没有任何重合，Jaccard = 0。这里同时计算 domain-level Jaccard 和 URL-level Jaccard：domain-level 回答“是否仍在用同一批 source actors”，URL-level 回答“是否仍在用同一批具体页面”。

![Intra-provider Jaccard]({chart_ref('intra_provider_jaccard.png')})

{table(['pool', 'provider', 'pairs', 'mean domain Jaccard', 'median domain Jaccard', 'mean URL Jaccard', 'median URL Jaccard', 'URL zero share'], [[row['source_role'], row['provider'], row['n_prompt_pairs'], row['mean_domain_jaccard'], row['median_domain_jaccard'], row['mean_url_jaccard'], row['median_url_jaccard'], pct(row['pct_url_jaccard_zero'])] for row in stability_rows])}

最低的 URL-level overlap 出现在：{'; '.join(f"{row['source_role']}/{row['provider']} mean URL Jaccard={row['mean_url_jaccard']}" for row in low_url_rows)}。最高的 URL-level overlap 出现在：{'; '.join(f"{row['source_role']}/{row['provider']} mean URL Jaccard={row['mean_url_jaccard']}" for row in high_url_rows)}。这说明 repeats 不是单纯“多跑几次补失败”，而是在测量同一 provider 对同一 prompt 的 source rotation。特别是 OpenAI 和 Gemini 的 URL Jaccard 很低，意味着它们可能在不同 repeat 中给出不同具体页面；Perplexity 和 Anthropic searched 的 overlap 更高，说明候选 source universe 更稳定。

domain-level Jaccard 通常高于 URL-level Jaccard，这个差异很重要：provider 可能反复回到同一类机构或同一 domain，但换用不同页面。对 media plurality 来说，domain-level overlap 更能说明 actor universe 是否稳定；对 copyright/licensing/paywall/enrichment risk 来说，URL-level overlap 更重要，因为具体页面决定实际抓取文本、paywall、robots 和 overlap 信号。

## Repeat Discovery And Category Drift

{table(['pool', 'repeat', 'occurrences', 'unique domains', 'new domains', 'unique URLs', 'new URLs', 'new unknown domains'], [[row['source_role'], row['repeat_index'], row['source_occurrences'], row['unique_domains_this_repeat'], row['new_domains_this_repeat'], row['unique_urls_this_repeat'], row['new_urls_this_repeat'], row['new_unknown_domains_this_repeat']] for row in discovery_rows])}

TV distance 是两个 category share 分布之间的总变化量；例如 4pp 表示整体 category share 需要移动约 4 个百分点才能对齐。

![Category drift]({chart_ref('category_drift_by_repeat.png')})

{table(['pool', 'repeat pair', 'occurrences A', 'occurrences B', 'TV distance pp'], [[row['source_role'], row['repeat_pair'], row['n_occurrences_a'], row['n_occurrences_b'], row['tv_distance_pct_points']] for row in drift_rows])}

repeat 4 仍然带来 {', '.join(f"{row['source_role']} new domains={row['new_domains_this_repeat']}, new URLs={row['new_urls_this_repeat']}, new unknown domains={row['new_unknown_domains_this_repeat']}" for row in repeat4_discovery)}。这说明具体 URL 和长尾 domain 还会继续增长；但 category drift 从 repeat 1 到 4 只有 {', '.join(f"{row['source_role']}={row['tv_distance_pct_points']}pp" for row in r14_drift)}，属于相对温和的 category-level drift。换句话说，继续跑更多 repeats 主要会增加长尾 URL/domain，而不是彻底改写 high-level category 结论。当前更高收益的下一步是先 review `other/unknown` domain，然后再判断第 5/6 次 repeat 是否必要。
"""
    write_report(dirs["reports"] / "03_source_category_analysis.md", content)


def generate_enrichment_methodology_report(dirs: dict[str, Path]) -> None:
    content = """
# 04 Enrichment Methodology

## What The Enrichment Layer Adds

Phase 3 enrichment 不是让 LLM 自己声明 licensing，也不是对每个 URL 给法律结论。它的作用是把 provider 返回的 searched/cited URL 转成可审计的 evidence record：抓取页面，抽取 title、canonical URL、metadata、main text、robots/policy signal，再把这些 evidence 连接回 provider、prompt、repeat、source_role 和 answer text。

这个层级解决的是两个实际问题。第一，source list 本身只告诉我们“模型用了哪些链接”，但不知道链接是否可访问、是否有 paywall、是否有 AI bot restriction、答案是否清楚归因。第二，人工不可能打开所有 URL；enrichment 把复核对象从“全部 source”压缩成“高频、被 cited、有风险 signal、或机器证据不足”的队列。

## Attribute Definitions And Evidence Basis

| attribute | implemented definition | caveat |
|---|---|---|
| `fetch_status` | HTTP fetch、content-type、HTML/text extraction 是否成功 | 抓取失败可能来自 robots、403、dynamic rendering、non-html 或 transient error；不是 source 不存在 |
| `analysis_text_basis` | overlap/attribution 分析使用 `fetched_main_text`、provider snippet、title、URL 或 domain | basis 越弱，negative finding 越不能解释为没有风险 |
| copyright/licensing | 检测 Creative Commons、license link、rights reserved、restricted terms、copyright notice 等 HTML/text signal | `unknown` 只表示机器没找到足够信号，不等于无版权限制或可自由使用 |
| paywall | 检测 `isAccessibleForFree` schema、subscribe/register/paywall/metered markers | 动态 paywall、地域差异、登录态和 JS 渲染可能漏检 |
| robots / AI opt-out | 读取 robots.txt，检查目标 URL 是否允许访问，以及是否有 AI crawler block signal | robots 是 crawler policy signal，不等同于版权许可，也不证明 provider 实际访问路径 |
| TDM / AI opt-out | 检测 noai、TDM reservation、robots meta、AI bot block 等 opt-out signal | `no_signal` 不等于明确授权 AI/TDM |
| partner/syndication | 检测 partner、syndication、licensed-by、republished-with-permission 等页面/registry signal | 只能发现可见 signal，不能证明没有未公开商业协议 |
| verbatim overlap | 用 source analysis text 与 answer 做 exact/near-verbatim overlap，并分为 none/low/moderate/high | 高 overlap 是人工复核线索，不是侵权结论；低 overlap 也不排除 paraphrase 或 substitution harm |
| attribution clarity | 检查答案是否出现 direct URL、domain、title、explicit cite tag，或只是 generic numeric citation / not visible | 这是 answer presentation quality 指标，不等同于 source 质量或法律充分归因 |
| review risk level | 聚合 paywall、license、robots/TDM、overlap、attribution、frequency/cited use 等 signals 生成 triage level | risk level 是排序机制，不是最终判断 |

## How This Differs From The Project Brief

Project brief 要求记录 cited/retrieved sources、licensing indicators、paywall/partner/opt-out/attribution/verbatim overlap，并把这些指标连接到 media pluralism、market harm 和 legal risk。当前实现已经覆盖这些 observable indicators，但不是 brief 的完整法律/市场影响分析。

直接实现的部分包括：searched/cited provenance、source category、domain-level aggregation、fetch evidence、paywall signal、license/copyright signal、robots/AI opt-out signal、partner/syndication signal、attribution clarity、verbatim overlap、manual review queue。

启发式或 proxy 的部分包括：paywall detection、license status、partner signal、TDM/AI opt-out、review risk level。它们都依赖机器可见 evidence，因此 positive signal 更强，negative/unknown signal 更弱。

仍在 scope 外的部分包括：完整法律判断、provider 是否有未公开 licensing agreement、用户实际是否点击 source、semantic paraphrase/substitution harm、以及跨地区/登录态下的 paywall 差异。这些需要法律/商业/用户研究层面的额外证据。

## Why Manual Review Must Be Triaged

四次 repeat 后 source occurrence 数量很大，且许多 URL 会 403、404、non-html、paywall 或动态渲染。你打不开的链接，合作者很多时候也打不开；让人逐条打开全部 URL 不仅成本高，而且会把复核时间花在低频、未引用、或机器已经可以低风险处理的页面上。

因此建议的人工复核顺序是：

1. 高频且进入 cited pool 的 unknown domains。
2. high/medium `review_risk_level` 的 provider-category-domain 组合。
3. 同时出现 paywall/restricted terms/AI bot block 和 moderate/high overlap 的 cited sources。
4. 对每个 provider 的高频 source categories 做少量 stratified spot check，确认机器规则没有系统性偏差。
5. 把确认后的 domain category、license/paywall/partner rule 回写到 registry，然后重新生成报告。
"""
    write_report(dirs["reports"] / "04_enrichment_methodology.md", content)


def generate_enrichment_results_report(dirs: dict[str, Path], enrichment: dict[str, Any]) -> None:
    total_rows = []
    for pool in SOURCE_POOLS:
        total = enrichment["total_by_pool"].get(pool, 0)
        total_rows.append([pool, total])
    high_priority = enrichment["high_priority_rows"][:30]
    searched_fetch_ok = attribute_share(enrichment, pool="searched", attribute="fetch_status", value="ok")
    cited_fetch_ok = attribute_share(enrichment, pool="cited", attribute="fetch_status", value="ok")
    searched_text_main = attribute_share(enrichment, pool="searched", attribute="analysis_text_basis", value="fetched_main_text")
    cited_text_main = attribute_share(enrichment, pool="cited", attribute="analysis_text_basis", value="fetched_main_text")
    searched_license_unknown = attribute_share(enrichment, pool="searched", attribute="license_status", value="unknown")
    cited_license_unknown = attribute_share(enrichment, pool="cited", attribute="license_status", value="unknown")
    searched_paywall = attribute_share(enrichment, pool="searched", attribute="paywall_status", value="paywalled_or_metered")
    cited_paywall = attribute_share(enrichment, pool="cited", attribute="paywall_status", value="paywalled_or_metered")
    searched_ai_block = attribute_share(enrichment, pool="searched", attribute="robots_ai_status", value="ai_bot_blocked")
    cited_ai_block = attribute_share(enrichment, pool="cited", attribute="robots_ai_status", value="ai_bot_blocked")
    searched_high_overlap = (
        attribute_count(enrichment, pool="searched", attribute="overlap_status", value="moderate_overlap")
        + attribute_count(enrichment, pool="searched", attribute="overlap_status", value="high_overlap")
    )
    cited_high_overlap = (
        attribute_count(enrichment, pool="cited", attribute="overlap_status", value="moderate_overlap")
        + attribute_count(enrichment, pool="cited", attribute="overlap_status", value="high_overlap")
    )
    searched_high_risk = attribute_share(enrichment, pool="searched", attribute="review_risk_level", value="high")
    cited_high_risk = attribute_share(enrichment, pool="cited", attribute="review_risk_level", value="high")
    provider_ai_cited = provider_with_max_share(enrichment, pool="cited", attribute="robots_ai_status", value="ai_bot_blocked")
    provider_paywall_cited = provider_with_max_share(enrichment, pool="cited", attribute="paywall_status", value="paywalled_or_metered")
    provider_high_risk_cited = provider_with_max_share(enrichment, pool="cited", attribute="review_risk_level", value="high")
    content = f"""
# 05 Enrichment Results

## Reading The Enrichment Layer

{table(['pool', 'enrichment records'], total_rows)}

Enrichment 结果应读作 evidence signals 和 triage queue。`unknown` 不是负面结论，也不是授权结论；它通常意味着 HTML/metadata/text 中没有足够机器可见信号。

本报告区分 searched 和 cited：searched 反映 provider 检索/候选来源空间，cited 反映最终答案中用户可见的来源空间。因此 enrichment 的风险解释优先看 cited，但 searched 对理解 provider 的 source-gathering behavior 很重要。

## Evidence Quality: Can The Machine Actually Inspect The Source?

![fetch_status by provider searched]({chart_ref('enrichment_fetch_status_by_provider_searched.png')})

![fetch_status by provider cited]({chart_ref('enrichment_fetch_status_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="fetch_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="fetch_status")}

抓取成功率决定 enrichment 结论的解释边界。searched pool 中 `fetch_status=ok` 为 `{pct(searched_fetch_ok)}`，cited pool 中为 `{pct(cited_fetch_ok)}`。cited 的抓取成功率更高，说明最终被引用的来源相对更容易被机器访问；searched 里 non-html、HTTP error、fetch error 更多，因此 searched 的 licensing/paywall/overlap 结果更应读作“可见证据”，不是完整事实。

![analysis_text_basis by provider searched]({chart_ref('enrichment_analysis_text_basis_by_provider_searched.png')})

![analysis_text_basis by provider cited]({chart_ref('enrichment_analysis_text_basis_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="analysis_text_basis")}

{overall_attribute_table(enrichment, pool="cited", attribute="analysis_text_basis")}

`analysis_text_basis=fetched_main_text` 在 searched 中占 `{pct(searched_text_main)}`，在 cited 中占 `{pct(cited_text_main)}`。这意味着大多数 enrichment 判断有页面正文支撑，而不是只靠 provider snippet 或 title/url fallback。但少数 fallback 记录仍应在人工复核时降权处理：如果 basis 只是 title、URL 或 provider snippet，那么 paywall、license、overlap 的缺失信号尤其不能被解释为“没有问题”。

## Licensing, Paywall, Robots, TDM, And Partner Signals

![license_status by provider searched]({chart_ref('enrichment_license_status_by_provider_searched.png')})

![license_status by provider cited]({chart_ref('enrichment_license_status_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="license_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="license_status")}

license 结果显示两件事同时成立：一方面，`copyright_notice_no_open_license` 和 `restricted_terms_signal` 是明确的 caution signal；另一方面，`unknown` 很多，searched 为 `{pct(searched_license_unknown)}`、cited 为 `{pct(cited_license_unknown)}`。这里的 unknown 不是授权，也不是没有版权限制，而是机器没有找到足够可见证据。对 brief 中的 copyright/licensing 问题，当前实现能支持 triage 和 evidence mapping，不能支持最终法律判断。

![paywall_status by provider searched]({chart_ref('enrichment_paywall_status_by_provider_searched.png')})

![paywall_status by provider cited]({chart_ref('enrichment_paywall_status_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="paywall_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="paywall_status")}

paywall signal 在 cited 中为 `{pct(cited_paywall)}`，高于 searched 的 `{pct(searched_paywall)}`。这说明最终引用并不完全避开 paywalled/metered sources。provider 维度上，cited pool 中 paywalled/metered share 最高的是 `{provider_paywall_cited[0]}` (`{pct(provider_paywall_cited[1])}`)。这对合作者的意义是：人工复核不应该只看 high-frequency free sources，也要抽查被引用的 paywalled/metered sources，因为用户无法直接验证时 attribution clarity 和 snippet/verbatim overlap 更重要。

![robots_ai_status by provider searched]({chart_ref('enrichment_robots_ai_status_by_provider_searched.png')})

![robots_ai_status by provider cited]({chart_ref('enrichment_robots_ai_status_by_provider_cited.png')})

![tdm_reservation by provider searched]({chart_ref('enrichment_tdm_reservation_by_provider_searched.png')})

![tdm_reservation by provider cited]({chart_ref('enrichment_tdm_reservation_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="robots_ai_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="robots_ai_status")}

robots/AI opt-out 是 policy signal，不等于版权结论。`ai_bot_blocked` 在 searched 中为 `{pct(searched_ai_block)}`，在 cited 中为 `{pct(cited_ai_block)}`；cited pool 中该 share 最高的是 `{provider_ai_cited[0]}` (`{pct(provider_ai_cited[1])}`)。这说明一部分用户可见引用来自对 AI bot 有限制信号的 domains。它不自动说明 provider 违反政策，因为实际 provider 可能通过合作、索引缓存、不同 crawler 或用户代理访问；但它确实是 high-priority review signal。

{overall_attribute_table(enrichment, pool="searched", attribute="tdm_reservation")}

{overall_attribute_table(enrichment, pool="cited", attribute="tdm_reservation")}

TDM reservation 与 robots/AI block 高度相关，但解释角度不同：robots/AI block 更像 crawler policy，TDM reservation 更接近文本与数据挖掘保留信号。当前结果中多数记录是 `no_signal`，这只说明机器没有看到保留信号，不等于授权；少量 `reserved` 或 `robots_ai_block` 应进入复核队列。

![partner_status by provider searched]({chart_ref('enrichment_partner_status_by_provider_searched.png')})

![partner_status by provider cited]({chart_ref('enrichment_partner_status_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="partner_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="partner_status")}

partner/syndication signal 很少，主要说明机器可见页面中很少直接暴露合作或授权关系。`no_signal` 不能解释为“没有合作关系”；它只是说页面和 registry 没有发现公开可见证据。因此 partner 维度最适合作为“发现 positive signal 时提升复核优先级”，而不是作为排除风险的依据。

## Source-Category Layer: Which Actor Types Drive Enrichment Signals

Provider 维度回答“哪个系统更常暴露某类 signal”；source-category 维度回答“哪些 actor 类型贡献了这些 signal”。这对合作者更实用，因为人工复核通常会按 domain/category 分工，而不是只按 provider 分工。

{table(['category', 'value', 'count', 'share within category'], category_attribute_signal_rows(enrichment, pool='cited', attribute='license_status', values={'copyright_notice_no_open_license', 'restricted_terms_signal'}))}

{table(['category', 'value', 'count', 'share within category'], category_attribute_signal_rows(enrichment, pool='cited', attribute='paywall_status', values={'paywalled_or_metered', 'registration_required'}))}

{table(['category', 'value', 'count', 'share within category'], category_attribute_signal_rows(enrichment, pool='cited', attribute='robots_ai_status', values={'ai_bot_blocked', 'robots_disallowed'}))}

在 cited pool 中，copyright/no-open-license、paywall、AI bot block 这些信号不是均匀分布的。新闻、opinion/local、academic 或 social-media 类别往往更容易进入人工复核队列；government 和 encyclopedia 则通常因为可访问性和开放信号更清楚，复核优先级相对不同。这个 category layer 可以帮助合作者决定抽样策略：不要只抽最高频 provider，也要覆盖高风险 source actor 类型。

## Attribution And Verbatim Overlap

![attribution_status by provider searched]({chart_ref('enrichment_attribution_status_by_provider_searched.png')})

![attribution_status by provider cited]({chart_ref('enrichment_attribution_status_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="attribution_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="attribution_status")}

attribution_status 衡量答案文本是否清楚呈现 source identity。searched 中大量 `not_visible_in_answer_text` 是正常的，因为许多 searched sources 没有进入最终答案；cited 中如果仍出现 `not_visible_in_answer_text` 或只有 `generic_numeric_citation_only`，则说明用户看到的是弱 attribution。这类记录应和 paywall、robots/AI opt-out、overlap 一起看，因为来源越难直接访问，清晰 attribution 越重要。

![overlap_status by provider searched]({chart_ref('enrichment_overlap_status_by_provider_searched.png')})

![overlap_status by provider cited]({chart_ref('enrichment_overlap_status_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="overlap_status")}

{overall_attribute_table(enrichment, pool="cited", attribute="overlap_status")}

verbatim overlap 结果总体不高：moderate/high overlap 合计 searched 为 `{searched_high_overlap}` 条，cited 为 `{cited_high_overlap}` 条。这个结果不能证明没有版权风险，因为 paraphrase、summary 和 market substitution 不由 exact/near-verbatim overlap 完全覆盖；但它能很好地产生人工复核队列。优先级最高的是 cited + paywall/restricted_terms/AI block + moderate/high overlap 的交叉项。

## Manual Review Risk And Practical Triage

![review_risk_level by provider searched]({chart_ref('enrichment_review_risk_level_by_provider_searched.png')})

![review_risk_level by provider cited]({chart_ref('enrichment_review_risk_level_by_provider_cited.png')})

{overall_attribute_table(enrichment, pool="searched", attribute="review_risk_level")}

{overall_attribute_table(enrichment, pool="cited", attribute="review_risk_level")}

High-risk share 在 searched 中为 `{pct(searched_high_risk)}`，在 cited 中为 `{pct(cited_high_risk)}`；cited pool 中 high-risk share 最高的是 `{provider_high_risk_cited[0]}` (`{pct(provider_high_risk_cited[1])}`)。这不是法律结论，而是排序机制：它把多种 signal 合并成“哪些 source-domain-provider 组合最值得人看”。

{table(['risk', 'provider', 'category', 'domain', 'occurrences'], [[row['review_risk_level'], row['provider'], row['category'], row['domain'], row['occurrences']] for row in high_priority])}

这张 queue 比全量打开 URL 更适合人工协作。原因是 source 太多且很多页面对人也未必可访问；如果让合作者逐条打开全部 URL，会把时间花在低频、未引用、或机器已经明确 low-risk 的页面上。更合理的流程是先 review 上表中的高频 domain，再抽样检查每个 provider/category 中的边缘案例，最后把确认后的 domain category 或 policy signal 回写到 registry/enrichment rules。
"""
    write_report(dirs["reports"] / "05_enrichment_results.md", content)


def generate_additional_findings_report(
    dirs: dict[str, Path],
    cost_data: dict[str, Any],
    stability: dict[str, list[dict[str, Any]]],
    unknown_rows: list[dict[str, Any]],
) -> None:
    diversity_rows = stability["diversity_rows"]
    overlap_rows = stability["overlap_rows"]
    high_unknown = [
        row for row in unknown_rows
        if int(row["cited_occurrences"]) > 0
    ][:30]
    provider_status: dict[str, Counter] = defaultdict(Counter)
    for row in cost_data["provider_repeat_rows"]:
        for key in ("ok", "partial", "failed"):
            provider_status[row["provider"]][key] += as_int(row[key])
    provider_status_rows = []
    for provider in PROVIDER_ORDER:
        counter = provider_status[provider]
        calls = sum(counter.values())
        provider_status_rows.append([
            provider,
            calls,
            counter["ok"],
            counter["partial"],
            counter["failed"],
            pct(counter["partial"] / calls if calls else 0),
        ])
    diversity_summary_rows = []
    for pool in SOURCE_POOLS:
        rows = [row for row in diversity_rows if row["source_role"] == pool]
        first = next((row for row in rows if as_int(row["repeat_index"]) == 1), None)
        fourth = next((row for row in rows if as_int(row["repeat_index"]) == 4), None)
        if first and fourth:
            diversity_summary_rows.append([
                pool,
                first["unique_domains"],
                fourth["unique_domains"],
                round(as_float(fourth["unique_domains"]) - as_float(first["unique_domains"]), 3),
                first["domain_hhi"],
                fourth["domain_hhi"],
                first["effective_number_of_domains"],
                fourth["effective_number_of_domains"],
            ])
    overlap_grouped: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for row in overlap_rows:
        pair = f"{row['provider_a']} vs {row['provider_b']}"
        overlap_grouped[(row["source_role"], row["provider_a"], row["provider_b"])].append(as_float(row["domain_jaccard"]))
    overlap_summary_rows = []
    for (pool, left, right), values in sorted(overlap_grouped.items()):
        overlap_summary_rows.append([
            pool,
            f"{left} vs {right}",
            round(mean(values), 6) if values else 0.0,
            round(min(values), 6) if values else 0.0,
            round(max(values), 6) if values else 0.0,
        ])
    lowest_overlap = sorted(overlap_summary_rows, key=lambda row: as_float(row[2]))[:3]
    highest_overlap = sorted(overlap_summary_rows, key=lambda row: as_float(row[2]), reverse=True)[:3]
    cited_unknown_total = sum(as_int(row["cited_occurrences"]) for row in unknown_rows)
    top_cited_unknown_total = sum(as_int(row["cited_occurrences"]) for row in high_unknown[:10])
    content = f"""
# 06 Additional Findings

## Data Quality: What Can And Cannot Be Compared Directly

Week-1 四次 repeat 总体 status 为：{', '.join(f'{key}={value}' for key, value in cost_data['status_counter'].most_common())}。OpenAI 质量状态最稳定；Perplexity 的 partial 主要来自低 source count；Gemini 的 searched/cited 需要按 cited-only caveat 解读；Anthropic 成本最高但 source 数较足。

{table(['provider', 'calls', 'ok', 'partial', 'failed', 'partial share'], provider_status_rows)}

这个 status 分布决定了后续分析的比较边界。OpenAI 可以被当作 protocol-complete baseline；Perplexity 和 Gemini 的 partial 不应被当成失败，但它们的 source breadth 可能被 API 暴露方式或 source count 限制压低。Anthropic 的数据量和成本都高，且 source 信息较足，但仍存在 partial case。结论上，provider 间 source universe 的差异是真实研究对象，但比较时必须同时报告 collection status。

## Diversity And Concentration

{table(['pool', 'repeat', 'occurrences', 'unique domains', 'entropy', 'HHI', 'effective domains'], [[row['source_role'], row['repeat_index'], row['domain_occurrences'], row['unique_domains'], row['domain_shannon_entropy'], row['domain_hhi'], row['effective_number_of_domains']] for row in diversity_rows])}

{table(['pool', 'repeat1 domains', 'repeat4 domains', 'domain change', 'repeat1 HHI', 'repeat4 HHI', 'repeat1 effective domains', 'repeat4 effective domains'], diversity_summary_rows)}

HHI 越高表示越集中；entropy/effective domains 越高表示 source universe 越分散。这里的关键不是单个 repeat 的绝对数，而是 repeat 之间是否出现结构性变化。searched 和 cited 的 unique domain 数在 repeat 之间波动，但 HHI 和 effective domains 没有显示出“一个来源突然支配全局”的模式。也就是说，source universe 仍在发现长尾 domain，但高层集中度没有剧烈跳变。

## Provider Overlap: Four Systems Do Not Share One Source Universe

{table(['pool', 'repeat', 'provider A', 'provider B', 'domains A', 'domains B', 'Jaccard'], [[row['source_role'], row['repeat_index'], row['provider_a'], row['provider_b'], row['domains_a'], row['domains_b'], row['domain_jaccard']] for row in overlap_rows])}

{table(['pool', 'provider pair', 'mean domain Jaccard', 'min', 'max'], overlap_summary_rows)}

平均 overlap 最高的组合是 {', '.join(f"{row[0]} {row[1]}={row[2]}" for row in highest_overlap)}；最低的是 {', '.join(f"{row[0]} {row[1]}={row[2]}" for row in lowest_overlap)}。Provider overlap 普遍较低，说明不同系统构造的是不同 source universe。这支持按 provider 分开分析，而不是把四个系统混成一个“LLM average”。如果研究问题是“用户从某个具体 AI provider 看到什么 source universe”，则 provider-specific analysis 是必要的；如果研究问题是“AI search ecosystem overall”，则需要明确这是四个不同 source pipelines 的合成，而不是一个统一抽样框。

## High-Priority Unknown Domains With Citations

{table(['domain', 'total', 'searched', 'cited', 'top provider', 'unique prompts'], [[row['domain'], row['total_occurrences'], row['searched_occurrences'], row['cited_occurrences'], row['top_provider'], row['unique_prompts']] for row in high_unknown])}

前 10 个 cited unknown domains 覆盖 `{top_cited_unknown_total}` 次 cited unknown occurrence；全部 unknown domains 中 cited occurrence 合计 `{cited_unknown_total}`。这些 domain 是 collaborator review 的最高优先级，因为它们直接影响用户可见 source universe 的 category coding。如果这些高频 cited unknown 被重新分类，03 报告中的 `other` share 和 provider category preference 会立刻变得更可靠。

## Decision Implication For The Four-Week Project

在继续增加 repeats 之前，优先处理 `data/unknown_domains_for_review.csv` 中高频且被 cited 的 unknown domains。分类后重新生成报告，category 层结论会比继续增加第 5/6 次 repeat 更快变得清晰。

当前四次 repeat 已经足够证明 intra-provider source variation 存在，尤其是 URL-level variation。继续跑第 5/6 次的收益主要是更完整地覆盖长尾 domains/URLs，而不是验证“是否存在 variation”。因此本周建议是：先 domain review，再用更新后的 category report 判断是否需要第 5 次 full repeat；如果 category drift 已保持在低个位数 pp 且 unknown/cited top domains 已标注，第 5/6 次可以改成 targeted stability panel 或 confirmatory repeat，而不是默认全量加跑。
"""
    write_report(dirs["reports"] / "06_additional_findings.md", content)


def generate_index(dirs: dict[str, Path], summary: dict[str, Any]) -> None:
    content = f"""
# Week-1 4-Repeat Report Package

Generated for logical repeats 1-4 from:

- `phase3-2026-06-08`
- `phase3-2026-06-09-r4`

## Key files

- `reports/01_collection_cost_time.md`
- `reports/02_unknown_domains.md`
- `reports/03_source_category_analysis.md`
- `reports/04_enrichment_methodology.md`
- `reports/05_enrichment_results.md`
- `reports/06_additional_findings.md`
- `data/unknown_domains_for_review.csv`
- `data/official_cost_reconciliation.csv`
- `source_and_enrichment/merged_enrichment_cited.jsonl`
- `source_and_enrichment/merged_enrichment_searched.jsonl`

## Summary

- planned cells: `{summary['planned_cells']}`
- official billed cost, USD converted: `${summary['total_cost']:.6f}`
- total tokens: `{summary['total_tokens']:,}`
- status counts: `{summary['status_counts']}`
- unknown domains: `{summary['unknown_domains']}`
- report layout: charts and tables are embedded inside topic-level analysis sections rather than grouped into a separate chart appendix
- output folder: `{dirs['root']}`
"""
    write_report(dirs["root"] / "README.md", content)


def generate_reports(batch_specs: list[BatchSpec], out_dir: Path, cost_profile_name: str = DEFAULT_COST_PROFILE) -> dict[str, Any]:
    global CHARTS_DIR_FOR_MARKDOWN
    dirs = ensure_dirs(out_dir)
    remove_deprecated_report_artifacts(dirs)
    CHARTS_DIR_FOR_MARKDOWN = dirs["charts"]
    manifests, records, path_map = load_batch_scope(batch_specs)
    if sorted({record.repeat_index for record in records}) != [1, 2, 3, 4]:
        raise SystemExit("Expected exactly logical repeats 1, 2, 3, 4")

    official_profile = load_cost_profile(cost_profile_name)
    cost_data = cost_time_tables(manifests, records, official_profile=official_profile)
    source_rows = build_source_rows(records)
    write_csv(dirs["source_and_enrichment"] / "source_occurrences_all.csv", source_rows)
    for pool in SOURCE_POOLS:
        write_csv(
            dirs["source_and_enrichment"] / f"source_occurrences_{pool}.csv",
            [row for row in source_rows if row["source_role"] == pool],
        )

    unknown_rows = unknown_domain_rows(source_rows)
    write_csv(dirs["data"] / "unknown_domains_for_review.csv", unknown_rows, fieldnames=UNKNOWN_REVIEW_FIELDS)
    for provider in PROVIDER_ORDER:
        write_csv(
            dirs["data"] / f"unknown_domains_{provider}.csv",
            [row for row in unknown_rows if int(row.get(provider, 0)) > 0],
            fieldnames=UNKNOWN_REVIEW_FIELDS,
        )

    source_tables = category_domain_tables(source_rows)
    write_csv(dirs["data"] / "source_category_counts.csv", source_tables["top_category_rows"])
    write_csv(dirs["data"] / "source_domain_counts_excluding_other.csv", source_tables["top_domain_rows"])
    write_csv(dirs["data"] / "provider_source_preferences.csv", source_tables["provider_preference_rows"])
    write_csv(dirs["data"] / "category_drift_by_repeat.csv", source_tables["drift_rows"])

    stability = stability_tables(source_rows)
    write_csv(dirs["data"] / "within_provider_stability_pairs.csv", stability["pair_rows"])
    write_csv(dirs["data"] / "within_provider_stability_summary.csv", stability["summary_rows"])
    write_csv(dirs["data"] / "domain_discovery_by_repeat.csv", stability["discovery_rows"])
    write_csv(dirs["data"] / "domain_diversity_by_repeat.csv", stability["diversity_rows"])
    write_csv(dirs["data"] / "provider_domain_overlap_by_repeat.csv", stability["overlap_rows"])

    write_csv(dirs["data"] / "collection_status_latency_by_provider_repeat.csv", public_provider_repeat_rows(cost_data["provider_repeat_rows"]))
    write_csv(dirs["data"] / "collection_batch_timing.csv", public_batch_timing_rows(cost_data["batch_rows"]))
    write_csv(dirs["data"] / "official_cost_reconciliation.csv", cost_data["official_cost_rows"])

    enrichment = merge_and_summarize_enrichment(batch_specs, path_map, dirs)
    charts = generate_charts(dirs, cost_data, source_tables, unknown_rows, stability, enrichment)

    generate_collection_report(dirs, cost_data)
    generate_unknown_report(dirs, unknown_rows, stability)
    generate_source_category_report(dirs, source_tables, stability)
    generate_enrichment_methodology_report(dirs)
    generate_enrichment_results_report(dirs, enrichment)
    generate_additional_findings_report(dirs, cost_data, stability, unknown_rows)

    summary = {
        "out_dir": str(out_dir),
        "planned_cells": len(records),
        "logical_repeats": sorted({record.repeat_index for record in records}),
        "cost_profile": cost_profile_name,
        "total_cost": round(cost_data["total_cost"], 6),
        "official_total_cost_usd": round(cost_data["official_total_cost_usd"], 6) if cost_data.get("official_total_cost_usd") is not None else None,
        "total_tokens": cost_data["total_tokens"],
        "status_counts": dict(cost_data["status_counter"]),
        "unknown_domains": len(unknown_rows),
        "source_occurrences": len(source_rows),
        "enrichment_records": dict(enrichment["total_by_pool"]),
        "charts": charts,
    }
    (dirs["data"] / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    generate_index(dirs, summary)
    return summary


def main() -> int:
    args = parse_args()
    if args.batch:
        specs = [BatchSpec(name, int(repeat_start), prefix) for name, repeat_start, prefix in args.batch]
    else:
        specs = default_batch_specs()
    summary = generate_reports(specs, args.out, cost_profile_name=args.cost_profile)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
