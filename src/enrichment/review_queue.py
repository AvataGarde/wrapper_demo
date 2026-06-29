from __future__ import annotations

import csv
import re
from pathlib import Path

from src.domains import is_internal_source
from src.enrichment.jsonl import iter_jsonl


REVIEW_COLUMNS = [
    "review_id",
    "risk_level",
    "review_reasons",
    "provider",
    "prompt_id",
    "source_role",
    "rank",
    "source_visibility",
    "domain",
    "category",
    "category_confidence",
    "manual_review_required",
    "url",
    "title",
    "fetch_status",
    "http_status",
    "analysis_text_basis",
    "content_available_for_analysis",
    "text_available_for_analysis",
    "license_status",
    "license_url",
    "paywall_status",
    "tdm_reservation",
    "robots_allowed",
    "ai_bot_blocked",
    "blocked_ai_agents",
    "partner_status",
    "attribution_status",
    "attribution_score",
    "overlap_status",
    "verbatim_ratio",
    "near_verbatim_ratio",
    "max_sentence_similarity",
    "evidence_summary",
    "matched_sentence",
    "path",
]


def _join(values) -> str:
    if not values:
        return ""
    if isinstance(values, str):
        return values
    return "; ".join(str(value) for value in values if value is not None)


def _compact(text: str | None, limit: int = 500) -> str:
    if not text:
        return ""
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text[:limit]


def _first_context(items: list[dict] | None) -> str:
    for item in items or []:
        context = item.get("context") or item.get("match") or item.get("href") or item.get("url")
        if context:
            return _compact(str(context), limit=300)
    return ""


def evidence_summary(record: dict) -> str:
    source = record.get("source_enrichment") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    metadata = source.get("metadata_json") or {}
    pieces: list[str] = []

    license_evidence = metadata.get("license") or {}
    license_context = (
        _first_context(license_evidence.get("restricted_terms"))
        or _first_context(license_evidence.get("rights_reserved"))
        or _first_context(license_evidence.get("creative_commons"))
    )
    if license_context:
        pieces.append(f"license: {license_context}")

    paywall_evidence = metadata.get("paywall") or {}
    paywall_context = (
        _first_context(paywall_evidence.get("paywall"))
        or _first_context(paywall_evidence.get("registration"))
    )
    if paywall_context:
        pieces.append(f"paywall: {paywall_context}")

    opt_out = metadata.get("opt_out") or {}
    opt_context = _first_context(opt_out.get("opt_out_evidence"))
    if opt_context:
        pieces.append(f"opt_out: {opt_context}")

    partner = metadata.get("partner") or {}
    partner_context = _first_context(partner.get("partner_evidence"))
    if partner_context:
        pieces.append(f"partner: {partner_context}")

    attribution = occurrence.get("attribution_evidence") or []
    attribution_context = _first_context(attribution)
    if attribution_context:
        pieces.append(f"attribution: {attribution_context}")

    overlap = occurrence.get("matched_sentences") or []
    if overlap:
        first = overlap[0]
        pieces.append(
            "overlap: "
            + _compact(first.get("answer_sentence"), 180)
            + " || "
            + _compact(first.get("source_sentence"), 180)
        )

    return _compact(" | ".join(pieces), limit=1200)


def review_row(record: dict) -> dict:
    doc = record.get("source_document") or {}
    source = record.get("source_enrichment") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    metadata = source.get("metadata_json") or {}
    occurrence_metadata = occurrence.get("metadata_json") or {}
    review = metadata.get("review") or {}
    robots = metadata.get("robots") or {}
    matched = occurrence.get("matched_sentences") or []
    first_match = matched[0] if matched else {}
    return {
        "review_id": record.get("enrichment_key") or f"{record.get('path')}|{doc.get('normalized_url')}",
        "risk_level": review.get("review_risk_level") or "unknown",
        "review_reasons": _join(review.get("review_reason_flat")),
        "provider": record.get("provider"),
        "prompt_id": record.get("prompt_id"),
        "source_role": occurrence.get("source_role"),
        "rank": occurrence.get("rank"),
        "source_visibility": occurrence.get("source_visibility"),
        "domain": source.get("domain"),
        "category": source.get("category"),
        "category_confidence": source.get("category_confidence"),
        "manual_review_required": source.get("manual_review_required"),
        "url": doc.get("normalized_url"),
        "title": doc.get("title"),
        "fetch_status": doc.get("fetch_status"),
        "http_status": doc.get("http_status"),
        "analysis_text_basis": (
            occurrence.get("analysis_text_basis")
            or occurrence_metadata.get("analysis_text_basis")
            or (doc.get("metadata_json") or {}).get("analysis_text_basis")
        ),
        "content_available_for_analysis": (
            occurrence.get("content_available_for_analysis")
            if occurrence.get("content_available_for_analysis") is not None
            else occurrence_metadata.get(
                "content_available_for_analysis",
                (doc.get("metadata_json") or {}).get("content_available_for_analysis"),
            )
        ),
        "text_available_for_analysis": (
            occurrence.get("text_available_for_analysis")
            if occurrence.get("text_available_for_analysis") is not None
            else occurrence_metadata.get(
                "text_available_for_analysis",
                (doc.get("metadata_json") or {}).get("text_available_for_analysis"),
            )
        ),
        "license_status": source.get("license_status"),
        "license_url": source.get("license_url"),
        "paywall_status": source.get("paywall_status"),
        "tdm_reservation": source.get("tdm_reservation"),
        "robots_allowed": source.get("robots_allowed"),
        "ai_bot_blocked": source.get("ai_bot_blocked"),
        "blocked_ai_agents": _join(robots.get("blocked_ai_agents")),
        "partner_status": source.get("partner_status"),
        "attribution_status": occurrence.get("attribution_status"),
        "attribution_score": occurrence.get("attribution_score"),
        "overlap_status": occurrence.get("overlap_status"),
        "verbatim_ratio": occurrence.get("verbatim_ratio"),
        "near_verbatim_ratio": occurrence.get("near_verbatim_ratio"),
        "max_sentence_similarity": occurrence.get("max_sentence_similarity"),
        "evidence_summary": evidence_summary(record),
        "matched_sentence": _compact(first_match.get("answer_sentence"), limit=500),
        "path": record.get("path"),
    }


def filter_rows(
    rows: list[dict],
    risk_levels: set[str] | None = None,
    reason_contains: list[str] | None = None,
) -> list[dict]:
    filtered: list[dict] = []
    reason_contains = [item.lower() for item in (reason_contains or [])]
    for row in rows:
        risk = str(row.get("risk_level") or "unknown")
        reasons = str(row.get("review_reasons") or "").lower()
        if risk_levels and risk not in risk_levels:
            continue
        if reason_contains and not any(item in reasons for item in reason_contains):
            continue
        filtered.append(row)
    return filtered


def build_review_rows(
    path: Path,
    risk_levels: set[str] | None = None,
    reason_contains: list[str] | None = None,
    limit: int | None = None,
) -> list[dict]:
    rows = []
    for record in iter_jsonl(path):
        doc = record.get("source_document") or {}
        source = record.get("source_enrichment") or {}
        if source.get("category") == "internal" or is_internal_source(source.get("domain") or doc.get("normalized_url")):
            continue
        rows.append(review_row(record))
    rows = filter_rows(rows, risk_levels=risk_levels, reason_contains=reason_contains)
    rows.sort(key=lambda row: (
        {"high": 0, "medium": 1, "low": 2, "none": 3}.get(str(row.get("risk_level")), 9),
        str(row.get("provider") or ""),
        str(row.get("prompt_id") or ""),
        int(row.get("rank") or 0),
    ))
    return rows[:limit] if limit else rows


def write_review_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def render_review_markdown(rows: list[dict], source_path: Path, max_rows: int = 80) -> str:
    lines = [
        "# Enrichment Review Queue",
        "",
        f"- Source: `{source_path}`",
        f"- Rows: {len(rows)}",
        "",
        "| risk | reasons | provider | prompt | domain | statuses | url |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows[:max_rows]:
        statuses = (
            f"fetch={row.get('fetch_status')}; "
            f"license={row.get('license_status')}; "
            f"paywall={row.get('paywall_status')}; "
            f"tdm={row.get('tdm_reservation')}; "
            f"attr={row.get('attribution_status')}; "
            f"overlap={row.get('overlap_status')}"
        )
        lines.append(
            "| "
            + " | ".join([
                _compact(row.get("risk_level"), 40),
                _compact(row.get("review_reasons"), 120).replace("|", "\\|"),
                _compact(row.get("provider"), 40),
                _compact(row.get("prompt_id"), 80),
                _compact(row.get("domain"), 80),
                _compact(statuses, 160).replace("|", "\\|"),
                _compact(row.get("url"), 140).replace("|", "\\|"),
            ])
            + " |"
        )
    if len(rows) > max_rows:
        lines.append("")
        lines.append(f"_Showing first {max_rows} rows._")
    return "\n".join(lines).strip() + "\n"
