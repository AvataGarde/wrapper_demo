from __future__ import annotations

import csv
from pathlib import Path

from src.enrichment.domain_summary import build_domain_summary


POLICY_TEMPLATE_COLUMNS = [
    "domain",
    "review_priority",
    "occurrences",
    "unique_urls",
    "top_review_reasons",
    "example_urls",
    "reviewed_at",
    "reviewer",
    "evidence_url",
    "confidence",
    "notes",
    "license_status",
    "license_type",
    "license_url",
    "paywall_status",
    "is_accessible_for_free",
    "tdm_reservation",
    "opt_out_status",
    "partner_status",
    "partner_provider",
]


def build_policy_template_rows(
    enrichment_jsonl: Path,
    min_occurrences: int = 2,
    priority: set[str] | None = None,
    limit: int | None = None,
) -> list[dict]:
    priority = priority or {"high", "medium"}
    domain_rows = build_domain_summary(enrichment_jsonl, min_occurrences=min_occurrences)
    rows: list[dict] = []
    for row in domain_rows:
        if row["review_priority"] not in priority:
            continue
        rows.append({
            "domain": row["domain"],
            "review_priority": row["review_priority"],
            "occurrences": row["occurrences"],
            "unique_urls": row["unique_urls"],
            "top_review_reasons": row["top_review_reasons"],
            "example_urls": row["example_urls"],
            "reviewed_at": "",
            "reviewer": "",
            "evidence_url": "",
            "confidence": "",
            "notes": "",
            "license_status": "",
            "license_type": "",
            "license_url": "",
            "paywall_status": "",
            "is_accessible_for_free": "",
            "tdm_reservation": "",
            "opt_out_status": "",
            "partner_status": "",
            "partner_provider": "",
        })
    return rows[:limit] if limit else rows


def write_policy_template_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=POLICY_TEMPLATE_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
