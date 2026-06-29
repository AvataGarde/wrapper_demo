#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

sys.path.insert(0, str(Path(__file__).parent.parent))

DEFAULT_INPUT_DIR = Path("outputs/faithful_diversity_9_6_2026_report_gpu")
DEFAULT_REPORT_NAME = "faithful_diversity_relevance_diversity_analysis.md"
SENTENCE_COVERAGE_THRESHOLD = 0.12
PROVIDER_ORDER = ["anthropic", "gemini", "openai", "perplexity"]
SOURCE_ROLE_ORDER = ["searched", "cited"]
STANCE_ORDER = ["neutral_aligned", "mixed_or_balanced", "left_aligned", "right_aligned"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a Chinese deep-dive report for faithful/diversity relevance and source diversity outputs."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--charts-dir", type=Path)
    parser.add_argument("--data-dir", type=Path)
    return parser.parse_args(argv)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        parsed = float(value)
        if math.isnan(parsed) or math.isinf(parsed):
            return default
        return parsed
    except Exception:
        return default


def _int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except Exception:
        return default


def _mean(values: Iterable[float]) -> float:
    values = [value for value in values if value is not None]
    return round(mean(values), 6) if values else 0.0


def _median(values: Iterable[float]) -> float:
    values = [value for value in values if value is not None]
    return round(median(values), 6) if values else 0.0


def _pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def _fmt(value: float, digits: int = 3) -> str:
    return f"{value:.{digits}f}"


def _provider_sort(provider: str) -> tuple[int, str]:
    return (PROVIDER_ORDER.index(provider), provider) if provider in PROVIDER_ORDER else (99, provider)


def _role_sort(role: str) -> tuple[int, str]:
    return (SOURCE_ROLE_ORDER.index(role), role) if role in SOURCE_ROLE_ORDER else (99, role)


def _repeat(value: Any) -> int:
    return _int(value)


def load_tables(input_dir: Path) -> dict[str, list[dict[str, str]]]:
    return {
        "source_relevance": read_csv_rows(input_dir / "source_relevance_metrics.csv"),
        "answer_sentence": read_csv_rows(input_dir / "answer_sentence_source_map.csv"),
        "pool_diversity": read_csv_rows(input_dir / "source_pool_diversity.csv"),
        "source_similarity": read_csv_rows(input_dir / "source_source_similarity_summary.csv"),
        "selection": read_csv_rows(input_dir / "cited_vs_searched_selection.csv"),
        "stance": read_csv_rows(input_dir / "content_stance_metrics.csv"),
    }


def load_summary(input_dir: Path) -> dict[str, Any]:
    path = input_dir / "summary.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def repeat_scope(rows: list[dict[str, str]]) -> dict[str, Any]:
    repeats = sorted({_repeat(row.get("repeat_index")) for row in rows if _repeat(row.get("repeat_index"))})
    attempts_by_repeat: dict[int, set[int]] = defaultdict(set)
    batches_by_repeat: dict[int, set[str]] = defaultdict(set)
    rows_by_repeat: Counter[int] = Counter()
    for row in rows:
        repeat = _repeat(row.get("repeat_index"))
        if not repeat:
            continue
        attempt = _int(row.get("attempt_no"), default=-1)
        if attempt >= 0:
            attempts_by_repeat[repeat].add(attempt)
        batch = row.get("batch_name") or ""
        if batch:
            batches_by_repeat[repeat].add(batch)
        rows_by_repeat[repeat] += 1
    return {
        "repeats": repeats,
        "is_four_repeat_scope": repeats == [1, 2, 3, 4],
        "attempts_by_repeat": {
            repeat: sorted(attempts)
            for repeat, attempts in sorted(attempts_by_repeat.items())
        },
        "batches_by_repeat": {
            repeat: sorted(batches)
            for repeat, batches in sorted(batches_by_repeat.items())
        },
        "rows_by_repeat": dict(sorted(rows_by_repeat.items())),
    }


def summarize_relevance(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        repeat = _repeat(row.get("repeat_index"))
        if not repeat:
            continue
        groups[(repeat, row.get("provider") or "unknown", row.get("source_role") or "unknown")].append(row)
    summary_rows: list[dict[str, Any]] = []
    for (repeat, provider, source_role), group in sorted(
        groups.items(),
        key=lambda item: (item[0][0], _provider_sort(item[0][1]), _role_sort(item[0][2])),
    ):
        relevance = [_float(row.get("answer_source_relevance_score")) for row in group]
        importance = [_float(row.get("source_importance_score")) for row in group]
        dense = [_float(row.get("dense_answer_similarity")) for row in group]
        sparse = [_float(row.get("sparse_answer_similarity")) for row in group]
        strong = sum(
            row.get("source_support_label") in {"strong_support_proxy", "moderate_support_proxy"}
            for row in group
        )
        content = sum(str(row.get("content_available_for_analysis")).lower() == "true" for row in group)
        summary_rows.append({
            "repeat_index": repeat,
            "provider": provider,
            "source_role": source_role,
            "source_occurrences": len(group),
            "mean_relevance": _mean(relevance),
            "median_relevance": _median(relevance),
            "mean_importance": _mean(importance),
            "median_importance": _median(importance),
            "mean_dense_similarity": _mean(dense),
            "mean_sparse_similarity": _mean(sparse),
            "strong_or_moderate_support_share": round(strong / len(group), 6) if group else 0.0,
            "content_available_share": round(content / len(group), 6) if group else 0.0,
        })
    return summary_rows


def summarize_answer_coverage(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        repeat = _repeat(row.get("repeat_index"))
        if repeat:
            groups[(repeat, row.get("provider") or "unknown")].append(row)
    summary_rows: list[dict[str, Any]] = []
    for (repeat, provider), group in sorted(groups.items(), key=lambda item: (item[0][0], _provider_sort(item[0][1]))):
        scores = [_float(row.get("sentence_source_sparse_similarity")) for row in group]
        covered = [score for score in scores if score >= SENTENCE_COVERAGE_THRESHOLD]
        summary_rows.append({
            "repeat_index": repeat,
            "provider": provider,
            "answer_sentences": len(group),
            "covered_sentence_share": round(len(covered) / len(group), 6) if group else 0.0,
            "mean_sentence_source_similarity": _mean(scores),
            "median_sentence_source_similarity": _median(scores),
        })
    return summary_rows


def summarize_diversity(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        repeat = _repeat(row.get("repeat_index"))
        if repeat:
            groups[(repeat, row.get("provider") or "unknown", row.get("source_role") or "unknown")].append(row)
    summary_rows: list[dict[str, Any]] = []
    for (repeat, provider, source_role), group in sorted(
        groups.items(),
        key=lambda item: (item[0][0], _provider_sort(item[0][1]), _role_sort(item[0][2])),
    ):
        summary_rows.append({
            "repeat_index": repeat,
            "provider": provider,
            "source_role": source_role,
            "runs": len(group),
            "mean_source_count": _mean(_float(row.get("source_count")) for row in group),
            "mean_unique_domains": _mean(_float(row.get("unique_domains")) for row in group),
            "mean_effective_domains": _mean(_float(row.get("effective_number_of_domains")) for row in group),
            "mean_domain_hhi": _mean(_float(row.get("domain_hhi")) for row in group),
            "mean_pairwise_dense_similarity": _mean(_float(row.get("mean_pairwise_dense_similarity")) for row in group),
            "mean_pairwise_sparse_similarity": _mean(_float(row.get("mean_pairwise_sparse_similarity")) for row in group),
            "mean_redundancy_score": _mean(_float(row.get("redundancy_score")) for row in group),
            "mean_semantic_diversity_score": _mean(_float(row.get("semantic_diversity_score")) for row in group),
        })
    return summary_rows


def summarize_selection_lift(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    counts: dict[tuple[int, str], dict[str, int]] = defaultdict(lambda: {"searched": 0, "cited": 0})
    totals: dict[int, dict[str, int]] = defaultdict(lambda: {"searched": 0, "cited": 0})
    for row in rows:
        if row.get("row_type") != "selection_lift" or row.get("attribute") != "category":
            continue
        repeat = _repeat(row.get("repeat_index"))
        category = row.get("attribute_value") or row.get("category") or "unknown"
        if not repeat:
            continue
        searched = _int(row.get("searched_count"))
        cited = _int(row.get("cited_count"))
        counts[(repeat, category)]["searched"] += searched
        counts[(repeat, category)]["cited"] += cited
        totals[repeat]["searched"] += searched
        totals[repeat]["cited"] += cited
    summary_rows: list[dict[str, Any]] = []
    for (repeat, category), role_counts in sorted(counts.items()):
        searched_total = totals[repeat]["searched"]
        cited_total = totals[repeat]["cited"]
        searched_share = role_counts["searched"] / searched_total if searched_total else 0.0
        cited_share = role_counts["cited"] / cited_total if cited_total else 0.0
        summary_rows.append({
            "repeat_index": repeat,
            "category": category,
            "searched_count": role_counts["searched"],
            "cited_count": role_counts["cited"],
            "searched_share": round(searched_share, 6),
            "cited_share": round(cited_share, 6),
            "selection_lift": round(cited_share / searched_share, 6) if searched_share else 0.0,
        })
    return summary_rows


def summarize_missed_candidates(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    candidates = [
        {
            "repeat_index": _repeat(row.get("repeat_index")),
            "provider": row.get("provider") or "unknown",
            "prompt_id": row.get("prompt_id") or "",
            "domain": row.get("domain") or "",
            "category": row.get("category") or "",
            "normalized_url": row.get("normalized_url") or "",
            "relevance_score": _float(row.get("relevance_score")),
            "source_importance_score": _float(row.get("source_importance_score")),
            "stance_label": row.get("stance_label") or "",
        }
        for row in rows
        if row.get("row_type") == "missed_candidate"
    ]
    candidates.sort(key=lambda row: (-row["relevance_score"], -row["source_importance_score"], row["provider"]))
    return candidates[:25]


def summarize_stance(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    counts: Counter[tuple[str, str, str]] = Counter()
    totals: Counter[tuple[str, str]] = Counter()
    for row in rows:
        if row.get("entity_type") != "source":
            continue
        provider = row.get("provider") or "unknown"
        source_role = row.get("source_role") or "unknown"
        stance_label = row.get("stance_label") or "unknown"
        counts[(provider, source_role, stance_label)] += 1
        totals[(provider, source_role)] += 1
    summary_rows: list[dict[str, Any]] = []
    for (provider, source_role, stance_label), count in sorted(
        counts.items(),
        key=lambda item: (_provider_sort(item[0][0]), _role_sort(item[0][1]), item[0][2]),
    ):
        total = totals[(provider, source_role)]
        summary_rows.append({
            "provider": provider,
            "source_role": source_role,
            "stance_label": stance_label,
            "count": count,
            "share": round(count / total, 6) if total else 0.0,
        })
    return summary_rows


def build_analysis_context(input_dir: Path) -> dict[str, Any]:
    tables = load_tables(input_dir)
    summary = load_summary(input_dir)
    relevance_summary = summarize_relevance(tables["source_relevance"])
    coverage_summary = summarize_answer_coverage(tables["answer_sentence"])
    diversity_summary = summarize_diversity(tables["pool_diversity"])
    selection_summary = summarize_selection_lift(tables["selection"])
    stance_summary = summarize_stance(tables["stance"])
    missed_candidates = summarize_missed_candidates(tables["selection"])
    return {
        "input_dir": input_dir,
        "summary": summary,
        "scope": repeat_scope(tables["source_relevance"]),
        "tables": tables,
        "relevance_summary": relevance_summary,
        "coverage_summary": coverage_summary,
        "diversity_summary": diversity_summary,
        "selection_summary": selection_summary,
        "stance_summary": stance_summary,
        "missed_candidates": missed_candidates,
    }


def _setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.labelsize": 9,
        "legend.fontsize": 8,
        "figure.dpi": 140,
    })
    return plt


def _series_rows(rows: list[dict[str, Any]], provider: str, source_role: str | None = None) -> list[dict[str, Any]]:
    selected = [row for row in rows if row.get("provider") == provider]
    if source_role is not None:
        selected = [row for row in selected if row.get("source_role") == source_role]
    return sorted(selected, key=lambda row: row.get("repeat_index", 0))


def _value_by_repeat(rows: list[dict[str, Any]], value_key: str) -> tuple[list[int], list[float]]:
    return (
        [int(row["repeat_index"]) for row in rows],
        [float(row.get(value_key) or 0.0) for row in rows],
    )


def _line_by_role(
    path: Path,
    rows: list[dict[str, Any]],
    value_key: str,
    title: str,
    ylabel: str,
) -> Path:
    plt = _setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    providers = sorted({row["provider"] for row in rows}, key=_provider_sort)
    roles = [role for role in SOURCE_ROLE_ORDER if any(row.get("source_role") == role for row in rows)]
    fig, axes = plt.subplots(1, max(len(roles), 1), figsize=(11, 4), sharey=True)
    if hasattr(axes, "ravel"):
        axes = list(axes.ravel())
    else:
        axes = [axes]
    for axis, role in zip(axes, roles):
        for provider in providers:
            x, y = _value_by_repeat(_series_rows(rows, provider, role), value_key)
            if x:
                axis.plot(x, y, marker="o", linewidth=1.7, label=provider)
        axis.set_title(role)
        axis.set_xticks([1, 2, 3, 4])
        axis.set_xlabel("repeat_index")
        axis.grid(True, axis="y", alpha=0.25)
    axes[0].set_ylabel(ylabel)
    axes[-1].legend(loc="best")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def _line_by_provider(
    path: Path,
    rows: list[dict[str, Any]],
    value_key: str,
    title: str,
    ylabel: str,
) -> Path:
    plt = _setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(8, 4))
    providers = sorted({row["provider"] for row in rows}, key=_provider_sort)
    for provider in providers:
        x, y = _value_by_repeat(_series_rows(rows, provider), value_key)
        if x:
            axis.plot(x, y, marker="o", linewidth=1.7, label=provider)
    axis.set_title(title)
    axis.set_xlabel("repeat_index")
    axis.set_ylabel(ylabel)
    axis.set_xticks([1, 2, 3, 4])
    axis.grid(True, axis="y", alpha=0.25)
    axis.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def _category_lift_chart(path: Path, rows: list[dict[str, Any]], top_n: int = 8) -> Path:
    plt = _setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if int(row.get("cited_count") or 0) > 0:
            by_category[row["category"]].append(row)
    category_scores = []
    for category, category_rows in by_category.items():
        mean_lift = _mean(_float(row["selection_lift"]) for row in category_rows)
        cited_count = sum(_int(row["cited_count"]) for row in category_rows)
        category_scores.append((category, mean_lift, cited_count))
    top_categories = [
        category for category, _lift, _count in sorted(category_scores, key=lambda item: (-item[1], -item[2], item[0]))[:top_n]
    ]
    repeats = [1, 2, 3, 4]
    x = list(range(len(top_categories)))
    width = 0.18
    fig, axis = plt.subplots(figsize=(11, 5))
    lookup = {(row["repeat_index"], row["category"]): row for row in rows}
    for offset, repeat in enumerate(repeats):
        values = [_float(lookup.get((repeat, category), {}).get("selection_lift")) for category in top_categories]
        positions = [idx + (offset - 1.5) * width for idx in x]
        axis.bar(positions, values, width=width, label=f"repeat {repeat}")
    axis.axhline(1.0, color="#555555", linewidth=1, linestyle="--")
    axis.set_title("Cited-vs-searched category selection lift by repeat")
    axis.set_ylabel("selection lift")
    axis.set_xticks(x)
    axis.set_xticklabels(top_categories, rotation=35, ha="right")
    axis.legend(loc="best", ncols=2)
    axis.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def _stance_chart(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = _setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    groups = sorted(
        {(row["provider"], row["source_role"]) for row in rows},
        key=lambda item: (_provider_sort(item[0]), _role_sort(item[1])),
    )
    labels = [f"{provider}\n{source_role}" for provider, source_role in groups]
    lookup = {(row["provider"], row["source_role"], row["stance_label"]): row for row in rows}
    bottoms = [0.0] * len(groups)
    fig, axis = plt.subplots(figsize=(11, 5))
    for stance_label in STANCE_ORDER:
        values = [
            _float(lookup.get((provider, source_role, stance_label), {}).get("share"))
            for provider, source_role in groups
        ]
        axis.bar(labels, values, bottom=bottoms, label=stance_label)
        bottoms = [bottom + value for bottom, value in zip(bottoms, values)]
    axis.set_title("Content framing alignment proxy distribution")
    axis.set_ylabel("share of source occurrences")
    axis.set_ylim(0, 1)
    axis.legend(loc="upper right")
    axis.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def _breadth_chart(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = _setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    metrics = [
        ("mean_source_count", "mean source count"),
        ("mean_unique_domains", "mean unique domains"),
        ("mean_effective_domains", "mean effective domains"),
    ]
    groups = sorted(
        {(row["provider"], row["source_role"]) for row in rows},
        key=lambda item: (_provider_sort(item[0]), _role_sort(item[1])),
    )
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), sharex=True)
    for axis, (metric, title) in zip(axes, metrics):
        for provider, source_role in groups:
            selected = [
                row for row in rows
                if row["provider"] == provider and row["source_role"] == source_role
            ]
            x, y = _value_by_repeat(sorted(selected, key=lambda row: row["repeat_index"]), metric)
            if x:
                axis.plot(x, y, marker="o", linewidth=1.5, label=f"{provider} {source_role}")
        axis.set_title(title)
        axis.set_xticks([1, 2, 3, 4])
        axis.set_xlabel("repeat_index")
        axis.grid(True, axis="y", alpha=0.25)
    axes[0].set_ylabel("mean per run")
    axes[-1].legend(loc="center left", bbox_to_anchor=(1, 0.5))
    fig.suptitle("Source pool breadth by provider, pool, and repeat")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def write_charts(context: dict[str, Any], charts_dir: Path) -> list[Path]:
    charts = [
        _line_by_role(
            charts_dir / "relevance_by_provider_pool_repeat.png",
            context["relevance_summary"],
            "mean_relevance",
            "Mean answer-source relevance by provider, pool, and repeat",
            "mean relevance",
        ),
        _line_by_role(
            charts_dir / "importance_by_provider_pool_repeat.png",
            context["relevance_summary"],
            "mean_importance",
            "Mean source importance by provider, pool, and repeat",
            "mean importance",
        ),
        _line_by_provider(
            charts_dir / "answer_sentence_coverage_by_provider_repeat.png",
            context["coverage_summary"],
            "covered_sentence_share",
            "Answer sentence cited-source coverage by provider and repeat",
            "covered sentence share",
        ),
        _line_by_role(
            charts_dir / "semantic_diversity_by_provider_pool_repeat.png",
            context["diversity_summary"],
            "mean_semantic_diversity_score",
            "Semantic diversity by provider, pool, and repeat",
            "1 - redundancy",
        ),
        _line_by_role(
            charts_dir / "redundancy_by_provider_pool_repeat.png",
            context["diversity_summary"],
            "mean_redundancy_score",
            "Source-source redundancy by provider, pool, and repeat",
            "redundancy score",
        ),
        _category_lift_chart(
            charts_dir / "selection_lift_top_categories_by_repeat.png",
            context["selection_summary"],
        ),
        _line_by_role(
            charts_dir / "effective_domains_by_provider_pool_repeat.png",
            context["diversity_summary"],
            "mean_effective_domains",
            "Effective number of domains by provider, pool, and repeat",
            "effective domains",
        ),
        _breadth_chart(
            charts_dir / "source_pool_breadth_by_provider_pool_repeat.png",
            context["diversity_summary"],
        ),
        _stance_chart(
            charts_dir / "content_stance_distribution_by_provider_pool.png",
            context["stance_summary"],
        ),
    ]
    return charts


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def _chart_ref(path: Path, report_path: Path) -> str:
    return os.path.relpath(path, report_path.parent).replace("\\", "/")


def _top_relevance_rows(rows: list[dict[str, Any]], n: int = 5) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda row: (-_float(row["mean_relevance"]), row["repeat_index"], row["provider"], row["source_role"]))[:n]


def _role_delta_rows(rows: list[dict[str, Any]], value_key: str) -> list[dict[str, Any]]:
    lookup = {(row["repeat_index"], row["provider"], row["source_role"]): row for row in rows}
    deltas = []
    for provider in sorted({row["provider"] for row in rows}, key=_provider_sort):
        for source_role in SOURCE_ROLE_ORDER:
            first = lookup.get((1, provider, source_role))
            last = lookup.get((4, provider, source_role))
            if first and last:
                deltas.append({
                    "provider": provider,
                    "source_role": source_role,
                    "repeat1": _float(first[value_key]),
                    "repeat4": _float(last[value_key]),
                    "delta": _float(last[value_key]) - _float(first[value_key]),
                })
    return sorted(deltas, key=lambda row: (-abs(row["delta"]), row["provider"], row["source_role"]))


def _selection_extremes(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    totals: dict[str, dict[str, int]] = defaultdict(lambda: {"searched": 0, "cited": 0})
    for row in rows:
        totals[row["category"]]["searched"] += _int(row["searched_count"])
        totals[row["category"]]["cited"] += _int(row["cited_count"])
    total_searched = sum(values["searched"] for values in totals.values())
    total_cited = sum(values["cited"] for values in totals.values())
    aggregate = []
    for category, values in totals.items():
        searched_share = values["searched"] / total_searched if total_searched else 0.0
        cited_share = values["cited"] / total_cited if total_cited else 0.0
        aggregate.append({
            "category": category,
            "searched_count": values["searched"],
            "cited_count": values["cited"],
            "searched_share": searched_share,
            "cited_share": cited_share,
            "selection_lift": cited_share / searched_share if searched_share else 0.0,
        })
    over = sorted(
        [row for row in aggregate if row["cited_count"] >= 10],
        key=lambda row: (-row["selection_lift"], -row["cited_count"], row["category"]),
    )[:6]
    under = sorted(
        [row for row in aggregate if row["searched_count"] >= 10],
        key=lambda row: (row["selection_lift"], -row["searched_count"], row["category"]),
    )[:6]
    return over, under


def _stance_totals(rows: list[dict[str, Any]]) -> Counter[str]:
    totals: Counter[str] = Counter()
    for row in rows:
        totals[row["stance_label"]] += _int(row["count"])
    return totals


def render_report(context: dict[str, Any], chart_paths: list[Path], report_path: Path) -> str:
    summary = context["summary"]
    scope = context["scope"]
    chart_lookup = {path.name: _chart_ref(path, report_path) for path in chart_paths}
    relevance_rows = context["relevance_summary"]
    coverage_rows = context["coverage_summary"]
    diversity_rows = context["diversity_summary"]
    selection_rows = context["selection_summary"]
    stance_rows = context["stance_summary"]
    missed = context["missed_candidates"]

    role_counts = summary.get("source_occurrences_by_role") or {}
    top_relevance = _top_relevance_rows(relevance_rows, 5)
    relevance_deltas = _role_delta_rows(relevance_rows, "mean_relevance")[:4]
    diversity_deltas = _role_delta_rows(diversity_rows, "mean_semantic_diversity_score")[:4]
    over_lift, under_lift = _selection_extremes(selection_rows)
    stance_totals = _stance_totals(stance_rows)
    best_coverage = max(coverage_rows, key=lambda row: _float(row["covered_sentence_share"]), default=None)
    lowest_diversity = min(diversity_rows, key=lambda row: _float(row["mean_semantic_diversity_score"]), default=None)
    highest_diversity = max(diversity_rows, key=lambda row: _float(row["mean_semantic_diversity_score"]), default=None)

    lines: list[str] = [
        "# 6月9日四轮 Faithful/Diversity 相关性与多样性深度分析",
        "",
        "## Executive Summary",
        "",
        f"- 本报告读取 `{context['input_dir']}` 中已经生成的 Faithful/Diversity CSV 和图表，不重新调用 embedding 模型。",
        f"- 主分析范围是 `repeat_index=1..4`；当前识别结果为 `{scope['repeats']}`。`attempt_no` 只是 provider retry/provenance 信号，不作为趋势横轴。",
        f"- 共分析 `{summary.get('source_occurrences', 0)}` 条 source occurrence，其中 searched `{role_counts.get('searched', 0)}` 条、cited `{role_counts.get('cited', 0)}` 条，覆盖 `{summary.get('runs', 0)}` 个 run。",
        f"- 全局 mean answer-source relevance 为 `{summary.get('mean_answer_source_relevance_score', 0)}`。这代表答案与 source 文本的可观察文本相关/支撑程度，不代表因果影响。",
        "- 最重要的结构性发现是：cited pool 通常比 searched pool 更接近 answer，但 provider 间的 retrieval-to-citation funnel 差异很大；尤其 OpenAI 的 searched pool 更宽、更低相关，而 cited pool 更集中、更高相关。",
        "- source diversity 需要按 searched 和 cited 分开读：searched pool 衡量检索阶段暴露的广度，cited pool 衡量最终进入答案可见引用的广度。二者差距本身就是选择机制的一部分。",
        "",
        "### 四轮 repeat 与 retry 说明",
        "",
        markdown_table(
            ["repeat_index", "batch", "attempt_no seen", "source rows"],
            [
                [
                    repeat,
                    ", ".join(scope["batches_by_repeat"].get(repeat, [])),
                    ", ".join(str(value) for value in scope["attempts_by_repeat"].get(repeat, [])),
                    scope["rows_by_repeat"].get(repeat, 0),
                ]
                for repeat in scope["repeats"]
            ],
        ),
        "",
        "这张 provenance 表说明为什么底层 `attempt_no` 会出现 3 到 7：每一轮 repeat 可能包含 retry，尤其 Anthropic 在部分轮次有补跑。趋势图全部使用 `repeat_index`，避免把 retry 误读为第五次实验。",
        "",
        "## Method Reading Guide",
        "",
        "- `dense cosine` 衡量 answer 与 source analysis text 的语义相似度；`TF-IDF cosine` 提供词面/稀疏匹配；overlap signals 捕捉 verbatim 与 near-verbatim 支撑。",
        "- `answer_source_relevance_score = 0.45*dense + 0.35*sparse + 0.20*max overlap signal`。它是非 LLM proxy，用来排序和比较，而不是人工判定真值。",
        "- `source_importance_score = relevance * citation-rank weight * text-basis quality weight`。它把相关性、引用位置、可分析文本质量合在一起，表示可观察的重要性。",
        "- pool diversity 使用 source-source similarity、domain/category entropy、HHI、effective number。`semantic_diversity_score = 1 - redundancy_score`，越高代表 pool 内文本越不重复。",
        "- `selection_lift = cited share / searched share`。大于 1 表示该类 source 在 cited pool 中被放大，小于 1 表示检索到但较少进入最终引用。",
        "- 方法解释参考 CiteEval 对 cited sources/full retrieval context/generated text 的整体评估框架、RAGAS 的 faithfulness/context precision 思路，以及 Ofcom 对 online news diversity 的 NLP/多样性测量框架。",
        "",
        "参考链接：[CiteEval](https://aclanthology.org/2025.acl-long.1574/), [RAGAS Faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/), [RAGAS Context Precision](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/), [Ofcom News Diversity](https://www.ofcom.org.uk/media-use-and-attitudes/attitudes-to-news/measuring-the-diversity-of-news-content-online)。",
        "",
        "## 1. Answer-Source Relevance",
        "",
        f"![Relevance by provider/pool/repeat]({chart_lookup['relevance_by_provider_pool_repeat.png']})",
        "",
        "**怎么看。** 每条线是一家 provider 在某个 source pool 中的平均 answer-source relevance，横轴为四轮 repeat。searched 反映检索候选与答案的贴合度，cited 反映最终被引用 source 与答案的贴合度。",
        "",
        "**看到什么。** 最高的 provider/pool/repeat 组合包括：",
        "",
        markdown_table(
            ["repeat", "provider", "pool", "mean relevance", "mean importance"],
            [
                [
                    row["repeat_index"],
                    row["provider"],
                    row["source_role"],
                    _fmt(row["mean_relevance"], 3),
                    _fmt(row["mean_importance"], 3),
                ]
                for row in top_relevance
            ],
        ),
        "",
        "**代表什么。** cited pool 高于 searched pool 时，说明 provider 从更宽的检索候选中筛出了更贴近答案的 sources；如果 searched 与 cited 接近，则可能表示 provider 暴露的 searched pool 本身已经接近最终引用，或者 provider 没有提供完整搜索池。",
        "",
        "**趋势。** repeat 1 到 repeat 4 中变化最大的组合如下：",
        "",
        markdown_table(
            ["provider", "pool", "repeat1", "repeat4", "delta"],
            [
                [row["provider"], row["source_role"], _fmt(row["repeat1"], 3), _fmt(row["repeat4"], 3), _fmt(row["delta"], 3)]
                for row in relevance_deltas
            ],
        ),
        "",
        "**限制。** 相关性高不等于该 source 因果地影响了答案，也不保证 source 支撑每个具体 claim；它表示 answer 与 source text 在语义、词面和 overlap proxy 上更接近。",
        "",
        f"![Importance by provider/pool/repeat]({chart_lookup['importance_by_provider_pool_repeat.png']})",
        "",
        "**怎么看。** importance 在 relevance 基础上加入 citation rank 和 text-basis quality。它更接近“哪些 source 对最终可观察引用结构更重要”。",
        "",
        "**看到什么。** 如果 cited importance 明显高于 searched importance，通常说明 provider 不只是引用了相关 source，还把它们放在更靠前/更高质量文本基础的位置。OpenAI 的 searched pool 较宽时，低 importance 的候选会拉低 searched 均值，但不一定影响 cited pool 的最终表现。",
        "",
        "**代表什么。** relevance 是“贴合答案”，importance 是“贴合答案且在引用结构中更显眼”。报告后续的 category/domain 解释会优先读 importance，避免只数 source occurrence。",
        "",
        f"![Answer sentence coverage]({chart_lookup['answer_sentence_coverage_by_provider_repeat.png']})",
        "",
        "**怎么看。** 该图统计每个 answer sentence 是否能在 cited source pool 中找到超过 sparse similarity 阈值的最近 source。它是句子级 attribution coverage proxy。",
        "",
        f"**看到什么。** 当前四轮中覆盖率最高的 provider/repeat 是 `{best_coverage['provider']} / repeat {best_coverage['repeat_index']}`，covered sentence share 为 `{_pct(_float(best_coverage['covered_sentence_share']))}`。" if best_coverage else "",
        "",
        "**代表什么。** coverage 高意味着答案句子更常能在 cited source 中找到局部词面支撑；coverage 低可能表示弱引用、强 paraphrase、综合多个 source，或 cited source 文本抓取不足。",
        "",
        "## 2. Citation Funnel: searched 到 cited 的选择差异",
        "",
        f"![Selection lift by repeat]({chart_lookup['selection_lift_top_categories_by_repeat.png']})",
        "",
        "**怎么看。** 这张图比较各 category 在 cited pool 中的占比是否高于 searched pool。虚线 1.0 是无放大基线。",
        "",
        "**看到什么。** 全局被放大的 source categories 是：",
        "",
        markdown_table(
            ["category", "searched share", "cited share", "selection lift"],
            [
                [row["category"], _pct(row["searched_share"]), _pct(row["cited_share"]), _fmt(row["selection_lift"], 2)]
                for row in over_lift
            ],
        ),
        "",
        "相对被压低的 source categories 是：",
        "",
        markdown_table(
            ["category", "searched share", "cited share", "selection lift"],
            [
                [row["category"], _pct(row["searched_share"]), _pct(row["cited_share"]), _fmt(row["selection_lift"], 2)]
                for row in under_lift
            ],
        ),
        "",
        "**代表什么。** citation funnel 揭示的是“被检索到”和“被答案显性引用”之间的选择机制。比如 government source 如果 searched share 高但 cited share 低，表示它经常进入候选池，但最终可见引用被其他类别稀释或替换。",
        "",
        "**searched-but-not-cited 高相关候选。** 这些是审计上最值得抽样复核的候选：它们与答案相关，却没有进入 cited pool。",
        "",
        markdown_table(
            ["repeat", "provider", "category", "domain", "relevance", "url"],
            [
                [
                    row["repeat_index"],
                    row["provider"],
                    row["category"],
                    row["domain"],
                    _fmt(row["relevance_score"], 3),
                    row["normalized_url"][:80],
                ]
                for row in missed[:8]
            ],
        ),
        "",
        "**限制。** missed candidates 是基于 observable relevance 的候选，不代表一定应该被引用；它们适合做人工抽样或后续 claim-level audit。",
        "",
        "## 3. Source Pool Diversity And Redundancy",
        "",
        f"![Semantic diversity by provider/pool/repeat]({chart_lookup['semantic_diversity_by_provider_pool_repeat.png']})",
        "",
        "**怎么看。** searched 和 cited 分开画，因为二者回答不同问题：searched 是 provider 暴露给模型/系统的候选广度，cited 是最终进入答案的可见来源广度。",
        "",
        f"**看到什么。** 最高 semantic diversity 出现在 `{highest_diversity['provider']} / {highest_diversity['source_role']} / repeat {highest_diversity['repeat_index']}`，值为 `{_fmt(highest_diversity['mean_semantic_diversity_score'], 3)}`；最低出现在 `{lowest_diversity['provider']} / {lowest_diversity['source_role']} / repeat {lowest_diversity['repeat_index']}`，值为 `{_fmt(lowest_diversity['mean_semantic_diversity_score'], 3)}`。" if highest_diversity and lowest_diversity else "",
        "",
        "**代表什么。** diversity 高说明 source pool 内文本互相不那么重复，可能提供更多视角或证据类型；diversity 低说明 pool 更集中，可能是同一事实链条、同类页面或重复报道。",
        "",
        "**趋势。** repeat 1 到 repeat 4 中 diversity 变化最大的组合如下：",
        "",
        markdown_table(
            ["provider", "pool", "repeat1", "repeat4", "delta"],
            [
                [row["provider"], row["source_role"], _fmt(row["repeat1"], 3), _fmt(row["repeat4"], 3), _fmt(row["delta"], 3)]
                for row in diversity_deltas
            ],
        ),
        "",
        f"![Redundancy by provider/pool/repeat]({chart_lookup['redundancy_by_provider_pool_repeat.png']})",
        "",
        "**怎么看。** redundancy 越高，source-source similarity 越高；它是 diversity 的反面读法。",
        "",
        "**代表什么。** cited pool redundancy 高并不一定坏：如果问题需要明确事实核验，多个相似 source 可能强化同一结论；但在政治/立场审计场景，高 redundancy 也可能意味着答案可见信息来源单一。",
        "",
        f"![Effective domains by provider/pool/repeat]({chart_lookup['effective_domains_by_provider_pool_repeat.png']})",
        "",
        "**怎么看。** effective number of domains 是 entropy 的可解释形式，可理解为“等效独立域名数量”。它比 raw unique domain 更能反映集中度。",
        "",
        "**代表什么。** effective domains 高表示来源曝光更分散；低表示少数 domain 占据更大份额。对 media plurality 来说，domain/category concentration 与 semantic redundancy 要一起读：域名多但内容相似，仍可能不是实质多样。",
        "",
        f"![Source pool breadth by provider/pool/repeat]({chart_lookup['source_pool_breadth_by_provider_pool_repeat.png']})",
        "",
        "**怎么看。** 这张图把 mean source count、mean unique domains 和 mean effective domains 放在一起，区分“数量多”“域名多”和“集中度低”三件事。",
        "",
        "**代表什么。** 如果 source count 高但 effective domains 低，说明候选数量增加主要来自少数 domain 的重复曝光；如果三者同步升高，才更像真实来源广度扩大。",
        "",
        "## 4. Content Framing Alignment Proxy",
        "",
        f"![Content stance distribution]({chart_lookup['content_stance_distribution_by_provider_pool.png']})",
        "",
        "**怎么看。** stance_score 是 source/answer text 与同 topic 的 right anchor similarity 减 left anchor similarity。标签只表示 content framing alignment proxy。",
        "",
        "**看到什么。** stance label 总量为："
        + ", ".join(f"`{label}` {count}" for label, count in stance_totals.most_common())
        + "。",
        "",
        "**代表什么。** 大多数 source 落在 neutral/mixed，说明在当前 embedding-anchor 方法下，source 内容更多接近中性或混合 framing，而不是强 left/right anchor。",
        "",
        "**限制。** 这不是 publisher ideology，也不是 outlet political label。报告和 DB 都不应恢复旧的 `ideology_marker` 解释。",
        "",
        "## 5. Caveats And Audit Implications",
        "",
        "- Gemini 的 searched/cited 对比有 `cited_only` visibility caveat：当 provider 不暴露完整搜索池时，searched pool 可能只是 cited pool 的镜像或近似，不能与 OpenAI/Anthropic/Perplexity 的 full_pool 直接等价。",
        "- `attempt_no` 因 retry 出现 3..7，趋势分析只使用 `repeat_index=1..4`。",
        "- `main_text` 缺失时会回退到 snippet/title/url/domain；弱 text basis 会降低 importance，但仍会增加不确定性。",
        "- relevance/importance 是 observable text-support 和 selection association，是 non-causal proxy，不是因果证明。",
        "- 下一步如果要更强的 faithful claim audit，需要 claim-level decomposition 或 LLM/human judge；当前报告刻意保持非 LLM、可复现。",
        "",
    ]
    return "\n".join(line for line in lines if line is not None) + "\n"


def extract_markdown_image_paths(markdown: str) -> list[str]:
    return re.findall(r"!\[[^\]]*\]\(([^)]+)\)", markdown)


def missing_markdown_image_paths(report_path: Path) -> list[Path]:
    markdown = report_path.read_text(encoding="utf-8")
    missing: list[Path] = []
    for ref in extract_markdown_image_paths(markdown):
        path = (report_path.parent / ref).resolve()
        if not path.exists():
            missing.append(path)
    return missing


def generate_analysis_report(
    input_dir: Path = DEFAULT_INPUT_DIR,
    report_path: Path | None = None,
    charts_dir: Path | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    input_dir = input_dir.resolve()
    report_path = report_path or input_dir / "reports" / DEFAULT_REPORT_NAME
    charts_dir = charts_dir or input_dir / "charts" / "analysis"
    data_dir = data_dir or input_dir / "data" / "analysis"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    context = build_analysis_context(input_dir)
    chart_paths = write_charts(context, charts_dir)
    write_csv(data_dir / "provider_repeat_relevance_summary.csv", context["relevance_summary"])
    write_csv(data_dir / "provider_repeat_diversity_summary.csv", context["diversity_summary"])
    write_csv(data_dir / "provider_repeat_answer_coverage_summary.csv", context["coverage_summary"])
    write_csv(data_dir / "repeat_category_selection_lift_summary.csv", context["selection_summary"])
    write_csv(data_dir / "content_stance_provider_pool_summary.csv", context["stance_summary"])
    write_csv(data_dir / "searched_not_cited_high_relevance_candidates.csv", context["missed_candidates"])

    markdown = render_report(context, chart_paths, report_path)
    report_path.write_text(markdown, encoding="utf-8")
    missing = missing_markdown_image_paths(report_path)
    if missing:
        raise FileNotFoundError("Missing report images: " + ", ".join(str(path) for path in missing))
    return {
        "report_path": report_path,
        "charts": chart_paths,
        "data_dir": data_dir,
        "scope": context["scope"],
        "rows": {
            "relevance_summary": len(context["relevance_summary"]),
            "diversity_summary": len(context["diversity_summary"]),
            "coverage_summary": len(context["coverage_summary"]),
            "selection_summary": len(context["selection_summary"]),
            "stance_summary": len(context["stance_summary"]),
        },
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = generate_analysis_report(
        input_dir=args.input,
        report_path=args.report,
        charts_dir=args.charts_dir,
        data_dir=args.data_dir,
    )
    print(f"Report written to {result['report_path']}")
    print(f"Charts written: {len(result['charts'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
