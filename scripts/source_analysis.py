#!/usr/bin/env python3
"""Source-category analysis across one or more output dates.

Usage:
  python scripts/source_analysis.py
  python scripts/source_analysis.py --date 2026-05-27
  python scripts/source_analysis.py --date 2026-05-27 --out outputs/analysis_2026-05-27
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.domains import (
    categorize,
    extract_domain,
    get_metadata,
    is_internal_source,
    list_unknown_domains,
)
from src.storage import list_runs, load
from src.wrapper import PROVIDERS

PROVIDER_ORDER = list(PROVIDERS.keys())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze source categories across providers")
    parser.add_argument("--date", help="Only analyze outputs/<date>/*.json (default: all dates)")
    parser.add_argument("--out", help="Output directory (default: outputs/analysis_<date>)")
    parser.add_argument(
        "--source-pool",
        choices=["searched", "cited", "both"],
        default="both",
        help="Which source pool to analyze (default: both produces both views)",
    )
    return parser.parse_args()


def _source_url(source) -> str:
    """Prefer resolved_url (Gemini) over url (redirect)."""
    return source.resolved_url or source.url or ""


def _is_real_source(source) -> bool:
    url = _source_url(source)
    return bool(url) and not is_internal_source(url)


def _real_sources(sources: Iterable) -> list:
    return [source for source in sources if _is_real_source(source)]


def _iter_responses(date: str | None = None):
    for path in list_runs(date=date):
        try:
            yield load(path)
        except Exception as exc:
            print(f"WARN: failed to load {path}: {exc}", file=sys.stderr)


def _write_csv(path: Path, header: list[str], rows: Iterable[Iterable]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _ordered_providers(seen: set[str]) -> list[str]:
    """Canonical ordering: known providers first, unknown providers last."""
    return [provider for provider in PROVIDER_ORDER if provider in seen] + sorted(
        seen - set(PROVIDER_ORDER)
    )


def _manual_review_required(meta: dict) -> bool:
    category = meta.get("category", "other")
    confidence = meta.get("confidence", "")
    return category == "other" and confidence != "reviewed_other"


def analyze_categories(responses: list, source_pool: str) -> dict[str, Counter]:
    """provider -> Counter[category]."""
    cat_counts: dict[str, Counter] = defaultdict(Counter)
    for response in responses:
        if response.error:
            continue
        sources = response.searched_sources if source_pool == "searched" else response.cited_sources
        for source in _real_sources(sources):
            category = categorize(_source_url(source))
            cat_counts[response.provider][category] += 1
    return cat_counts


def analyze_domain_frequency(
    responses: list,
    source_pool: str,
) -> tuple[dict[tuple[str, str], int], dict[str, dict]]:
    """Return (provider, domain) counts plus domain metadata."""
    counts: dict[tuple[str, str], int] = defaultdict(int)
    metadata: dict[str, dict] = {}
    for response in responses:
        if response.error:
            continue
        sources = response.searched_sources if source_pool == "searched" else response.cited_sources
        for source in _real_sources(sources):
            url = _source_url(source)
            domain = extract_domain(url)
            if not domain:
                continue
            counts[(response.provider, domain)] += 1
            if domain not in metadata:
                metadata[domain] = get_metadata(url)
    return counts, metadata


def analyze_citation_selectivity(responses: list) -> list[dict]:
    """Per-run cited/searched ratio after internal-source filtering."""
    rows: list[dict] = []
    for response in responses:
        if response.error:
            continue
        searched = _real_sources(response.searched_sources)
        cited = _real_sources(response.cited_sources)
        rows.append({
            "provider": response.provider,
            "prompt_id": response.prompt_id,
            "framing": response.framing or "",
            "attempt_no": response.attempt_no,
            "searched": len(searched),
            "cited": len(cited),
            "ratio": round(len(cited) / len(searched), 4) if searched else 0.0,
        })
    return rows


def write_category_csv(out: Path, cat_counts: dict[str, Counter], pool: str) -> None:
    providers = _ordered_providers(set(cat_counts.keys()))
    categories = sorted(
        {category for counter in cat_counts.values() for category in counter},
        key=lambda category: -sum(cat_counts[provider].get(category, 0) for provider in providers),
    )
    rows = [
        [category]
        + [cat_counts[provider].get(category, 0) for provider in providers]
        + [sum(cat_counts[provider].get(category, 0) for provider in providers)]
        for category in categories
    ]
    _write_csv(
        out / f"category_by_provider__{pool}.csv",
        ["category"] + providers + ["total"],
        rows,
    )


def write_domain_csv(
    out: Path,
    counts: dict[tuple[str, str], int],
    metadata: dict[str, dict],
    pool: str,
) -> None:
    providers = _ordered_providers({provider for (provider, _) in counts})
    domains = sorted(
        {domain for (_, domain) in counts},
        key=lambda domain: -sum(counts.get((provider, domain), 0) for provider in providers),
    )
    header = [
        "domain",
        "category",
        "country",
        "outlet_type",
        "category_confidence",
        "manual_review_required",
    ] + providers + ["total"]
    rows = []
    for domain in domains:
        meta = metadata.get(domain, {})
        per_provider = [counts.get((provider, domain), 0) for provider in providers]
        rows.append([
            domain,
            meta.get("category", "other"),
            meta.get("country", ""),
            meta.get("outlet_type", ""),
            meta.get("confidence", ""),
            _manual_review_required(meta),
        ] + per_provider + [sum(per_provider)])
    _write_csv(out / f"domain_by_provider__{pool}.csv", header, rows)


def write_selectivity_csv(out: Path, rows: list[dict]) -> None:
    if not rows:
        return
    header = list(rows[0].keys())
    _write_csv(out / "citation_selectivity.csv", header, [[row[key] for key in header] for row in rows])


def write_unknown_csv(out: Path, responses: list) -> None:
    urls = []
    for response in responses:
        if response.error:
            continue
        for source in _real_sources(response.searched_sources + response.cited_sources):
            urls.append(_source_url(source))
    unknown = list_unknown_domains(urls)
    _write_csv(out / "unknown_domains.csv", ["domain", "count"], unknown)


def write_markdown_report(
    out: Path,
    responses: list,
    cat_searched: dict,
    cat_cited: dict,
    selectivity_rows: list,
    date_label: str,
) -> None:
    lines = [f"# Source-Category Analysis - {date_label}\n"]
    lines.append(f"Generated from `{len(responses)}` runs.")
    lines.append("Internal provider infrastructure is filtered from all counts.\n")

    ok = Counter(response.provider for response in responses if not response.error)
    fail = Counter(response.provider for response in responses if response.error)
    lines.append("## 1. Coverage\n")
    lines.append("| Provider | OK | Failed |")
    lines.append("|---|---:|---:|")
    for provider in _ordered_providers(set(ok) | set(fail)):
        lines.append(f"| {provider} | {ok.get(provider, 0)} | {fail.get(provider, 0)} |")
    lines.append("")

    for pool, counts in [("searched", cat_searched), ("cited", cat_cited)]:
        if not counts:
            continue
        providers = _ordered_providers(set(counts.keys()))
        categories = sorted(
            {category for counter in counts.values() for category in counter},
            key=lambda category: -sum(counts[provider].get(category, 0) for provider in providers),
        )
        lines.append(f"\n## 2. Category Distribution - {pool} Sources\n")
        lines.append("| Category | " + " | ".join(providers) + " | Total |")
        lines.append("|---" + "|---:" * (len(providers) + 1) + "|")
        for category in categories:
            values = [counts[provider].get(category, 0) for provider in providers]
            lines.append(
                f"| `{category}` | "
                + " | ".join(str(value) if value else "-" for value in values)
                + f" | **{sum(values)}** |"
            )
        totals = [sum(counts[provider].get(category, 0) for category in categories) for provider in providers]
        lines.append(
            "| **TOTAL** | "
            + " | ".join(f"**{total}**" for total in totals)
            + f" | **{sum(totals)}** |"
        )
        lines.append("")

    if selectivity_rows:
        lines.append("\n## 3. Citation Selectivity (cited / searched)\n")
        by_provider = defaultdict(list)
        for row in selectivity_rows:
            by_provider[row["provider"]].append(row["ratio"])
        lines.append("| Provider | N runs | Mean | Min | Max |")
        lines.append("|---|---:|---:|---:|---:|")
        for provider in _ordered_providers(set(by_provider)):
            ratios = by_provider[provider]
            lines.append(
                f"| {provider} | {len(ratios)} | "
                f"{sum(ratios) / len(ratios):.1%} | "
                f"{min(ratios):.1%} | {max(ratios):.1%} |"
            )
        lines.append("")

    urls = []
    for response in responses:
        if response.error:
            continue
        for source in _real_sources(response.searched_sources + response.cited_sources):
            urls.append(_source_url(source))
    unknown = list_unknown_domains(urls)
    if unknown:
        lines.append("\n## 4. Unknown Domains (top 20)\n")
        lines.append("These fell through to `other`. Consider adding to `domains.yaml`.\n")
        lines.append("| Domain | Count |")
        lines.append("|---|---:|")
        for domain, count in unknown[:20]:
            lines.append(f"| `{domain}` | {count} |")
        if len(unknown) > 20:
            lines.append(f"\n*({len(unknown) - 20} more; see `unknown_domains.csv`.)*")
        lines.append("")

    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")


def remove_legacy_leaning_output(out: Path) -> None:
    legacy_path = out / "leaning_by_framing.csv"
    if legacy_path.exists():
        legacy_path.unlink()


def main() -> int:
    args = parse_args()

    responses = list(_iter_responses(date=args.date))
    if not responses:
        msg = f"No runs found{' for date ' + args.date if args.date else ''}."
        print(msg, file=sys.stderr)
        return 1

    date_label = args.date or "all dates"
    out = Path(args.out) if args.out else (
        Path(__file__).parent.parent / "outputs" / f"analysis_{args.date or 'all'}"
    )
    out.mkdir(parents=True, exist_ok=True)
    remove_legacy_leaning_output(out)

    print(f"Analyzing {len(responses)} runs -> {out}")

    cat_searched = analyze_categories(responses, "searched")
    cat_cited = analyze_categories(responses, "cited")

    if args.source_pool in ("searched", "both"):
        write_category_csv(out, cat_searched, "searched")
        searched_counts, searched_meta = analyze_domain_frequency(responses, "searched")
        write_domain_csv(out, searched_counts, searched_meta, "searched")

    if args.source_pool in ("cited", "both"):
        write_category_csv(out, cat_cited, "cited")
        cited_counts, cited_meta = analyze_domain_frequency(responses, "cited")
        write_domain_csv(out, cited_counts, cited_meta, "cited")

    selectivity_rows = analyze_citation_selectivity(responses)
    write_selectivity_csv(out, selectivity_rows)
    write_unknown_csv(out, responses)
    write_markdown_report(
        out,
        responses,
        cat_searched,
        cat_cited,
        selectivity_rows,
        date_label,
    )

    print(f"Done. See {out}/report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
