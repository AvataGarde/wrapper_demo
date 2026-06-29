from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from app.dashboard_lib.access_mode import require_write_enabled
from src.domains import extract_domain


ACTION_COLUMNS = {
    "collaborator_category",
    "confirmed_category",
    "category",
    "suggested_category",
    "collaborator_publisher",
    "publisher",
    "collaborator_notes",
    "notes",
    "remove",
}

EVIDENCE_OUTPUT_COLUMNS = [
    "review_risk_level",
    "provider",
    "category",
    "domain",
    "occurrences",
    "evidence_status",
    "suggested_georgia_review_status",
    "match_level",
    "sample_count",
    "sample_urls",
    "sample_titles",
    "sample_source_roles",
    "sample_prompts",
    "sample_repeats",
    "sample_evidence_excerpt",
]


@dataclass(frozen=True)
class AnnotationValidation:
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    rows: int
    actionable_rows: int
    proposed_changes: pd.DataFrame


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "remove", "skip"}


def _first_nonblank(row: pd.Series, columns: list[str]) -> str:
    for column in columns:
        if column in row and str(row[column]).strip() and str(row[column]).strip().lower() != "nan":
            return str(row[column]).strip()
    return ""


def _text(value: Any) -> str:
    text = str(value).strip()
    return "" if not text or text.lower() == "nan" else text


def _shorten(value: Any, limit: int = 220) -> str:
    text = " ".join(_text(value).split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def _join_unique(values: list[Any], *, limit: int = 3, item_limit: int = 180) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        text = _shorten(value, item_limit)
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(text)
        if len(out) >= limit:
            break
    return " | ".join(out)


def _normalized_column(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        return pd.Series([""] * len(df), index=df.index)
    return df[column].fillna("").astype(str).str.strip().str.lower()


def _url_series(df: pd.DataFrame) -> pd.Series:
    urls = pd.Series([""] * len(df), index=df.index, dtype="object")
    for column in ("normalized_url", "url", "resolved_url"):
        if column in df.columns:
            values = df[column].fillna("").astype(str).str.strip()
            urls = urls.where(urls.astype(str).str.strip().ne(""), values)
    return urls


def build_enrichment_review_evidence_table(
    review_queue: pd.DataFrame,
    occurrence_rows: pd.DataFrame,
    *,
    max_samples_per_row: int = 3,
) -> pd.DataFrame:
    """Attach URL-level evidence samples to aggregate enrichment review rows.

    File 02 is an aggregate provider/category/domain queue. This helper keeps
    that row unit intact and adds representative source occurrence URLs where
    the package contains them. It never fabricates a URL: rows without matching
    occurrences are marked as needing a URL sample.
    """
    if review_queue.empty:
        return pd.DataFrame(columns=EVIDENCE_OUTPUT_COLUMNS)

    queue = review_queue.copy()
    occurrences = occurrence_rows.copy() if occurrence_rows is not None else pd.DataFrame()
    if occurrences.empty:
        rows = []
        for _, row in queue.iterrows():
            rows.append(
                {
                    "review_risk_level": _text(row.get("review_risk_level")),
                    "provider": _text(row.get("provider")),
                    "category": _text(row.get("category")),
                    "domain": _text(row.get("domain")),
                    "occurrences": row.get("occurrences", ""),
                    "evidence_status": "no_matching_url",
                    "suggested_georgia_review_status": "needs_url_sample",
                    "match_level": "none",
                    "sample_count": 0,
                    "sample_urls": "",
                    "sample_titles": "",
                    "sample_source_roles": "",
                    "sample_prompts": "",
                    "sample_repeats": "",
                    "sample_evidence_excerpt": "",
                }
            )
        return pd.DataFrame(rows, columns=EVIDENCE_OUTPUT_COLUMNS)

    occ_provider = _normalized_column(occurrences, "provider")
    occ_domain = _normalized_column(occurrences, "domain")
    occ_category = _normalized_column(occurrences, "category")
    occ_urls = _url_series(occurrences)

    rows: list[dict[str, Any]] = []
    for _, row in queue.iterrows():
        provider = _text(row.get("provider"))
        category = _text(row.get("category"))
        domain = _text(row.get("domain"))
        provider_key = provider.lower()
        category_key = category.lower()
        domain_key = domain.lower()

        exact = (occ_provider == provider_key) & (occ_domain == domain_key) & (occ_category == category_key)
        provider_domain = (occ_provider == provider_key) & (occ_domain == domain_key)
        domain_category = (occ_domain == domain_key) & (occ_category == category_key)
        domain_only = occ_domain == domain_key
        match_level = "none"
        candidates = pd.DataFrame()
        for level, mask in [
            ("provider_domain_category", exact),
            ("provider_domain", provider_domain),
            ("domain_category", domain_category),
            ("domain", domain_only),
        ]:
            matched = occurrences[mask].copy()
            matched = matched[occ_urls.loc[matched.index].astype(str).str.strip().ne("")]
            if not matched.empty:
                candidates = matched
                match_level = level
                break

        if candidates.empty:
            rows.append(
                {
                    "review_risk_level": _text(row.get("review_risk_level")),
                    "provider": provider,
                    "category": category,
                    "domain": domain,
                    "occurrences": row.get("occurrences", ""),
                    "evidence_status": "no_matching_url",
                    "suggested_georgia_review_status": "needs_url_sample",
                    "match_level": "none",
                    "sample_count": 0,
                    "sample_urls": "",
                    "sample_titles": "",
                    "sample_source_roles": "",
                    "sample_prompts": "",
                    "sample_repeats": "",
                    "sample_evidence_excerpt": "",
                }
            )
            continue

        candidates = candidates.copy()
        candidates["_sample_url"] = _url_series(candidates)
        if "source_role" in candidates.columns:
            candidates["_role_priority"] = candidates["source_role"].map({"cited": 0, "searched": 1}).fillna(2)
        else:
            candidates["_role_priority"] = 2
        if "rank" in candidates.columns:
            candidates["_rank_sort"] = pd.to_numeric(candidates["rank"], errors="coerce").fillna(999999)
        else:
            candidates["_rank_sort"] = 999999
        if "repeat_index" in candidates.columns:
            candidates["_repeat_sort"] = pd.to_numeric(candidates["repeat_index"], errors="coerce").fillna(999999)
        else:
            candidates["_repeat_sort"] = 999999
        candidates = candidates.sort_values(["_role_priority", "_rank_sort", "_repeat_sort"])
        samples = candidates.drop_duplicates(subset=["_sample_url"]).head(max_samples_per_row)

        rows.append(
            {
                "review_risk_level": _text(row.get("review_risk_level")),
                "provider": provider,
                "category": category,
                "domain": domain,
                "occurrences": row.get("occurrences", ""),
                "evidence_status": "sample_url_available",
                "suggested_georgia_review_status": "review_with_sample_url",
                "match_level": match_level,
                "sample_count": len(samples),
                "sample_urls": _join_unique(list(samples["_sample_url"]), limit=max_samples_per_row, item_limit=260),
                "sample_titles": _join_unique(list(samples["title"]) if "title" in samples.columns else [], limit=max_samples_per_row),
                "sample_source_roles": _join_unique(list(samples["source_role"]) if "source_role" in samples.columns else [], limit=max_samples_per_row, item_limit=40),
                "sample_prompts": _join_unique(list(samples["prompt_id"]) if "prompt_id" in samples.columns else [], limit=max_samples_per_row, item_limit=80),
                "sample_repeats": _join_unique(list(samples["repeat_index"]) if "repeat_index" in samples.columns else [], limit=max_samples_per_row, item_limit=20),
                "sample_evidence_excerpt": _join_unique(list(samples["snippet"]) if "snippet" in samples.columns else [], limit=max_samples_per_row, item_limit=220),
            }
        )

    return pd.DataFrame(rows, columns=EVIDENCE_OUTPUT_COLUMNS)


def validate_annotation_dataframe(df: pd.DataFrame) -> AnnotationValidation:
    errors: list[str] = []
    warnings: list[str] = []
    if "domain" not in df.columns:
        errors.append("The upload must include a domain column.")
    if not (ACTION_COLUMNS & set(df.columns)):
        errors.append(
            "The upload must include at least one action column, such as collaborator_category, collaborator_publisher, collaborator_notes, or remove."
        )

    proposed = proposed_domain_updates(df) if not errors else pd.DataFrame()
    if not proposed.empty and "category" in proposed.columns:
        missing_category = proposed["category"].fillna("").astype(str).str.strip().eq("").sum()
        if missing_category:
            warnings.append(f"{missing_category} proposed rows do not set a category and will only update available metadata.")

    return AnnotationValidation(
        valid=not errors,
        errors=tuple(errors),
        warnings=tuple(warnings),
        rows=len(df),
        actionable_rows=len(proposed),
        proposed_changes=proposed,
    )


def proposed_domain_updates(df: pd.DataFrame) -> pd.DataFrame:
    if "domain" not in df.columns:
        return pd.DataFrame()
    rows: list[dict[str, str]] = []
    for _, row in df.iterrows():
        raw_domain = str(row.get("domain", "")).strip()
        domain = extract_domain(raw_domain)
        if not domain:
            continue
        if "remove" in row and _truthy(row.get("remove")):
            continue
        category = _first_nonblank(row, ["collaborator_category", "confirmed_category", "category", "suggested_category"])
        publisher = _first_nonblank(row, ["collaborator_publisher", "publisher"])
        notes = _first_nonblank(row, ["collaborator_notes", "notes"])
        country = _first_nonblank(row, ["country"])
        outlet_type = _first_nonblank(row, ["outlet_type"])
        if not any([category, publisher, notes, country, outlet_type]):
            continue
        rows.append(
            {
                "domain": domain,
                "category": category,
                "publisher": publisher,
                "country": country,
                "outlet_type": outlet_type,
                "review_note": notes,
            }
        )
    return pd.DataFrame(rows).drop_duplicates(subset=["domain"], keep="last") if rows else pd.DataFrame()


def apply_domain_updates(
    proposed: pd.DataFrame,
    *,
    registry_path: Path,
    reviewed_by: str = "dashboard_upload",
    timestamp: datetime | None = None,
) -> Path:
    require_write_enabled("Updating domains.yaml")
    if proposed.empty:
        raise ValueError("No proposed domain updates to apply.")
    timestamp = timestamp or datetime.now()
    registry_path = registry_path.resolve()
    registry = yaml.safe_load(registry_path.read_text(encoding="utf-8")) or {}
    domains = registry.setdefault("domains", {})
    reviewed_at = timestamp.date().isoformat()

    for _, row in proposed.iterrows():
        domain = str(row.get("domain", "")).strip()
        if not domain:
            continue
        entry = dict(domains.get(domain) or {})
        for source_column, target_key in [
            ("category", "category"),
            ("publisher", "publisher"),
            ("country", "country"),
            ("outlet_type", "outlet_type"),
        ]:
            value = str(row.get(source_column, "")).strip()
            if value and value.lower() != "nan":
                entry[target_key] = value
        note = str(row.get("review_note", "")).strip()
        if note and note.lower() != "nan":
            entry["review_note"] = note
        entry["confidence"] = "collaborator_reviewed"
        entry["reviewed_by"] = reviewed_by
        entry["reviewed_at"] = reviewed_at
        domains[domain] = entry

    backup_path = registry_path.with_name(f"{registry_path.name}.bak.{timestamp.strftime('%Y%m%d_%H%M%S')}")
    backup_path.write_text(registry_path.read_text(encoding="utf-8"), encoding="utf-8")
    registry_path.write_text(yaml.safe_dump(registry, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return backup_path
