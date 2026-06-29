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
