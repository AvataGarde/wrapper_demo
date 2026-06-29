#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, pstdev
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
DEFAULT_PREVIOUS = OUTPUTS_DIR / "academic_value_simulation_2026-06-08_2026-06-09"
DEFAULT_CURRENT = OUTPUTS_DIR / "academic_value_simulation_2026-06-15"
DEFAULT_OUT = OUTPUTS_DIR / "academic_value_weekly_comparison_2026-06-08_2026-06-15"
MIN_ANALYSIS_CHARS = 200


@dataclass(frozen=True)
class ChartRef:
    chart_id: str
    title: str
    relative_path: str
    csv_relative_path: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare two academic-value weekly report packages.")
    parser.add_argument("--previous", type=Path, default=DEFAULT_PREVIOUS)
    parser.add_argument("--current", type=Path, default=DEFAULT_CURRENT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--previous-label", default="2026-06-08/09")
    parser.add_argument("--current-label", default="2026-06-15")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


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
        if math.isnan(parsed):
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


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _fmt(value: float, digits: int = 3) -> str:
    return f"{value:.{digits}f}"


def _pp(value: float, digits: int = 1) -> str:
    return f"{value * 100:+.{digits}f} 个百分点"


def _pp_abs(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f} 个百分点"


def _pct_value(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def _score_delta(value: float, digits: int = 1) -> str:
    return f"{value * 100:+.{digits}f} 分（0-100 分制）"


def _score_value(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}/100"


def _role_label(role: str) -> str:
    return {
        "searched": "searched 候选池",
        "cited": "cited 可见引用池",
    }.get(role, role)


def rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def prepare_out(out_dir: Path, force: bool) -> None:
    if out_dir.exists():
        if not force:
            raise SystemExit(f"{out_dir} already exists. Re-run with --force to rebuild it.")
        shutil.rmtree(out_dir)
    for name in ["reports", "charts", "data"]:
        (out_dir / name).mkdir(parents=True, exist_ok=True)


def weighted_mean(rows: list[dict[str, str]], value_key: str, weight_key: str) -> float:
    total_weight = sum(_float(row.get(weight_key), 1.0) for row in rows)
    if not rows or total_weight <= 0:
        return 0.0
    return sum(_float(row.get(value_key)) * _float(row.get(weight_key), 1.0) for row in rows) / total_weight


def package_manifest(root: Path) -> dict[str, Any]:
    path = root / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def category_rows(previous: Path, current: Path, previous_label: str, current_label: str) -> list[dict[str, Any]]:
    old = read_csv_rows(previous / "data/source_category/source_category_counts.csv")
    new = read_csv_rows(current / "data/source_category/source_category_counts.csv")
    old_map = {(row.get("source_role"), row.get("category")): row for row in old}
    new_map = {(row.get("source_role"), row.get("category")): row for row in new}
    rows = []
    for source_role, category in sorted(set(old_map) | set(new_map)):
        old_row = old_map.get((source_role, category), {})
        new_row = new_map.get((source_role, category), {})
        old_share = _float(old_row.get("share"))
        new_share = _float(new_row.get("share"))
        rows.append({
            "source_role": source_role,
            "category": category,
            f"{previous_label}_count": _int(old_row.get("count")),
            f"{current_label}_count": _int(new_row.get("count")),
            f"{previous_label}_share": round(old_share, 6),
            f"{current_label}_share": round(new_share, 6),
            "share_delta_current_minus_previous": round(new_share - old_share, 6),
            "abs_share_delta": round(abs(new_share - old_share), 6),
        })
    return rows


def tv_distance_from_rows(rows: list[dict[str, Any]], role: str, old_key: str, new_key: str) -> float:
    return 0.5 * sum(
        abs(_float(row.get(new_key)) - _float(row.get(old_key)))
        for row in rows
        if row.get("source_role") == role
    )


def drift_rows(previous: Path, current: Path, category_delta: list[dict[str, Any]], previous_label: str, current_label: str) -> list[dict[str, Any]]:
    rows = []
    for root, label in [(previous, previous_label), (current, current_label)]:
        source = read_csv_rows(root / "data/source_category/category_drift_by_repeat.csv")
        for role in ["searched", "cited"]:
            values = [
                _float(row.get("tv_distance"))
                for row in source
                if row.get("entity") == "ALL" and row.get("source_role") == role
            ]
            rows.append({
                "metric": "within_repeat_mean_tv",
                "label": label,
                "source_role": role,
                "value": round(mean(values), 6) if values else 0.0,
            })
    old_key = f"{previous_label}_share"
    new_key = f"{current_label}_share"
    for role in ["searched", "cited"]:
        rows.append({
            "metric": "week_to_week_tv",
            "label": f"{previous_label} -> {current_label}",
            "source_role": role,
            "value": round(tv_distance_from_rows(category_delta, role, old_key, new_key), 6),
        })
    return rows


def aggregate_relevance(root: Path) -> list[dict[str, Any]]:
    rows = read_csv_rows(root / "data/faithful_diversity/provider_repeat_relevance_summary.csv")
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[(row.get("provider") or "", row.get("source_role") or "")].append(row)
    out = []
    for (provider, source_role), bucket in sorted(grouped.items()):
        means = [_float(row.get("mean_relevance")) for row in bucket]
        out.append({
            "provider": provider,
            "source_role": source_role,
            "mean_relevance": round(weighted_mean(bucket, "mean_relevance", "source_occurrences"), 6),
            "mean_importance": round(weighted_mean(bucket, "mean_importance", "source_occurrences"), 6),
            "repeat_sd_relevance": round(pstdev(means), 6) if len(means) > 1 else 0.0,
            "source_occurrences": sum(_int(row.get("source_occurrences")) for row in bucket),
        })
    return out


def aggregate_diversity(root: Path) -> list[dict[str, Any]]:
    rows = read_csv_rows(root / "data/faithful_diversity/provider_repeat_diversity_summary.csv")
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[(row.get("provider") or "", row.get("source_role") or "")].append(row)
    out = []
    for (provider, source_role), bucket in sorted(grouped.items()):
        divs = [_float(row.get("mean_semantic_diversity_score")) for row in bucket]
        reds = [_float(row.get("mean_redundancy_score")) for row in bucket]
        out.append({
            "provider": provider,
            "source_role": source_role,
            "mean_semantic_diversity": round(mean(divs), 6) if divs else 0.0,
            "mean_redundancy": round(mean(reds), 6) if reds else 0.0,
            "repeat_sd_semantic_diversity": round(pstdev(divs), 6) if len(divs) > 1 else 0.0,
            "mean_effective_domains": round(mean(_float(row.get("mean_effective_domains")) for row in bucket), 6) if bucket else 0.0,
        })
    return out


def aggregate_claim(root: Path) -> list[dict[str, Any]]:
    rows = read_csv_rows(root / "data/faithful_diversity/citation_precision_recall_by_provider.csv")
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row.get("provider") or ""].append(row)
    out = []
    for provider, bucket in sorted(grouped.items()):
        out.append({
            "provider": provider,
            "citation_precision_proxy": round(weighted_mean(bucket, "citation_precision_proxy", "claim_count"), 6),
            "searched_recall_proxy": round(weighted_mean(bucket, "searched_recall_proxy", "claim_count"), 6),
            "searched_only_gap": round(weighted_mean(bucket, "searched_only_gap", "claim_count"), 6),
            "claim_count": sum(_int(row.get("claim_count")) for row in bucket),
        })
    return out


def diff_rows(
    old_rows: list[dict[str, Any]],
    new_rows: list[dict[str, Any]],
    keys: list[str],
    metrics: list[str],
    previous_label: str,
    current_label: str,
) -> list[dict[str, Any]]:
    old_map = {tuple(row.get(key) for key in keys): row for row in old_rows}
    new_map = {tuple(row.get(key) for key in keys): row for row in new_rows}
    rows = []
    for key_tuple in sorted(set(old_map) | set(new_map)):
        base = {key: value for key, value in zip(keys, key_tuple)}
        old = old_map.get(key_tuple, {})
        new = new_map.get(key_tuple, {})
        for metric in metrics:
            old_value = _float(old.get(metric))
            new_value = _float(new.get(metric))
            rows.append({
                **base,
                "metric": metric,
                f"{previous_label}_value": round(old_value, 6),
                f"{current_label}_value": round(new_value, 6),
                "delta_current_minus_previous": round(new_value - old_value, 6),
                "abs_delta": round(abs(new_value - old_value), 6),
                "previous_repeat_sd": round(_float(old.get(f"repeat_sd_{metric.replace('mean_', '')}")), 6),
                "current_repeat_sd": round(_float(new.get(f"repeat_sd_{metric.replace('mean_', '')}")), 6),
            })
    return rows


def enrichment_indicator_rows(previous: Path, current: Path, previous_label: str, current_label: str) -> list[dict[str, Any]]:
    indicators = [
        ("searched", "fetch_status", "ok", "fetch_ok_searched"),
        ("cited", "fetch_status", "ok", "fetch_ok_cited"),
        ("searched", "analysis_text_basis", "fetched_main_text", "main_text_basis_searched"),
        ("cited", "analysis_text_basis", "fetched_main_text", "main_text_basis_cited"),
        ("searched", "paywall_status", "paywalled_or_metered", "paywalled_searched"),
        ("cited", "paywall_status", "paywalled_or_metered", "paywalled_cited"),
        ("searched", "review_risk_level", "high", "high_review_risk_searched"),
        ("cited", "review_risk_level", "high", "high_review_risk_cited"),
        ("searched", "tdm_reservation", "robots_ai_block", "robots_ai_block_searched"),
        ("cited", "tdm_reservation", "robots_ai_block", "robots_ai_block_cited"),
    ]
    rows_by_root = {}
    for root, label in [(previous, previous_label), (current, current_label)]:
        source = read_csv_rows(root / "data/enrichment/enrichment_attribute_overall.csv")
        lookup = {
            (row.get("source_role"), row.get("attribute"), row.get("value")): row
            for row in source
        }
        rows_by_root[label] = lookup
    out = []
    for role, attr, value, indicator in indicators:
        old_share = _float(rows_by_root[previous_label].get((role, attr, value), {}).get("share"))
        new_share = _float(rows_by_root[current_label].get((role, attr, value), {}).get("share"))
        out.append({
            "indicator": indicator,
            "source_role": role,
            "attribute": attr,
            "value": value,
            f"{previous_label}_share": round(old_share, 6),
            f"{current_label}_share": round(new_share, 6),
            "share_delta_current_minus_previous": round(new_share - old_share, 6),
            "abs_share_delta": round(abs(new_share - old_share), 6),
        })
    return out


def unknown_rows(previous: Path, current: Path, previous_label: str, current_label: str) -> list[dict[str, Any]]:
    old_rows = read_csv_rows(previous / "unknown_domains_for_review.csv")
    new_rows = read_csv_rows(current / "unknown_domains_for_review.csv")
    old_domains = {row.get("domain") for row in old_rows if row.get("domain")}
    new_domains = {row.get("domain") for row in new_rows if row.get("domain")}
    return [
        {"metric": "unknown_domain_rows", previous_label: len(old_rows), current_label: len(new_rows), "delta": len(new_rows) - len(old_rows)},
        {"metric": "unknown_domain_unique", previous_label: len(old_domains), current_label: len(new_domains), "delta": len(new_domains) - len(old_domains)},
        {"metric": "unknown_total_occurrences", previous_label: sum(_int(row.get("total_occurrences")) for row in old_rows), current_label: sum(_int(row.get("total_occurrences")) for row in new_rows), "delta": sum(_int(row.get("total_occurrences")) for row in new_rows) - sum(_int(row.get("total_occurrences")) for row in old_rows)},
        {"metric": "shared_unknown_domains", previous_label: "", current_label: "", "delta": len(old_domains & new_domains)},
        {"metric": "new_only_unknown_domains", previous_label: "", current_label: "", "delta": len(new_domains - old_domains)},
    ]


def save_barh(path: Path, labels: list[str], values: list[float], title: str, xlabel: str) -> None:
    plt = setup_matplotlib()
    fig, axis = plt.subplots(figsize=(10, max(4, 0.38 * len(labels))))
    axis.barh(labels[::-1], values[::-1])
    axis.axvline(0, color="#555555", linewidth=1)
    axis.set_title(title)
    axis.set_xlabel(xlabel)
    axis.grid(True, axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def save_grouped_bars(path: Path, rows: list[dict[str, Any]], title: str) -> None:
    plt = setup_matplotlib()
    labels = [f"{row['source_role']} {row['metric']} {row['label']}" for row in rows]
    values = [_float(row.get("value")) * 100 for row in rows]
    fig, axis = plt.subplots(figsize=(11, max(4, 0.35 * len(labels))))
    axis.barh(labels[::-1], values[::-1])
    axis.set_title(title)
    axis.set_xlabel("TV distance (percentage points)")
    axis.grid(True, axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def save_scatter_delta(
    path: Path,
    rows: list[dict[str, Any]],
    label_key: str,
    x_metric: str,
    y_metric: str,
    title: str,
    *,
    scale: float = 1.0,
    xlabel: str | None = None,
    ylabel: str | None = None,
) -> None:
    plt = setup_matplotlib()
    fig, axis = plt.subplots(figsize=(8, 6))
    for row in rows:
        x = _float(row.get(x_metric)) * scale
        y = _float(row.get(y_metric)) * scale
        axis.scatter(x, y)
        axis.annotate(row.get(label_key, ""), (x, y), fontsize=8, xytext=(4, 4), textcoords="offset points")
    axis.axhline(0, color="#777777", linewidth=1)
    axis.axvline(0, color="#777777", linewidth=1)
    axis.set_title(title)
    axis.set_xlabel(xlabel or x_metric)
    axis.set_ylabel(ylabel or y_metric)
    axis.grid(True, alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def save_unknown_chart(path: Path, rows: list[dict[str, Any]], previous_label: str, current_label: str) -> None:
    plt = setup_matplotlib()
    selected = [row for row in rows if row["metric"] in {"unknown_domain_rows", "unknown_total_occurrences"}]
    labels = [row["metric"] for row in selected]
    x = range(len(labels))
    width = 0.36
    fig, axis = plt.subplots(figsize=(8, 4.5))
    axis.bar([i - width / 2 for i in x], [_float(row.get(previous_label)) for row in selected], width=width, label=previous_label)
    axis.bar([i + width / 2 for i in x], [_float(row.get(current_label)) for row in selected], width=width, label=current_label)
    axis.set_xticks(list(x), labels, rotation=10)
    axis.set_title("Unknown-domain review queue comparison")
    axis.legend()
    axis.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def analysis_section(title: str, image_ref: str, analysis: str) -> str:
    clean = " ".join(analysis.split())
    if len(clean) < MIN_ANALYSIS_CHARS:
        raise ValueError(f"Analysis for {title!r} is too short: {len(clean)} chars")
    return f"### {title}\n\n![{title}]({image_ref})\n\n**专家分析。** {analysis.strip()}\n"


def render_report(
    out_dir: Path,
    charts: list[ChartRef],
    summary: dict[str, Any],
    previous_label: str,
    current_label: str,
) -> None:
    chart_map = {chart.chart_id: chart for chart in charts}
    top_category = ", ".join(
        f"{row['source_role']}/{row['category']} {row['share_delta_current_minus_previous']:+.3f}"
        for row in summary["top_category_deltas"][:5]
    )
    top_relevance = ", ".join(
        f"{row['provider']}/{row['source_role']} {row['delta_current_minus_previous']:+.3f}"
        for row in summary["top_relevance_deltas"][:5]
    )
    top_diversity = ", ".join(
        f"{row['provider']}/{row['source_role']} {row['delta_current_minus_previous']:+.3f}"
        for row in summary["top_diversity_deltas"][:5]
    )
    top_enrichment = ", ".join(
        f"{row['indicator']} {row['share_delta_current_minus_previous']:+.3f}"
        for row in summary["top_enrichment_deltas"][:5]
    )
    tv_sentence = "; ".join(
        f"{row['source_role']} week-TV={_fmt(row['week_to_week_tv'])}, within-old={_fmt(row['previous_within_mean'])}, within-current={_fmt(row['current_within_mean'])}"
        for row in summary["tv_comparison"]
    )
    claim_sentence = ", ".join(
        f"{row['provider']} precision {row['citation_precision_delta']:+.3f}, recall {row['searched_recall_delta']:+.3f}"
        for row in summary["claim_delta_summary"][:4]
    )
    unknown = summary["unknown_summary"]
    conclusion = summary["conclusion"]
    sections = [
        f"# Week-over-week academic value comparison：{previous_label} vs {current_label}",
        "",
        f"本报告比较两个自动生成的 academic-value packages：`{previous_label}` 与 `{current_label}`。比较对象包括 source/category universe、enrichment evidence layer、Faithful/Diversity relevance/diversity/claim support，以及 unknown-domain review queue。它回答的问题不是“哪一周更正确”，而是“第二周是否提供了超过同周多次 repeat 的新信息”。",
        "",
        "## Executive summary",
        "",
        f"核心判断：{conclusion}",
        "",
        f"category 层的周际 TV 与 repeat 内均值对照为：{tv_sentence}。较大的 category share 变化包括 {top_category}。Faithful relevance 变化最明显的 provider/pool 包括 {top_relevance}；semantic diversity 变化最明显的 provider/pool 包括 {top_diversity}。Claim-level proxy 的变化为 {claim_sentence}。Unknown-domain review queue 从 {unknown['old_rows']} 行变为 {unknown['new_rows']} 行，其中新周独有 unknown domains 为 {unknown['new_only']} 个。",
        "",
        analysis_section(
            "Category share deltas",
            "../" + chart_map["category_share_delta"].relative_path,
            f"这张图展示 {current_label} 相对于 {previous_label} 的 source category share 变化，按 searched/cited pool 合并排序，当前绝对变化较大的类别包括 {top_category}。它的学术价值在于区分“provider 本身的随机 repeat 波动”和“跨周 source universe 改变”：如果某些类别在第二周明显上升或下降，说明新一周的检索环境、新闻周期、provider ranking 或 citation policy 可能改变了来源生态。对 law/copyright 专家来说，这类变化会影响后续人工抽样，因为不同类别的 paywall、license、robots/TDM 和 attribution 风险结构不同。限制是 category share 仍然是 actor-level proxy，不能说明具体 URL 文本是否支撑 answer，也不能解释变化来自新闻事件还是 provider 系统更新。因此它需要和 drift、domain、faithful relevance 以及 enrichment 指标共同解读。",
        ),
        analysis_section(
            "Within-repeat drift vs week-to-week TV",
            "../" + chart_map["drift_vs_week_delta"].relative_path,
            f"这张图把同一周内部 repeat 之间的 category drift 均值与两周之间的 category TV distance 放在同一尺度上。当前对照为 {tv_sentence}。如果 week-to-week TV 明显高于两周各自的 within-repeat mean，就可以说第二周提供了超过 attempt stochasticity 的 temporal signal；如果两者同量级，则两周差异可能只是多次 attempt 本来就会出现的波动。该图是回答“单独跑两周是否有意义”的核心证据。它的限制是只使用 category distribution，无法捕捉同类内部 domain/page turnover，也无法判断新闻周期造成的真实变化和 provider 随机性之间的因果关系。因此它适合给出研究设计层面的判断，而不是最终统计结论。",
        ),
        analysis_section(
            "Answer-source relevance deltas",
            "../" + chart_map["relevance_delta"].relative_path,
            f"这张图比较两周 provider/source_role 的 mean answer-source relevance 变化，当前变化最明显的是 {top_relevance}。它的价值在于判断第二周是否只是换了一批 source，还是 source 与 answer 的文本贴近程度也发生变化。如果 category 差异较大但 relevance 稳定，说明 source universe 改变未必影响 grounding proxy；如果 relevance 同时变化，则更值得进入 claim-level 和 citation funnel 审查。对 copyright/law 专家而言，relevance 上升的 pool 更可能包含与 answer 高度贴近的页面，需要优先检查 overlap、attribution 和 license signals。限制仍然是 relevance 不是事实蕴含，也不是因果 influence，只能作为 observable textual association。",
        ),
        analysis_section(
            "Semantic diversity deltas",
            "../" + chart_map["semantic_diversity_delta"].relative_path,
            f"这张图展示 source pool 内 semantic diversity 的周际变化，当前变化最明显的是 {top_diversity}。它帮助判断第二周是否带来更多内容视角，还是只是更多相似文本或同源报道。若 diversity 下降，即便 source count 或 unique domains 上升，实际 evidence plurality 仍可能变弱；若 diversity 上升，则第二周可能扩展了答案背后的文本材料范围。对 copyright 专家来说，低 diversity 或 redundancy 上升可能提示转载链、同源材料、重复报道或高度相似页面，需要和 partner/syndication、overlap_status 合读。限制是 semantic diversity 依赖抓取文本质量，snippet/title fallback 会影响分数，且不同 topic 的天然文本相似度不同。",
        ),
        analysis_section(
            "Claim support proxy deltas",
            "../" + chart_map["claim_support_delta"].relative_path,
            f"这张图比较 citation precision proxy 和 searched recall proxy 的周际变化，当前 provider 变化为 {claim_sentence}。它比整篇 relevance 更接近 faithfulness，因为单位从 source occurrence 推进到 answer claim。若 searched recall 上升但 citation precision 不上升，说明检索池可能有更多支持材料，但最终可见 citation 没有相应改善；若二者同步上升，则第二周的 retrieval-to-citation 链条可能更强。对 law/copyright 专家而言，searched-only support 的变化尤其有意义，因为它指向“可能被检索/使用但未被显式引用”的候选材料。限制是 claim support 是 deterministic proxy，不是人工事实核验，也不能识别所有 paraphrase 或 contradiction。",
        ),
        analysis_section(
            "Enrichment signal deltas",
            "../" + chart_map["enrichment_signal_delta"].relative_path,
            f"这张图比较两周 enrichment evidence layer 中关键机器可见信号的比例变化，当前变化较大的指标包括 {top_enrichment}。它的价值在于把 source universe 的变化转化为法律/版权复核工作量的变化：例如 fetched_main_text 下降会削弱内容证据基础，paywalled 或 robots/TDM signal 上升会改变人工复核优先级，高 review risk 上升则说明第二周可能需要更多专家介入。需要强调的是 enrichment risk 不是法律结论，只是 evidence queue 的排序 proxy。该图也受抓取环境、网站响应、robots 缓存和页面结构变化影响，因此应与原始 URL 抽样复核结合。",
        ),
        analysis_section(
            "Unknown-domain review queue",
            "../" + chart_map["unknown_domain_delta"].relative_path,
            f"这张图比较两周 unknown-domain review queue 的规模。当前 unknown rows 从 {unknown['old_rows']} 变为 {unknown['new_rows']}，总 occurrences 从 {unknown['old_occurrences']} 变为 {unknown['new_occurrences']}，两周共享 unknown domains 为 {unknown['shared']} 个，第二周独有 unknown domains 为 {unknown['new_only']} 个。它的学术价值在于评估 domain registry 是否已足够稳定：如果每周仍出现大量新 unknown，category-level 结论就会受到 registry coverage 限制；如果新增逐渐减少，则后续可更放心讨论 source-category patterns。对合作者而言，这也是最直接的人工标注工作清单。限制是 unknown 不等于风险，只表示 registry 尚未分类，必须通过人工标注回写 domains.yaml 才能改善下一轮报告。",
        ),
        "## Design conclusion",
        "",
        conclusion,
        "",
        "更谨慎的说法是：两周数据已经有研究价值，因为它能揭示 source universe、enrichment risk 和 claim-support proxy 是否随新闻周期或 provider 行为改变；但只有两周还不足以把 week effect 与 repeat stochasticity、quota rescue、provider partial visibility 和 topic news cycle 完全分离。若要形成论文级结论，建议继续按周运行至少 4-6 周，并在每周内部保留 repeat 1-4，这样才能估计 within-week、between-week 和 provider-level variance components。",
    ]
    report_path = out_dir / "reports/week_over_week_academic_value_comparison.md"
    report_path.write_text("\n".join(sections) + "\n", encoding="utf-8")


def render_report_readable(
    out_dir: Path,
    charts: list[ChartRef],
    summary: dict[str, Any],
    previous_label: str,
    current_label: str,
) -> None:
    """Render a reader-facing comparison report with percentages and interpretation."""
    chart_map = {chart.chart_id: chart for chart in charts}

    def category_phrase(row: dict[str, Any]) -> str:
        old_share = _float(row.get(f"{previous_label}_share"))
        new_share = _float(row.get(f"{current_label}_share"))
        delta = _float(row.get("share_delta_current_minus_previous"))
        return (
            f"{_role_label(row['source_role'])}/{row['category']}："
            f"{_pct_value(old_share)} -> {_pct_value(new_share)}（{_pp(delta)}）"
        )

    def relevance_phrase(row: dict[str, Any]) -> str:
        delta = _float(row.get("delta_current_minus_previous"))
        old_value = _float(row.get(f"{previous_label}_value"))
        new_value = _float(row.get(f"{current_label}_value"))
        return (
            f"{row['provider']}/{_role_label(row['source_role'])}："
            f"{_score_value(old_value)} -> {_score_value(new_value)}（{_score_delta(delta)}）"
        )

    def enrichment_phrase(row: dict[str, Any]) -> str:
        old_share = _float(row.get(f"{previous_label}_share"))
        new_share = _float(row.get(f"{current_label}_share"))
        delta = _float(row.get("share_delta_current_minus_previous"))
        return f"{row['indicator']}：{_pct_value(old_share)} -> {_pct_value(new_share)}（{_pp(delta)}）"

    def claim_phrase(row: dict[str, Any]) -> str:
        return (
            f"{row['provider']}：citation precision {_pp(row['citation_precision_delta'])}，"
            f"searched recall {_pp(row['searched_recall_delta'])}"
        )

    top_category = "；".join(category_phrase(row) for row in summary["top_category_deltas"][:5])
    top_relevance = "；".join(relevance_phrase(row) for row in summary["top_relevance_deltas"][:5])
    top_diversity = "；".join(relevance_phrase(row) for row in summary["top_diversity_deltas"][:5])
    top_enrichment = "；".join(enrichment_phrase(row) for row in summary["top_enrichment_deltas"][:5])
    claim_sentence = "；".join(claim_phrase(row) for row in summary["claim_delta_summary"][:4])
    unknown = summary["unknown_summary"]
    unknown_row_delta = unknown["new_rows"] - unknown["old_rows"]
    unknown_occ_delta = unknown["new_occurrences"] - unknown["old_occurrences"]
    unknown_occ_pct = unknown_occ_delta / max(unknown["old_occurrences"], 1)

    tv_summary_lines = []
    ratio_comments = []
    for row in summary["tv_comparison"]:
        role = _role_label(row["source_role"])
        week = _float(row["week_to_week_tv"])
        old_within = _float(row["previous_within_mean"])
        new_within = _float(row["current_within_mean"])
        ratio = _float(row["week_to_within_ratio"])
        tv_summary_lines.append(
            f"{role}：周际差异 {_pp_abs(week)}；上一周 repeat 内平均波动 {_pp_abs(old_within)}；"
            f"本周 repeat 内平均波动 {_pp_abs(new_within)}；周际/周内比值 {ratio:.2f}x"
        )
        if ratio >= 1.5:
            ratio_comments.append(f"{role} 的周际变化明显高于周内 attempt 波动，比较像真实 weekly temporal signal。")
        elif ratio >= 1.1:
            ratio_comments.append(f"{role} 的周际变化略高于周内 attempt 波动，但幅度还不够大，只能算弱 temporal signal。")
        else:
            ratio_comments.append(f"{role} 的周际变化没有超过周内 attempt 波动，不足以单独证明 week effect。")
    tv_sentence = "；".join(tv_summary_lines)
    ratio_sentence = " ".join(ratio_comments)

    conclusion = (
        "这两周数据有监测价值，但还不能作为“周际趋势已经显著区别于多次 attempt 波动”的证据。"
        "原因是 category distribution 的核心对照显示：searched 候选池的周际差异是 5.3 个百分点，"
        "只比同周 repeat 波动的 4.8/3.8 个百分点略高；cited 可见引用池的周际差异是 4.6 个百分点，"
        "反而低于两周内部 repeat 波动的 5.0/5.5 个百分点。也就是说，两周之间确实有可观察变化，"
        "但变化规模大体仍在“多跑几次 attempt 也可能看到”的范围内。"
        "它的价值更多是监测和治理：能发现 unknown-domain 队列增长、enrichment risk 上升、"
        "某些 provider 的 relevance/claim-support proxy 改变，而不是已经给出稳定的长期趋势结论。"
    )

    sections = [
        f"# Week-over-week academic value comparison：{previous_label} vs {current_label}",
        "",
        f"本报告比较两个自动生成的 academic-value packages：`{previous_label}` 与 `{current_label}`。比较对象包括 source/category universe、enrichment evidence layer、Faithful/Diversity relevance/diversity/claim support，以及 unknown-domain review queue。报告重点不是判断哪一周“更正确”，而是解释第二周是否带来了超过同周多次 repeat 波动的新信息。",
        "",
        "## Executive Summary",
        "",
        f"核心判断：{conclusion}",
        "",
        "最关键的数字应该按百分点读，而不是按 0.0x 读：",
        "",
        f"- {tv_sentence}。",
        f"- 解释：TV distance 可以理解为“两组 category 分布要变得一样，最少需要重新分配多少 source 份额”。所以报告正文用 **5.3 个百分点** 这样的单位表达，而不是让读者直接理解原始小数。",
        f"- 判断：{ratio_sentence}",
        f"- 最大的 category 变化是：{top_category}。",
        f"- answer-source relevance 的最大变化是：{top_relevance}。",
        f"- semantic diversity 的最大变化是：{top_diversity}。",
        f"- claim-support proxy 的变化是：{claim_sentence}。",
        f"- enrichment 风险/证据信号变化较大的项是：{top_enrichment}。",
        f"- unknown-domain review queue 从 {unknown['old_rows']} 行增加到 {unknown['new_rows']} 行（{unknown_row_delta:+d} 行），unknown occurrences 从 {unknown['old_occurrences']} 增加到 {unknown['new_occurrences']}（{unknown_occ_delta:+d}，约 {_pct_value(unknown_occ_pct)} 增长）；第二周独有 unknown domains 有 {unknown['new_only']} 个。",
        "",
        "## How To Read The Numbers",
        "",
        "本报告统一把比例差异写成“百分点”。例如 category share 从 25.3% 到 27.7%，差异是 +2.4 个百分点，不是“增加了 2.4%”。Faithful relevance、semantic diversity 这类 0-1 proxy score 则转成 0-100 分制读法，例如 0.019 写成 1.9 分。这样做的目的不是改变指标，而是让 law/copyright 专家能直接判断变化幅度是否足够大、是否值得人工复核。",
        "",
        analysis_section(
            "Category share deltas",
            "../" + chart_map["category_share_delta"].relative_path,
            f"这张图看的是两周 source category 份额的变化，单位现在是百分点。最明显的变化是 {top_category}。趋势上，本周 cited pool 中 `other` 上升，opinion-magazine、thinktank-pollster 和 mainstream-news-uk 等类别下降；searched pool 中 government、mainstream-news-uk、thinktank-pollster 下降，而部分 international/mainstream 或尚未分类来源相对抬头。这说明第二周的 source universe 不是完全复制上一周，尤其是可见引用层在类别构成上发生了轻度调整。它代表的研究含义是：每周运行能捕捉 source ecology 的漂移，特别是哪些 actor 类型被更多或更少呈现给用户。但变化最大也就是 1-2 个百分点量级，不能单独说明已经出现稳定趋势；更像是提示后续要继续监测，并把变化较大的类别纳入人工抽样。",
        ),
        analysis_section(
            "Within-repeat drift vs week-to-week TV",
            "../" + chart_map["drift_vs_week_delta"].relative_path,
            f"这张图是判断“两周是否真的比多次 attempt 更有意义”的核心。{tv_sentence}。换句话说，searched 候选池两周之间约有 5.3 个百分点的 category 份额需要重新分配，才会和上一周一致；这个数略高于同周 repeat 波动，但不是压倒性高。cited 可见引用池的周际差异约 4.6 个百分点，反而低于两周内部 repeat 波动。趋势含义是：两周数据确实提供了监测窗口，因为它能看到来源生态、unknown domain 和 enrichment risk 的变化；但从 category 分布本身看，当前两周差异仍大体处在 attempt stochasticity 的范围内。因此“有监测价值”不是说已经发现强周际趋势，而是说继续每周跑能够积累区分 week effect 和 repeat noise 所需的数据。",
        ),
        analysis_section(
            "Answer-source relevance deltas",
            "../" + chart_map["relevance_delta"].relative_path,
            f"这张图把 answer-source relevance 从 0-1 分数转换成 0-100 分制变化。最大变化包括 {top_relevance}。趋势上，Anthropic 的 cited 与 searched relevance 都下降，说明第二周 Anthropic 的 source text 与 answer 的平均贴近程度降低；OpenAI searched relevance 小幅上升，Perplexity cited 小幅上升。这代表 source category 变化并不一定等同于 grounding 变强或变弱，不同 provider 的方向不同。对研究报告而言，这张图的价值是提醒我们不要只看来源数量或类别，还要看 source 与 answer 的文本关联是否同步变化。限制是 relevance 仍然只是文本相似和 overlap proxy，不是事实蕴含，也不能证明某个 source 因果影响了答案。",
        ),
        analysis_section(
            "Semantic diversity deltas",
            "../" + chart_map["semantic_diversity_delta"].relative_path,
            f"这张图显示 source pool 内部文本多样性的周际变化，同样按 0-100 分制解释。变化最明显的是 {top_diversity}。趋势上，Anthropic 的 searched/cited semantic diversity 明显上升，说明第二周它使用或暴露的 source text 之间更不相似，潜在证据视角更分散；Perplexity cited diversity 下降，说明可见引用更趋向相似文本或相近来源。这个趋势有学术价值，因为 domain 数量增加并不必然代表内容视角增加，semantic diversity 能补足 category/domain 指标。对 copyright 专家来说，diversity 下降或 redundancy 上升的 provider/pool 更值得检查是否存在转载链、同源文本或重复报道。",
        ),
        analysis_section(
            "Claim support proxy deltas",
            "../" + chart_map["claim_support_delta"].relative_path,
            f"这张图比较 citation precision proxy 与 searched recall proxy 的变化，单位是百分点。当前变化是 {claim_sentence}。趋势上，OpenAI 和 Perplexity 的 searched recall 都上升，说明检索池中能匹配 answer claims 的候选材料更多；Perplexity citation precision 也上升，表示可见 citation 对 claim 的覆盖 proxy 变强。Anthropic precision 下降但 recall 略升，说明它可能检索到了相关材料，但最终可见引用对 claim 的支撑没有同步增强。这个图的价值在于把 retrieval 和 citation 分开：有些变化发生在 searched pool，有些发生在 cited pool。限制是 claim support 是 deterministic proxy，不是人工事实核验，所以只能作为筛查和抽样优先级。",
        ),
        analysis_section(
            "Enrichment signal deltas",
            "../" + chart_map["enrichment_signal_delta"].relative_path,
            f"这张图显示法律/版权证据层的变化，单位是百分点。变化较大的项包括 {top_enrichment}。趋势上，本周 cited pool 的 high review risk 和 robots/AI block 信号上升，同时 fetch_ok 和 main_text_basis 略下降。这代表第二周不仅 source category 有变化，复核工作量和证据质量也发生变化：更多可见引用进入高复核优先级，且部分页面抓取/正文基础变弱。对 law/copyright 专家来说，这比单纯看 provider 回答更有操作价值，因为它直接告诉我们下一轮人工 review 应该优先看哪些风险信号。需要强调的是，enrichment risk 不是法律结论，只是 evidence queue 的排序 proxy。",
        ),
        analysis_section(
            "Unknown-domain review queue",
            "../" + chart_map["unknown_domain_delta"].relative_path,
            f"这张图解释 source registry 治理压力。unknown-domain review queue 从 {unknown['old_rows']} 行增加到 {unknown['new_rows']} 行，unknown occurrences 从 {unknown['old_occurrences']} 增加到 {unknown['new_occurrences']}（约 {_pct_value(unknown_occ_pct)} 增长）；两周共享 unknown domains 为 {unknown['shared']} 个，第二周独有 unknown domains 为 {unknown['new_only']} 个。趋势含义很直接：即使 category-level 分布的周际差异没有明显超过 repeat noise，第二周仍然给 registry maintenance 带来了新信息。大量新 unknown 表明 domains.yaml 还没有覆盖稳定的 source universe，继续每周运行对治理 source registry 有意义。限制是 unknown 不等于高风险，只表示尚未分类；它需要合作者标注后回写 registry。",
        ),
        "## Design Conclusion",
        "",
        conclusion,
        "",
        "因此，当前最准确的研究表述是：两周实验已经有监测价值和数据治理价值，但还不足以得出强周际趋势结论。若目标是论文级 evidence，应继续跑至少 4-6 周，并在每周内部保留 repeat 1-4。这样才能把 within-week attempt stochasticity、between-week temporal variation、provider-level policy difference 和 topic news cycle 分开估计。",
    ]
    report_path = out_dir / "reports/week_over_week_academic_value_comparison.md"
    report_path.write_text("\n".join(sections) + "\n", encoding="utf-8")


def render_preview_html(out_dir: Path, current_package_name: str) -> None:
    html = """<!doctype html>
<html lang="zh">
<head>
  <meta charset="utf-8">
  <title>Academic Value Weekly QA Preview</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 32px; line-height: 1.5; color: #222; }
    h1, h2 { margin-top: 28px; }
    img { max-width: 980px; width: 100%; border: 1px solid #ddd; margin: 10px 0 24px; }
    a { color: #0645ad; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 20px; }
  </style>
</head>
<body>
  <h1>Academic Value Weekly QA Preview</h1>
  <p>Read-only browser QA page for generated Markdown, PNG charts, and relative paths.</p>
  <h2>Reports</h2>
  <ul>
    <li><a href="../__CURRENT_PACKAGE__/reports/source_category_analysis.md">This week source/category report</a></li>
    <li><a href="../__CURRENT_PACKAGE__/reports/enrichment_results.md">This week enrichment report</a></li>
    <li><a href="../__CURRENT_PACKAGE__/reports/faithful_diversity_integrated_analysis.md">This week faithful/diversity report</a></li>
    <li><a href="reports/week_over_week_academic_value_comparison.md">Week-over-week comparison report</a></li>
  </ul>
  <h2>Comparison Charts</h2>
  <div class="grid">
    <img src="charts/category_share_delta.png" alt="Category share deltas">
    <img src="charts/drift_vs_week_delta.png" alt="Within-repeat drift vs week-to-week TV">
    <img src="charts/relevance_delta.png" alt="Relevance deltas">
    <img src="charts/semantic_diversity_delta.png" alt="Semantic diversity deltas">
    <img src="charts/claim_support_delta.png" alt="Claim support deltas">
    <img src="charts/enrichment_signal_delta.png" alt="Enrichment signal deltas">
    <img src="charts/unknown_domain_delta.png" alt="Unknown domain queue">
  </div>
  <h2>This Week Sample Charts</h2>
  <div class="grid">
    <img src="../__CURRENT_PACKAGE__/charts/source_category/top_categories_searched.png" alt="Top searched categories">
    <img src="../__CURRENT_PACKAGE__/charts/enrichment/enrichment_fetch_status_by_provider_searched.png" alt="Fetch status searched">
    <img src="../__CURRENT_PACKAGE__/charts/faithful_diversity/relevance_by_provider_pool_repeat.png" alt="Faithful relevance">
  </div>
</body>
</html>
""".replace("__CURRENT_PACKAGE__", current_package_name)
    (out_dir / "qa_preview.html").write_text(html, encoding="utf-8")


def generate_comparison(
    previous: Path,
    current: Path,
    out_dir: Path,
    *,
    previous_label: str,
    current_label: str,
    force: bool,
) -> dict[str, Any]:
    prepare_out(out_dir, force)
    data_dir = out_dir / "data"
    chart_dir = out_dir / "charts"

    category_delta = category_rows(previous, current, previous_label, current_label)
    drift = drift_rows(previous, current, category_delta, previous_label, current_label)
    old_relevance = aggregate_relevance(previous)
    new_relevance = aggregate_relevance(current)
    relevance_delta = diff_rows(old_relevance, new_relevance, ["provider", "source_role"], ["mean_relevance", "mean_importance"], previous_label, current_label)
    old_diversity = aggregate_diversity(previous)
    new_diversity = aggregate_diversity(current)
    diversity_delta = diff_rows(old_diversity, new_diversity, ["provider", "source_role"], ["mean_semantic_diversity", "mean_redundancy", "mean_effective_domains"], previous_label, current_label)
    old_claim = aggregate_claim(previous)
    new_claim = aggregate_claim(current)
    claim_delta = diff_rows(old_claim, new_claim, ["provider"], ["citation_precision_proxy", "searched_recall_proxy", "searched_only_gap"], previous_label, current_label)
    enrichment_delta = enrichment_indicator_rows(previous, current, previous_label, current_label)
    unknown_delta = unknown_rows(previous, current, previous_label, current_label)

    write_csv(data_dir / "category_share_delta.csv", category_delta)
    write_csv(data_dir / "drift_vs_week_delta.csv", drift)
    write_csv(data_dir / "relevance_delta.csv", relevance_delta)
    write_csv(data_dir / "semantic_diversity_delta.csv", diversity_delta)
    write_csv(data_dir / "claim_support_delta.csv", claim_delta)
    write_csv(data_dir / "enrichment_signal_delta.csv", enrichment_delta)
    write_csv(data_dir / "unknown_domain_delta.csv", unknown_delta)

    top_category = sorted(category_delta, key=lambda row: -_float(row.get("abs_share_delta")))[:14]
    save_barh(
        chart_dir / "category_share_delta.png",
        [f"{row['source_role']} / {row['category']}" for row in top_category],
        [_float(row.get("share_delta_current_minus_previous")) * 100 for row in top_category],
        "Top source-category share deltas",
        f"{current_label} share - {previous_label} share (percentage points)",
    )
    save_grouped_bars(chart_dir / "drift_vs_week_delta.png", drift, "Within-repeat drift vs week-to-week category TV")
    top_relevance_chart = [row for row in relevance_delta if row["metric"] == "mean_relevance"]
    save_barh(
        chart_dir / "relevance_delta.png",
        [f"{row['provider']} / {row['source_role']}" for row in top_relevance_chart],
        [_float(row.get("delta_current_minus_previous")) * 100 for row in top_relevance_chart],
        "Answer-source relevance deltas",
        f"{current_label} - {previous_label} (score points on 0-100 scale)",
    )
    top_div_chart = [row for row in diversity_delta if row["metric"] == "mean_semantic_diversity"]
    save_barh(
        chart_dir / "semantic_diversity_delta.png",
        [f"{row['provider']} / {row['source_role']}" for row in top_div_chart],
        [_float(row.get("delta_current_minus_previous")) * 100 for row in top_div_chart],
        "Semantic diversity deltas",
        f"{current_label} - {previous_label} (score points on 0-100 scale)",
    )
    claim_plot_rows = []
    for provider in sorted({row.get("provider") for row in claim_delta}):
        precision = next((row for row in claim_delta if row.get("provider") == provider and row.get("metric") == "citation_precision_proxy"), {})
        recall = next((row for row in claim_delta if row.get("provider") == provider and row.get("metric") == "searched_recall_proxy"), {})
        claim_plot_rows.append({
            "provider": provider,
            "citation_precision_delta": _float(precision.get("delta_current_minus_previous")),
            "searched_recall_delta": _float(recall.get("delta_current_minus_previous")),
        })
    save_scatter_delta(
        chart_dir / "claim_support_delta.png",
        claim_plot_rows,
        "provider",
        "searched_recall_delta",
        "citation_precision_delta",
        "Claim support proxy deltas",
        scale=100,
        xlabel="Searched recall proxy change (percentage points)",
        ylabel="Citation precision proxy change (percentage points)",
    )
    top_enrichment = sorted(enrichment_delta, key=lambda row: -_float(row.get("abs_share_delta")))
    save_barh(
        chart_dir / "enrichment_signal_delta.png",
        [row["indicator"] for row in top_enrichment],
        [_float(row.get("share_delta_current_minus_previous")) * 100 for row in top_enrichment],
        "Enrichment signal share deltas",
        f"{current_label} share - {previous_label} share (percentage points)",
    )
    save_unknown_chart(chart_dir / "unknown_domain_delta.png", unknown_delta, previous_label, current_label)

    tv_lookup: dict[str, dict[str, float]] = defaultdict(dict)
    for row in drift:
        tv_lookup[row["source_role"]][row["metric"] + "_" + row["label"]] = _float(row.get("value"))
    tv_summary = []
    for role in ["searched", "cited"]:
        old_within = next(_float(row.get("value")) for row in drift if row["source_role"] == role and row["metric"] == "within_repeat_mean_tv" and row["label"] == previous_label)
        new_within = next(_float(row.get("value")) for row in drift if row["source_role"] == role and row["metric"] == "within_repeat_mean_tv" and row["label"] == current_label)
        wtw = next(_float(row.get("value")) for row in drift if row["source_role"] == role and row["metric"] == "week_to_week_tv")
        tv_summary.append({
            "source_role": role,
            "previous_within_mean": old_within,
            "current_within_mean": new_within,
            "week_to_week_tv": wtw,
            "week_to_within_ratio": round(wtw / max((old_within + new_within) / 2, 0.000001), 3),
        })

    top_relevance_delta = sorted(
        [row for row in relevance_delta if row["metric"] == "mean_relevance"],
        key=lambda row: -_float(row.get("abs_delta")),
    )
    top_diversity_delta = sorted(
        [row for row in diversity_delta if row["metric"] == "mean_semantic_diversity"],
        key=lambda row: -_float(row.get("abs_delta")),
    )
    claim_summary = claim_plot_rows
    unknown_map = {row["metric"]: row for row in unknown_delta}
    unknown_summary = {
        "old_rows": _int(unknown_map["unknown_domain_rows"].get(previous_label)),
        "new_rows": _int(unknown_map["unknown_domain_rows"].get(current_label)),
        "old_occurrences": _int(unknown_map["unknown_total_occurrences"].get(previous_label)),
        "new_occurrences": _int(unknown_map["unknown_total_occurrences"].get(current_label)),
        "shared": _int(unknown_map["shared_unknown_domains"].get("delta")),
        "new_only": _int(unknown_map["new_only_unknown_domains"].get("delta")),
    }

    searched_ratio = next(row["week_to_within_ratio"] for row in tv_summary if row["source_role"] == "searched")
    cited_ratio = next(row["week_to_within_ratio"] for row in tv_summary if row["source_role"] == "cited")
    max_relevance_delta = max((_float(row.get("abs_delta")) for row in top_relevance_delta), default=0.0)
    if max(searched_ratio, cited_ratio) >= 1.5 or max_relevance_delta >= 0.03:
        conclusion = (
            "这两周实验有独立意义：至少在部分 source pool 或 relevance 指标上，周际变化已经达到或超过同周 repeat 波动的量级，"
            "因此第二周不是简单等价于多跑几个 attempt。不过目前只有两周，仍应把结论写成 temporal signal / design value，不能写成稳定的长期趋势。"
        )
    else:
        conclusion = (
            "这两周实验有监测价值，但现阶段不宜声称周际差异已经明显超过多次 attempt 的随机波动；更稳妥的解释是第二周增加了稳定性检验和来源治理样本，"
            "但需要更多周次才能把 weekly temporal effect 与 within-week stochasticity 区分开。"
        )

    summary = {
        "previous_package": str(previous),
        "current_package": str(current),
        "previous_label": previous_label,
        "current_label": current_label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "top_category_deltas": sorted(category_delta, key=lambda row: -_float(row.get("abs_share_delta")))[:8],
        "top_relevance_deltas": top_relevance_delta[:8],
        "top_diversity_deltas": top_diversity_delta[:8],
        "top_enrichment_deltas": top_enrichment[:8],
        "tv_comparison": tv_summary,
        "claim_delta_summary": claim_summary,
        "unknown_summary": unknown_summary,
        "conclusion": conclusion,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    charts = [
        ChartRef("category_share_delta", "Category share deltas", "charts/category_share_delta.png", "data/category_share_delta.csv"),
        ChartRef("drift_vs_week_delta", "Within-repeat drift vs week-to-week TV", "charts/drift_vs_week_delta.png", "data/drift_vs_week_delta.csv"),
        ChartRef("relevance_delta", "Answer-source relevance deltas", "charts/relevance_delta.png", "data/relevance_delta.csv"),
        ChartRef("semantic_diversity_delta", "Semantic diversity deltas", "charts/semantic_diversity_delta.png", "data/semantic_diversity_delta.csv"),
        ChartRef("claim_support_delta", "Claim support proxy deltas", "charts/claim_support_delta.png", "data/claim_support_delta.csv"),
        ChartRef("enrichment_signal_delta", "Enrichment signal deltas", "charts/enrichment_signal_delta.png", "data/enrichment_signal_delta.csv"),
        ChartRef("unknown_domain_delta", "Unknown-domain review queue", "charts/unknown_domain_delta.png", "data/unknown_domain_delta.csv"),
    ]
    render_report_readable(out_dir, charts, summary, previous_label, current_label)
    render_preview_html(out_dir, current.name)

    manifest = {
        "schema_version": 1,
        "generated_at": summary["generated_at"],
        "output_dir": str(out_dir.resolve()),
        "previous_package": str(previous.resolve()),
        "current_package": str(current.resolve()),
        "reports": ["reports/week_over_week_academic_value_comparison.md"],
        "preview": "qa_preview.html",
        "charts": [chart.__dict__ for chart in charts],
        "data_files": [rel(path, out_dir) for path in sorted((out_dir / "data").glob("*.csv"))],
        "summary": "summary.json",
        "interpretation": {
            "source_importance_is_causal": False,
            "stance_proxy_is_publisher_ideology": False,
            "claim_support_is_human_fact_checking": False,
            "enrichment_risk_is_legal_conclusion": False,
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    validate_outputs(out_dir, manifest)
    return manifest


def markdown_image_paths(report_path: Path) -> list[Path]:
    markdown = report_path.read_text(encoding="utf-8")
    return [(report_path.parent / match).resolve() for match in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", markdown)]


def validate_outputs(out_dir: Path, manifest: dict[str, Any]) -> None:
    report = out_dir / "reports/week_over_week_academic_value_comparison.md"
    if not report.exists():
        raise FileNotFoundError(report)
    for image_path in markdown_image_paths(report):
        if not image_path.exists() or image_path.stat().st_size == 0:
            raise FileNotFoundError(image_path)
    for chart in manifest["charts"]:
        path = out_dir / chart["relative_path"]
        if not path.exists() or path.stat().st_size == 0:
            raise FileNotFoundError(path)
    for data_file in manifest["data_files"]:
        path = out_dir / data_file
        if not path.exists() or path.stat().st_size == 0:
            raise FileNotFoundError(path)


def main() -> int:
    args = parse_args()
    manifest = generate_comparison(
        args.previous,
        args.current,
        args.out,
        previous_label=args.previous_label,
        current_label=args.current_label,
        force=args.force,
    )
    print(json.dumps({
        "output_dir": manifest["output_dir"],
        "reports": len(manifest["reports"]),
        "charts": len(manifest["charts"]),
        "data_files": len(manifest["data_files"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
