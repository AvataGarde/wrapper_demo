from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from src.enrichment.jsonl import iter_jsonl
from src.enrichment.text_basis import build_analysis_text_basis


def _counter_to_list(counter: Counter, limit: int | None = None) -> list[dict]:
    return [
        {"value": value, "count": count}
        for value, count in counter.most_common(limit)
    ]


def summarize_enrichment(path: Path) -> dict:
    counters = {
        "provider": Counter(),
        "fetch_status": Counter(),
        "http_status": Counter(),
        "license_status": Counter(),
        "paywall_status": Counter(),
        "tdm_reservation": Counter(),
        "partner_status": Counter(),
        "attribution_status": Counter(),
        "overlap_status": Counter(),
        "uncertainty_flags": Counter(),
        "review_risk_level": Counter(),
        "review_reasons": Counter(),
        "domain": Counter(),
        "manual_review_required": Counter(),
        "analysis_text_basis": Counter(),
        "content_available_for_analysis": Counter(),
        "text_available_for_analysis": Counter(),
    }
    overlap_values: list[float] = []
    near_overlap_values: list[float] = []
    examples: dict[str, list[dict]] = defaultdict(list)

    total = 0
    for record in iter_jsonl(path):
        total += 1
        doc = record.get("source_document") or {}
        source = record.get("source_enrichment") or {}
        occurrence = record.get("source_occurrence_enrichment") or {}
        metadata = source.get("metadata_json") or {}
        doc_metadata = doc.get("metadata_json") or {}
        occurrence_metadata = occurrence.get("metadata_json") or {}
        review = metadata.get("review") or {}
        basis = occurrence_metadata.get("analysis_text_basis") or doc_metadata.get("analysis_text_basis")
        content_available = occurrence_metadata.get(
            "content_available_for_analysis",
            doc_metadata.get("content_available_for_analysis"),
        )
        text_available = occurrence_metadata.get(
            "text_available_for_analysis",
            doc_metadata.get("text_available_for_analysis"),
        )
        if basis is None or content_available is None or text_available is None:
            derived_basis = build_analysis_text_basis(
                main_text=doc.get("main_text"),
                source_snippet=occurrence_metadata.get("source_snippet"),
                title=doc.get("title") or occurrence_metadata.get("title_hint"),
                url=doc.get("normalized_url") or occurrence.get("normalized_url"),
                domain=source.get("domain"),
            )
            basis = basis or derived_basis["analysis_text_basis"]
            content_available = (
                derived_basis["content_available_for_analysis"]
                if content_available is None else content_available
            )
            text_available = (
                derived_basis["text_available_for_analysis"]
                if text_available is None else text_available
            )

        counters["provider"][record.get("provider") or "unknown"] += 1
        counters["fetch_status"][doc.get("fetch_status") or "unknown"] += 1
        counters["http_status"][str(doc.get("http_status"))] += 1
        counters["license_status"][source.get("license_status") or "unknown"] += 1
        counters["paywall_status"][source.get("paywall_status") or "unknown"] += 1
        counters["tdm_reservation"][source.get("tdm_reservation") or "unknown"] += 1
        counters["partner_status"][source.get("partner_status") or "unknown"] += 1
        counters["attribution_status"][occurrence.get("attribution_status") or "unknown"] += 1
        counters["overlap_status"][occurrence.get("overlap_status") or "unknown"] += 1
        counters["domain"][source.get("domain") or "unknown"] += 1
        counters["manual_review_required"][str(bool(source.get("manual_review_required")))] += 1
        counters["analysis_text_basis"][basis or "missing"] += 1
        counters["content_available_for_analysis"][str(bool(content_available))] += 1
        counters["text_available_for_analysis"][str(bool(text_available))] += 1
        counters["review_risk_level"][review.get("review_risk_level") or "unknown"] += 1

        for flag in metadata.get("uncertainty_flags") or []:
            counters["uncertainty_flags"][flag] += 1
        for reason in review.get("review_reason_flat") or []:
            counters["review_reasons"][reason] += 1

        if occurrence.get("verbatim_ratio") is not None:
            overlap_values.append(float(occurrence["verbatim_ratio"]))
        if occurrence.get("near_verbatim_ratio") is not None:
            near_overlap_values.append(float(occurrence["near_verbatim_ratio"]))

        for key, status in [
            ("fetch_status", doc.get("fetch_status")),
            ("license_status", source.get("license_status")),
            ("paywall_status", source.get("paywall_status")),
            ("tdm_reservation", source.get("tdm_reservation")),
            ("partner_status", source.get("partner_status")),
            ("attribution_status", occurrence.get("attribution_status")),
            ("overlap_status", occurrence.get("overlap_status")),
            ("analysis_text_basis", basis),
        ]:
            bucket = f"{key}:{status or 'unknown'}"
            if len(examples[bucket]) < 3:
                examples[bucket].append({
                    "provider": record.get("provider"),
                    "prompt_id": record.get("prompt_id"),
                    "url": doc.get("normalized_url"),
                    "title": doc.get("title"),
                })

    def average(values: list[float]) -> float:
        return round(sum(values) / len(values), 6) if values else 0.0

    return {
        "path": str(path),
        "total_records": total,
        "distributions": {
            key: _counter_to_list(counter, limit=30)
            for key, counter in counters.items()
        },
        "rates": {
            "manual_review_rate": round(
                counters["manual_review_required"]["True"] / total,
                6,
            ) if total else 0.0,
            "fetch_ok_rate": round(counters["fetch_status"]["ok"] / total, 6) if total else 0.0,
            "content_or_snippet_rate": round(
                counters["content_available_for_analysis"]["True"] / total,
                6,
            ) if total else 0.0,
            "text_available_rate": round(
                counters["text_available_for_analysis"]["True"] / total,
                6,
            ) if total else 0.0,
            "title_or_url_fallback_rate": round(
                (
                    counters["analysis_text_basis"]["title"]
                    + counters["analysis_text_basis"]["url"]
                    + counters["analysis_text_basis"]["domain"]
                ) / total,
                6,
            ) if total else 0.0,
            "missing_text_rate": round(
                counters["analysis_text_basis"]["missing"] / total,
                6,
            ) if total else 0.0,
            "avg_verbatim_ratio": average(overlap_values),
            "avg_near_verbatim_ratio": average(near_overlap_values),
        },
        "examples": dict(examples),
    }


def render_markdown(summary: dict) -> str:
    lines = [
        "# Enrichment QA Summary",
        "",
        f"- Path: `{summary['path']}`",
        f"- Records: {summary['total_records']}",
    ]
    for key, value in summary["rates"].items():
        lines.append(f"- {key}: {value}")

    lines.append("")
    for name, rows in summary["distributions"].items():
        lines.append(f"## {name}")
        if not rows:
            lines.append("_No data._")
            lines.append("")
            continue
        lines.append("| value | count |")
        lines.append("| --- | ---: |")
        for row in rows:
            lines.append(f"| {row['value']} | {row['count']} |")
        lines.append("")
    return "\n".join(lines).strip() + "\n"
