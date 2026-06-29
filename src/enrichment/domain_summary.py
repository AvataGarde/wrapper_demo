from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from src.domains import is_internal_source
from src.enrichment.jsonl import iter_jsonl


DOMAIN_COLUMNS = [
    "domain",
    "category",
    "category_confidence",
    "manual_review_required_rate",
    "occurrences",
    "unique_urls",
    "providers",
    "prompts",
    "fetch_ok_rate",
    "high_risk_rate",
    "medium_or_high_risk_rate",
    "license_unknown_rate",
    "paywall_unknown_rate",
    "paywalled_rate",
    "opt_out_rate",
    "partner_signal_rate",
    "weak_attribution_rate",
    "overlap_review_rate",
    "top_license_status",
    "top_paywall_status",
    "top_tdm_reservation",
    "top_partner_status",
    "top_attribution_status",
    "top_overlap_status",
    "top_review_reasons",
    "example_urls",
    "review_priority",
]


class DomainBucket:
    def __init__(self) -> None:
        self.occurrences = 0
        self.urls: set[str] = set()
        self.providers: set[str] = set()
        self.prompts: set[str] = set()
        self.counters: dict[str, Counter] = defaultdict(Counter)
        self.review_reasons: Counter = Counter()
        self.example_urls: list[str] = []

    def add(self, record: dict) -> None:
        doc = record.get("source_document") or {}
        source = record.get("source_enrichment") or {}
        occurrence = record.get("source_occurrence_enrichment") or {}
        review = ((source.get("metadata_json") or {}).get("review") or {})

        self.occurrences += 1
        url = doc.get("normalized_url") or ""
        if url:
            self.urls.add(url)
            if len(self.example_urls) < 5 and url not in self.example_urls:
                self.example_urls.append(url)
        if record.get("provider"):
            self.providers.add(record["provider"])
        if record.get("prompt_id"):
            self.prompts.add(record["prompt_id"])

        for key, value in [
            ("category", source.get("category")),
            ("category_confidence", source.get("category_confidence")),
            ("manual_review_required", str(bool(source.get("manual_review_required")))),
            ("fetch_status", doc.get("fetch_status")),
            ("license_status", source.get("license_status")),
            ("paywall_status", source.get("paywall_status")),
            ("tdm_reservation", source.get("tdm_reservation")),
            ("partner_status", source.get("partner_status")),
            ("attribution_status", occurrence.get("attribution_status")),
            ("overlap_status", occurrence.get("overlap_status")),
            ("review_risk_level", review.get("review_risk_level")),
        ]:
            self.counters[key][value or "unknown"] += 1
        for reason in review.get("review_reason_flat") or []:
            self.review_reasons[reason] += 1

    def rate(self, key: str, values: set[str]) -> float:
        if not self.occurrences:
            return 0.0
        return round(sum(self.counters[key][value] for value in values) / self.occurrences, 6)

    def top(self, key: str) -> str:
        if not self.counters[key]:
            return ""
        value, count = self.counters[key].most_common(1)[0]
        return f"{value}:{count}"

    def priority(self) -> str:
        high = self.rate("review_risk_level", {"high"})
        medium_high = self.rate("review_risk_level", {"high", "medium"})
        opt_out = self.rate("tdm_reservation", {"robots_ai_block", "noai_marker", "reserved"})
        overlap = self.rate("overlap_status", {"moderate_overlap", "high_overlap"})
        weak_attr = self.rate(
            "attribution_status",
            {"not_visible_in_answer_text", "generic_numeric_citation_only", "unknown"},
        )
        if self.occurrences >= 3 and (high >= 0.5 or opt_out >= 0.5 or overlap >= 0.1):
            return "high"
        if self.occurrences >= 3 and (medium_high >= 0.5 or weak_attr >= 0.5):
            return "medium"
        return "low"

    def row(self, domain: str) -> dict:
        return {
            "domain": domain,
            "category": self.top("category"),
            "category_confidence": self.top("category_confidence"),
            "manual_review_required_rate": self.rate("manual_review_required", {"True"}),
            "occurrences": self.occurrences,
            "unique_urls": len(self.urls),
            "providers": "; ".join(sorted(self.providers)),
            "prompts": len(self.prompts),
            "fetch_ok_rate": self.rate("fetch_status", {"ok"}),
            "high_risk_rate": self.rate("review_risk_level", {"high"}),
            "medium_or_high_risk_rate": self.rate("review_risk_level", {"high", "medium"}),
            "license_unknown_rate": self.rate("license_status", {"unknown"}),
            "paywall_unknown_rate": self.rate("paywall_status", {"unknown"}),
            "paywalled_rate": self.rate("paywall_status", {"paywalled_or_metered", "registration_required"}),
            "opt_out_rate": self.rate("tdm_reservation", {"robots_ai_block", "noai_marker", "reserved"}),
            "partner_signal_rate": self.rate("partner_status", {"partner_signal", "syndicated_or_licensed_signal", "known_partner"}),
            "weak_attribution_rate": self.rate(
                "attribution_status",
                {"not_visible_in_answer_text", "generic_numeric_citation_only", "unknown"},
            ),
            "overlap_review_rate": self.rate("overlap_status", {"moderate_overlap", "high_overlap"}),
            "top_license_status": self.top("license_status"),
            "top_paywall_status": self.top("paywall_status"),
            "top_tdm_reservation": self.top("tdm_reservation"),
            "top_partner_status": self.top("partner_status"),
            "top_attribution_status": self.top("attribution_status"),
            "top_overlap_status": self.top("overlap_status"),
            "top_review_reasons": "; ".join(
                f"{reason}:{count}" for reason, count in self.review_reasons.most_common(8)
            ),
            "example_urls": "; ".join(self.example_urls),
            "review_priority": self.priority(),
        }


def build_domain_summary(path: Path, min_occurrences: int = 1) -> list[dict]:
    buckets: dict[str, DomainBucket] = defaultdict(DomainBucket)
    for record in iter_jsonl(path):
        doc = record.get("source_document") or {}
        source = record.get("source_enrichment") or {}
        domain = source.get("domain") or "unknown"
        if source.get("category") == "internal" or is_internal_source(domain or doc.get("normalized_url")):
            continue
        buckets[domain].add(record)

    rows = [
        bucket.row(domain)
        for domain, bucket in buckets.items()
        if bucket.occurrences >= min_occurrences
    ]
    rows.sort(key=lambda row: (
        {"high": 0, "medium": 1, "low": 2}.get(str(row["review_priority"]), 9),
        -int(row["occurrences"]),
        str(row["domain"]),
    ))
    return rows


def write_domain_summary_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DOMAIN_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def render_domain_summary_markdown(rows: list[dict], source_path: Path, max_rows: int = 80) -> str:
    lines = [
        "# Enrichment Domain Summary",
        "",
        f"- Source: `{source_path}`",
        f"- Domains: {len(rows)}",
        "",
        "| priority | domain | category | confidence | occ | fetch ok | opt-out | paywall unk | license unk | weak attr | overlap | top reasons |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in rows[:max_rows]:
        lines.append(
            "| "
            + " | ".join([
                str(row["review_priority"]),
                str(row["domain"]),
                str(row["category"]),
                str(row["category_confidence"]),
                str(row["occurrences"]),
                str(row["fetch_ok_rate"]),
                str(row["opt_out_rate"]),
                str(row["paywall_unknown_rate"]),
                str(row["license_unknown_rate"]),
                str(row["weak_attribution_rate"]),
                str(row["overlap_review_rate"]),
                str(row["top_review_reasons"]).replace("|", "\\|")[:160],
            ])
            + " |"
        )
    if len(rows) > max_rows:
        lines.append("")
        lines.append(f"_Showing first {max_rows} rows._")
    return "\n".join(lines).strip() + "\n"
