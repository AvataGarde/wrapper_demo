#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.generate_0906_reports import BatchSpec, generate_reports
from scripts.compare_academic_value_weeks import generate_comparison
from scripts.generate_faithful_diversity_integrated_report import generate_integrated_report
from src.storage import OUTPUTS_DIR

DEFAULT_OUT = OUTPUTS_DIR / "academic_value_simulation_2026-06-08_2026-06-09"
DEFAULT_FAITHFUL_INPUT = OUTPUTS_DIR / "faithful_diversity_9_6_2026_report_gpu"
MIN_ANALYSIS_CHARS = 200

SOURCE_CHARTS = [
    "top_categories_searched.png",
    "top_categories_cited.png",
    "top_domains_excluding_other.png",
    "provider_source_preferences_top_categories.png",
    "searched_vs_cited_category_gap.png",
    "intra_provider_jaccard.png",
    "category_drift_by_repeat.png",
    "unknown_domains_by_provider.png",
    "new_unknown_domains_by_repeat.png",
]

SOURCE_DATA = [
    "source_category_counts.csv",
    "source_domain_counts_excluding_other.csv",
    "provider_source_preferences.csv",
    "within_provider_stability_summary.csv",
    "within_provider_stability_pairs.csv",
    "category_drift_by_repeat.csv",
    "domain_discovery_by_repeat.csv",
    "domain_diversity_by_repeat.csv",
    "provider_domain_overlap_by_repeat.csv",
    "source_occurrences_all.csv",
    "source_occurrences_cited.csv",
    "source_occurrences_searched.csv",
]

ENRICHMENT_ATTRIBUTES = [
    "fetch_status",
    "analysis_text_basis",
    "license_status",
    "paywall_status",
    "robots_ai_status",
    "tdm_reservation",
    "partner_status",
    "attribution_status",
    "overlap_status",
    "review_risk_level",
]

ENRICHMENT_DATA = [
    "enrichment_attribute_by_provider.csv",
    "enrichment_attribute_by_category.csv",
    "enrichment_attribute_overall.csv",
    "high_priority_enrichment_review_queue.csv",
]

FAITHFUL_ROOT_CSVS = [
    "source_relevance_metrics.csv",
    "answer_sentence_source_map.csv",
    "source_source_similarity_summary.csv",
    "source_pool_diversity.csv",
    "cited_vs_searched_selection.csv",
    "content_stance_metrics.csv",
    "faithfulness_provider_summary.csv",
    "source_category_importance.csv",
    "legal_signal_importance.csv",
    "answer_coverage_summary.csv",
    "category_selection_lift.csv",
    "claim_support_metrics.csv",
    "claim_source_evidence_map.csv",
    "citation_precision_recall_by_provider.csv",
    "searched_rank_to_citation_probability.csv",
    "missed_high_value_sources.csv",
    "relevance_weight_sensitivity.csv",
    "bootstrap_provider_differences.csv",
    "topic_framing_diversity_matrix.csv",
    "source_category_pathway_funnel.csv",
    "source_category_cooccurrence_network.csv",
]


@dataclass(frozen=True)
class ChartRef:
    chart_id: str
    title: str
    relative_path: str
    csv_relative_path: str | None
    section: str


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a clean academic-value simulation report package."
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--faithful-input", type=Path, default=DEFAULT_FAITHFUL_INPUT)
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
    parser.add_argument("--cost-profile", default="official_week1_2026_06_09")
    parser.add_argument("--source-label", default="0608/0609 四轮")
    parser.add_argument(
        "--source-description",
        default=(
            "本报告使用 `outputs/2026-06-08` 的前三轮和 `outputs/2026-06-09` "
            "的第四轮重新生成 source/category 图表。"
        ),
    )
    parser.add_argument(
        "--compute-faithful",
        action="store_true",
        help="Compute Faithful/Diversity metrics from the rebuilt merged enrichment JSONL before rendering reports.",
    )
    parser.add_argument("--embedding-model", default="all-MiniLM-L6-v2")
    parser.add_argument(
        "--faithful-python",
        type=Path,
        default=Path(sys.executable),
        help="Python executable used for compute_faithful_diversity.py when --compute-faithful is set.",
    )
    parser.add_argument("--hash-embeddings", action="store_true")
    parser.add_argument(
        "--compare-previous",
        type=Path,
        help="Optional previous academic_value_simulation package to compare against this output package.",
    )
    parser.add_argument("--previous-label", default="previous")
    parser.add_argument(
        "--current-label",
        help="Label used for this output package in the optional week-over-week comparison. Defaults to --source-label.",
    )
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--bootstrap-samples", type=int, default=400)
    return parser.parse_args(argv)


def default_batch_specs() -> list[BatchSpec]:
    return [
        BatchSpec("phase3-2026-06-08", 1, "phase3-2026-06-08"),
        BatchSpec("phase3-2026-06-09-r4", 4, "phase3-2026-06-09-r4"),
    ]


def parse_batch_specs(batch_args: list[list[str]] | None) -> list[BatchSpec]:
    if not batch_args:
        return default_batch_specs()
    return [BatchSpec(name, int(repeat_start), prefix) for name, repeat_start, prefix in batch_args]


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
        return parsed if parsed == parsed else default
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
    return f"{100 * value:.1f}%"


def _fmt(value: Any, digits: int = 3) -> str:
    return f"{_float(value):.{digits}f}"


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def copy_file(src: Path, dst: Path) -> Path:
    if not src.exists():
        raise FileNotFoundError(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst


def prepare_out_dir(out_dir: Path, force: bool) -> None:
    if out_dir.exists():
        if not force:
            raise SystemExit(f"{out_dir} already exists. Re-run with --force to rebuild it.")
        shutil.rmtree(out_dir)
    for name in [
        "reports",
        "charts/source_category",
        "charts/enrichment",
        "charts/faithful_diversity",
        "charts/weekly_comparison",
        "data/source_category",
        "data/enrichment",
        "data/faithful_diversity",
        "data/weekly_comparison",
    ]:
        (out_dir / name).mkdir(parents=True, exist_ok=True)


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def analysis_section(title: str, image_ref: str, analysis: str) -> str:
    clean = " ".join(analysis.split())
    if len(clean) < MIN_ANALYSIS_CHARS:
        raise ValueError(f"Analysis for {title!r} is too short: {len(clean)} chars")
    return f"### {title}\n\n![{title}]({image_ref})\n\n**专家分析。** {analysis.strip()}\n"


def setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def save_provider_preferences_chart(path: Path, rows: list[dict[str, str]]) -> Path:
    plt = setup_matplotlib()
    selected = []
    for role in ["searched", "cited"]:
        for provider in ["anthropic", "gemini", "openai", "perplexity"]:
            candidates = [
                row for row in rows
                if row.get("source_role") == role
                and row.get("provider") == provider
                and row.get("type") == "category"
            ]
            if candidates:
                top = max(candidates, key=lambda row: _float(row.get("share")))
                selected.append({
                    "label": f"{provider} / {role}\n{top.get('value')}",
                    "share": _float(top.get("share")),
                })
    fig, axis = plt.subplots(figsize=(11, 6))
    axis.barh([row["label"] for row in selected][::-1], [row["share"] for row in selected][::-1])
    axis.set_xlabel("share within provider and pool")
    axis.set_title("Top source category preference by provider and pool")
    axis.grid(True, axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def save_category_gap_chart(path: Path, rows: list[dict[str, str]]) -> Path:
    plt = setup_matplotlib()
    by_category: dict[str, dict[str, float]] = defaultdict(lambda: {"searched": 0.0, "cited": 0.0})
    for row in rows:
        by_category[row.get("category") or "unknown"][row.get("source_role") or "unknown"] = _float(row.get("share"))
    gaps = [
        (category, values["cited"] - values["searched"], values["searched"], values["cited"])
        for category, values in by_category.items()
    ]
    gaps = sorted(gaps, key=lambda item: abs(item[1]), reverse=True)[:12]
    labels = [item[0] for item in gaps][::-1]
    values = [item[1] for item in gaps][::-1]
    fig, axis = plt.subplots(figsize=(9, 6))
    axis.barh(labels, values)
    axis.axvline(0, color="#555555", linewidth=1)
    axis.set_xlabel("cited share - searched share")
    axis.set_title("Searched vs cited category share gap")
    axis.grid(True, axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def run_pipeline_rebuild(stage_dir: Path, batch_specs: list[BatchSpec], cost_profile: str) -> dict[str, Any]:
    return generate_reports(batch_specs, stage_dir, cost_profile_name=cost_profile)


def copy_source_category_outputs(stage_dir: Path, out_dir: Path) -> list[ChartRef]:
    data_src = stage_dir / "data"
    charts_src = stage_dir / "charts"
    chart_dir = out_dir / "charts" / "source_category"
    data_dir = out_dir / "data" / "source_category"
    for name in SOURCE_DATA:
        src = stage_dir / "source_and_enrichment" / name if name.startswith("source_occurrences") else data_src / name
        if src.exists():
            copy_file(src, data_dir / name)
    for provider in ["anthropic", "gemini", "openai", "perplexity"]:
        src = data_src / f"unknown_domains_{provider}.csv"
        if src.exists():
            copy_file(src, out_dir / src.name)
    copy_file(data_src / "unknown_domains_for_review.csv", out_dir / "unknown_domains_for_review.csv")

    preferences = read_csv_rows(data_src / "provider_source_preferences.csv")
    save_provider_preferences_chart(chart_dir / "provider_source_preferences_top_categories.png", preferences)
    category_counts = read_csv_rows(data_src / "source_category_counts.csv")
    save_category_gap_chart(chart_dir / "searched_vs_cited_category_gap.png", category_counts)
    for name in SOURCE_CHARTS:
        src = charts_src / name
        if src.exists() and not (chart_dir / name).exists():
            copy_file(src, chart_dir / name)
    csv_by_chart = {
        "top_categories_searched.png": "data/source_category/source_category_counts.csv",
        "top_categories_cited.png": "data/source_category/source_category_counts.csv",
        "top_domains_excluding_other.png": "data/source_category/source_domain_counts_excluding_other.csv",
        "provider_source_preferences_top_categories.png": "data/source_category/provider_source_preferences.csv",
        "searched_vs_cited_category_gap.png": "data/source_category/source_category_counts.csv",
        "intra_provider_jaccard.png": "data/source_category/within_provider_stability_summary.csv",
        "category_drift_by_repeat.png": "data/source_category/category_drift_by_repeat.csv",
        "unknown_domains_by_provider.png": "unknown_domains_for_review.csv",
        "new_unknown_domains_by_repeat.png": "data/source_category/domain_discovery_by_repeat.csv",
    }
    titles = {
        "top_categories_searched.png": "Top searched source categories",
        "top_categories_cited.png": "Top cited source categories",
        "top_domains_excluding_other.png": "Top source domains excluding other",
        "provider_source_preferences_top_categories.png": "Provider source category preferences",
        "searched_vs_cited_category_gap.png": "Searched vs cited category gap",
        "intra_provider_jaccard.png": "Intra-provider Jaccard stability",
        "category_drift_by_repeat.png": "Category drift by repeat",
        "unknown_domains_by_provider.png": "Unknown domains by provider",
        "new_unknown_domains_by_repeat.png": "New unknown domains by repeat",
    }
    return [
        ChartRef(
            chart_id=f"source_category.{Path(name).stem}",
            title=titles[name],
            relative_path=f"charts/source_category/{name}",
            csv_relative_path=csv_by_chart.get(name),
            section="source_category",
        )
        for name in SOURCE_CHARTS
        if (chart_dir / name).exists()
    ]


def copy_enrichment_outputs(stage_dir: Path, out_dir: Path) -> list[ChartRef]:
    chart_dir = out_dir / "charts" / "enrichment"
    data_dir = out_dir / "data" / "enrichment"
    for name in ENRICHMENT_DATA:
        copy_file(stage_dir / "data" / name, data_dir / name)
    chart_refs: list[ChartRef] = []
    for attribute in ENRICHMENT_ATTRIBUTES:
        for role in ["searched", "cited"]:
            name = f"enrichment_{attribute}_by_provider_{role}.png"
            copy_file(stage_dir / "charts" / name, chart_dir / name)
            chart_refs.append(ChartRef(
                chart_id=f"enrichment.{attribute}.{role}",
                title=f"{attribute} by provider ({role})",
                relative_path=f"charts/enrichment/{name}",
                csv_relative_path="data/enrichment/enrichment_attribute_by_provider.csv",
                section="enrichment",
            ))
    return chart_refs


def copy_faithful_inputs(faithful_input: Path, metrics_dir: Path) -> None:
    metrics_dir.mkdir(parents=True, exist_ok=True)
    for name in FAITHFUL_ROOT_CSVS + ["summary.json"]:
        src = faithful_input / name
        if src.exists():
            copy_file(src, metrics_dir / name)


def compute_faithful_inputs(
    stage_dir: Path,
    metrics_dir: Path,
    *,
    embedding_model: str,
    python_executable: Path,
    hash_embeddings: bool,
) -> None:
    metrics_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(python_executable),
        str(Path(__file__).parent / "compute_faithful_diversity.py"),
        "--cited",
        str(stage_dir / "source_and_enrichment" / "merged_enrichment_cited.jsonl"),
        "--searched",
        str(stage_dir / "source_and_enrichment" / "merged_enrichment_searched.jsonl"),
        "--out",
        str(metrics_dir),
        "--embedding-model",
        embedding_model,
    ]
    if hash_embeddings:
        command.append("--hash-embeddings")
    subprocess.run(command, check=True)


def build_faithful_outputs(
    stage_dir: Path,
    faithful_input: Path,
    out_dir: Path,
    bootstrap_samples: int,
    *,
    compute_faithful: bool = False,
    embedding_model: str = "all-MiniLM-L6-v2",
    faithful_python: Path = Path(sys.executable),
    hash_embeddings: bool = False,
) -> list[ChartRef]:
    with tempfile.TemporaryDirectory(prefix="academic-faithful-") as temp:
        metrics_dir = Path(temp) / "faithful"
        if compute_faithful:
            compute_faithful_inputs(
                stage_dir,
                metrics_dir,
                embedding_model=embedding_model,
                python_executable=faithful_python,
                hash_embeddings=hash_embeddings,
            )
        else:
            copy_faithful_inputs(faithful_input, metrics_dir)
        generate_integrated_report(
            input_dir=metrics_dir,
            cited_path=stage_dir / "source_and_enrichment" / "merged_enrichment_cited.jsonl",
            searched_path=stage_dir / "source_and_enrichment" / "merged_enrichment_searched.jsonl",
            bootstrap_samples=bootstrap_samples,
        )
        chart_dir = out_dir / "charts" / "faithful_diversity"
        data_dir = out_dir / "data" / "faithful_diversity"
        chart_refs: list[ChartRef] = []
        manifest = json.loads((metrics_dir / "faithful_diversity_artifact_manifest.json").read_text(encoding="utf-8"))
        for chart in manifest.get("charts", []):
            src = metrics_dir / chart["relative_path"]
            dst = chart_dir / Path(chart["relative_path"]).name
            copy_file(src, dst)
            chart_refs.append(ChartRef(
                chart_id=chart["id"],
                title=chart["title"],
                relative_path=f"charts/faithful_diversity/{dst.name}",
                csv_relative_path=None,
                section="faithful_diversity",
            ))
        for src in sorted(metrics_dir.glob("*.csv")):
            copy_file(src, data_dir / src.name)
        for src in sorted((metrics_dir / "data" / "analysis").glob("*.csv")):
            copy_file(src, data_dir / src.name)
        for name in ["summary.json", "extended_audit_summary.json", "faithful_diversity_artifact_manifest.json"]:
            src = metrics_dir / name
            if src.exists():
                copy_file(src, data_dir / name)
        return chart_refs


def build_weekly_comparison_outputs(
    out_dir: Path,
    previous_package: Path,
    *,
    previous_label: str,
    current_label: str,
) -> list[ChartRef]:
    """Generate an optional week-over-week comparison inside the same package."""
    with tempfile.TemporaryDirectory(prefix="academic-weekly-comparison-") as temp:
        temp_dir = Path(temp) / "comparison"
        comparison_manifest = generate_comparison(
            previous_package,
            out_dir,
            temp_dir,
            previous_label=previous_label,
            current_label=current_label,
            force=True,
        )

        report_src = temp_dir / "reports" / "week_over_week_academic_value_comparison.md"
        if report_src.exists():
            report_text = report_src.read_text(encoding="utf-8").replace(
                "../charts/",
                "../charts/weekly_comparison/",
            )
            (out_dir / "reports" / report_src.name).write_text(report_text, encoding="utf-8")

        chart_refs: list[ChartRef] = []
        for chart in comparison_manifest.get("charts", []):
            src = temp_dir / chart["relative_path"]
            dst = out_dir / "charts" / "weekly_comparison" / Path(chart["relative_path"]).name
            copy_file(src, dst)
            csv_path = chart.get("csv_relative_path")
            csv_relative_path = (
                f"data/weekly_comparison/{Path(csv_path).name}"
                if csv_path
                else None
            )
            source_chart_id = chart.get("id") or chart.get("chart_id") or Path(chart["relative_path"]).stem
            chart_refs.append(ChartRef(
                chart_id=f"weekly_comparison.{source_chart_id}",
                title=chart["title"],
                relative_path=f"charts/weekly_comparison/{dst.name}",
                csv_relative_path=csv_relative_path,
                section="weekly_comparison",
            ))

        data_dir = out_dir / "data" / "weekly_comparison"
        for src in sorted((temp_dir / "data").glob("*.csv")):
            copy_file(src, data_dir / src.name)
        for name in ["summary.json", "manifest.json"]:
            src = temp_dir / name
            if src.exists():
                copy_file(src, data_dir / name)
        return chart_refs


def top_categories(rows: list[dict[str, str]], role: str, n: int = 5) -> list[dict[str, str]]:
    selected = [row for row in rows if row.get("source_role") == role]
    return sorted(selected, key=lambda row: -_float(row.get("share")))[:n]


def source_stats(out_dir: Path) -> dict[str, Any]:
    data_dir = out_dir / "data" / "source_category"
    category_rows = read_csv_rows(data_dir / "source_category_counts.csv")
    domain_rows = read_csv_rows(data_dir / "source_domain_counts_excluding_other.csv")
    preference_rows = read_csv_rows(data_dir / "provider_source_preferences.csv")
    jaccard_rows = read_csv_rows(data_dir / "within_provider_stability_summary.csv")
    drift_rows = read_csv_rows(data_dir / "category_drift_by_repeat.csv")
    unknown_rows = read_csv_rows(out_dir / "unknown_domains_for_review.csv")
    gap_rows = []
    by_category: dict[str, dict[str, float]] = defaultdict(lambda: {"searched": 0.0, "cited": 0.0})
    for row in category_rows:
        by_category[row.get("category") or "unknown"][row.get("source_role") or ""] = _float(row.get("share"))
    for category, values in by_category.items():
        gap_rows.append({"category": category, "gap": values["cited"] - values["searched"], **values})
    return {
        "category_rows": category_rows,
        "searched_top": top_categories(category_rows, "searched"),
        "cited_top": top_categories(category_rows, "cited"),
        "domain_top": sorted(domain_rows, key=lambda row: -_int(row.get("count")))[:5],
        "preferences": preference_rows,
        "jaccard_best": sorted(jaccard_rows, key=lambda row: -_float(row.get("mean_domain_jaccard")))[:3],
        "jaccard_low": sorted(jaccard_rows, key=lambda row: _float(row.get("mean_domain_jaccard")))[:3],
        "drift_top": sorted(drift_rows, key=lambda row: -_float(row.get("tv_distance")))[:5],
        "gap_top": sorted(gap_rows, key=lambda row: abs(row["gap"]), reverse=True)[:6],
        "unknown_rows": unknown_rows,
        "unknown_by_provider": Counter(row.get("top_provider") for row in unknown_rows),
    }


def enrichment_stats(out_dir: Path) -> dict[str, Any]:
    overall = read_csv_rows(out_dir / "data" / "enrichment" / "enrichment_attribute_overall.csv")
    provider = read_csv_rows(out_dir / "data" / "enrichment" / "enrichment_attribute_by_provider.csv")
    high_priority = read_csv_rows(out_dir / "data" / "enrichment" / "high_priority_enrichment_review_queue.csv")
    return {"overall": overall, "provider": provider, "high_priority": high_priority}


def faithful_stats(out_dir: Path) -> dict[str, Any]:
    data_dir = out_dir / "data" / "faithful_diversity"
    return {
        "relevance": read_csv_rows(data_dir / "provider_repeat_relevance_summary.csv"),
        "diversity": read_csv_rows(data_dir / "provider_repeat_diversity_summary.csv"),
        "coverage": read_csv_rows(data_dir / "provider_repeat_answer_coverage_summary.csv"),
        "selection": read_csv_rows(data_dir / "repeat_category_selection_lift_summary.csv"),
        "stance": read_csv_rows(data_dir / "content_stance_provider_pool_summary.csv"),
        "claim": read_csv_rows(data_dir / "citation_precision_recall_by_provider.csv"),
        "bootstrap": read_csv_rows(data_dir / "bootstrap_provider_differences.csv"),
        "sensitivity": read_csv_rows(data_dir / "relevance_weight_sensitivity.csv"),
        "rank": read_csv_rows(data_dir / "searched_rank_to_citation_probability.csv"),
        "pathway": read_csv_rows(data_dir / "source_category_pathway_funnel.csv"),
        "cooccurrence": read_csv_rows(data_dir / "source_category_cooccurrence_network.csv"),
        "summary": json.loads((data_dir / "summary.json").read_text(encoding="utf-8")) if (data_dir / "summary.json").exists() else {},
    }


def rel_for_report(chart: ChartRef) -> str:
    return "../" + chart.relative_path


def render_source_category_report(
    out_dir: Path,
    charts: list[ChartRef],
    *,
    source_label: str,
    source_description: str,
) -> None:
    stats = source_stats(out_dir)
    charts_by_name = {Path(chart.relative_path).name: chart for chart in charts}
    searched = ", ".join(f"{row['category']}({_pct(_float(row['share']))})" for row in stats["searched_top"][:4])
    cited = ", ".join(f"{row['category']}({_pct(_float(row['share']))})" for row in stats["cited_top"][:4])
    domains = ", ".join(f"{row['domain']}({row['category']}, {row['count']})" for row in stats["domain_top"][:4])
    jbest = ", ".join(f"{row['provider']}/{row['source_role']}={_fmt(row['mean_domain_jaccard'])}" for row in stats["jaccard_best"])
    jlow = ", ".join(f"{row['provider']}/{row['source_role']}={_fmt(row['mean_domain_jaccard'])}" for row in stats["jaccard_low"])
    drift = ", ".join(f"{row['source_role']} {row['entity']} {row['repeat_pair']}={_fmt(row['tv_distance_pct_points'], 1)}pp" for row in stats["drift_top"][:3])
    gap = ", ".join(f"{row['category']}({_fmt(row['gap'], 3)})" for row in stats["gap_top"][:5])
    unknown_total = len(stats["unknown_rows"])
    unknown_top = ", ".join(f"{provider}={count}" for provider, count in stats["unknown_by_provider"].most_common(4))
    sections = [
        f"# Source Category Analysis：{source_label} source universe 学术价值模拟",
        "",
        f"{source_description} 分析对象不是模型回答内容本身，而是 provider 暴露、选择和最终引用的 source universe。这里的专家分析面向 law/copyright 合作者，用来判断图表是否能支撑后续研究设计；dashboard 后续只保留指标定义和图表读法。",
        "",
        analysis_section(
            "Top searched source categories",
            rel_for_report(charts_by_name["top_categories_searched.png"]),
            f"这张图衡量四轮实验中进入 searched pool 的 source actor 类型分布，当前前列类别为 {searched}。它的学术价值在于提供 provider 检索阶段的“候选来源生态”轮廓：如果 government、mainstream-news 或 thinktank-pollster 长期占据高位，就说明模型检索系统不是在随机抽取网页，而是在某些制度化信息源和媒体类型之间形成稳定偏好。对 copyright 和 law 专家而言，searched pool 很重要，因为它包含很多最终未引用但可能被模型看到、摘要或用于生成的材料；这能帮助区分“被用户看见的 citation exposure”和“系统内部候选 exposure”。需要改进的是，searched category 只告诉我们 actor 类型，不告诉我们具体页面是否被模型真正读取、是否有授权、是否存在 paywall 或 robots/TDM 限制，因此它适合作为来源生态和抽样框，而不能单独支持侵权、替代性或事实支撑结论。",
        ),
        analysis_section(
            "Top cited source categories",
            rel_for_report(charts_by_name["top_categories_cited.png"]),
            f"这张图显示最终进入答案可见引用的 source category，当前前列类别为 {cited}。与 searched 图相比，它更接近用户实际接触到的 source plurality，也是分析 citation behavior 的核心图表。学术上，它可以回答“AI search/answer system 最终把哪些类型的机构呈现为可信来源”这一问题，而不仅是检索到了什么。若 cited pool 中新闻媒体、政府网站或 opinion-magazine 的占比与 searched pool 明显不同，就说明模型或 provider citation policy 在候选来源到可见来源之间做了再筛选。对 law/copyright 专家而言，这张图能帮助识别哪些内容类型更可能获得可见 attribution，也能帮助制定人工复核优先级。但它不能直接证明某类 source 对答案产生了因果影响，也不能说明被引用页面的具体文本是否支撑了每个 answer claim；这些需要结合 enrichment 和 faithful/diversity 的 claim-level 指标继续验证。",
        ),
        analysis_section(
            "Top source domains excluding other",
            rel_for_report(charts_by_name["top_domains_excluding_other.png"]),
            f"这张图把 category 粒度下钻到 domain 粒度，当前高频域名包括 {domains}。它的价值在于识别 source universe 是否被少数大型网站主导。Category 图可能显示来源类型较多，但如果 top domains 中少数政府门户、主流新闻网站或百科页面占据很大比例，那么实际信息生态仍然可能集中。对版权和媒体多样性研究来说，domain concentration 是关键：同一个 domain 的大量页面可能具有相似版权条款、paywall 策略、robots/TDM 信号和编辑立场。这个图适合与 effective domains、HHI、semantic redundancy 一起阅读，判断“数量上的多样性”是否转化为“机构和内容上的多样性”。限制是 domain 本身不等于 publisher entity；大型平台、子域、镜像页面和政府资产域可能需要进一步合并或拆分，后续应让合作者通过 unknown-domain CSV 和 domains.yaml registry 校准实体归属。",
        ),
        analysis_section(
            "Provider source category preferences",
            rel_for_report(charts_by_name["provider_source_preferences_top_categories.png"]),
            "这张图按 provider 和 source pool 展示其最突出的 category preference。它的学术价值主要在比较系统级差异：不同 provider 可能使用不同搜索索引、ranking policy、citation renderer 和 grounding interface，因此 source universe 不应被简单合并成一个“LLM 平均值”。如果某个 provider 在 searched pool 中偏向 government，而另一个 provider 偏向 social-media 或 mainstream-news，那么后续关于答案可靠性、版权风险和媒体多样性的讨论都必须 provider-specific。对 law/copyright 专家来说，这张图可以帮助判断复核资源如何分配：高频偏好的 provider/category 组合应优先抽样，因为它们最可能影响总体结果。需要改进的是，目前 preference 以 occurrence share 计算，未纳入 source text 长度、页面可访问性、answer relevance 或 claim support，因此它是来源选择偏好图，不是内容使用强度图。",
        ),
        analysis_section(
            "Searched vs cited category gap",
            rel_for_report(charts_by_name["searched_vs_cited_category_gap.png"]),
            f"这张图直接比较 cited share 与 searched share 的差距，绝对差异最大的类别包括 {gap}。它回答的是 citation funnel 的选择问题：哪些类型的来源被检索到了但没有等比例进入答案引用，哪些类型则在最终引用中被放大。学术上，这比单独看 searched 或 cited 更有解释力，因为它把 retrieval exposure 与 visible citation exposure 分层。对 copyright 专家而言，searched 高但 cited 低的类别可能代表“潜在使用但不可见 attribution”的重点复核区；cited 高但 searched 低的类别则可能说明 provider 在答案阶段偏好引用某些更权威、更方便或更结构化的页面。限制是该图仍在 category 粒度，无法判断具体 URL 是否支撑某条 claim，也无法揭示模型内部为什么选择或放弃某个 source；它应与 missed high-value sources、rank-to-citation probability 和 claim support matrix 结合。",
        ),
        analysis_section(
            "Intra-provider Jaccard stability",
            rel_for_report(charts_by_name["intra_provider_jaccard.png"]),
            f"这张图用 Jaccard overlap 衡量同一 provider 在不同 repeat 中 source/domain 是否稳定。当前 domain-level 较高的组合包括 {jbest}，较低的组合包括 {jlow}。它的学术价值在于检验“重复运行是否产生相似的来源宇宙”。如果同一 provider 在四轮中 domain overlap 很低，说明单次实验不足以代表该 provider 的 source behavior，后续研究需要 repeated measures 或 confidence interval。反过来，如果 domain overlap 稳定但 URL overlap 很低，说明 provider 可能稳定回到同一机构，却选择不同页面，这对 media plurality 与 copyright review 的含义不同：前者关心机构多样性，后者关心具体页面内容和权利信号。该图的限制是 Jaccard 只看集合重叠，不看 source 排名、文本相关度或 citation position，因此它是稳定性图，而不是质量或合法性图。",
        ),
        analysis_section(
            "Category drift by repeat",
            rel_for_report(charts_by_name["category_drift_by_repeat.png"]),
            f"这张图用 total variation distance 衡量 category distribution 在 repeat 之间的漂移，当前较大的变化包括 {drift}。它可以支持一个重要的研究判断：四轮重复是否足以捕捉 provider source selection 的波动。如果 category drift 从 repeat 1 到 repeat 4 维持在较低区间，说明总体类别结构相对稳定，后续可以更有信心讨论 provider-level patterns；如果某些 provider 或 pool 漂移明显，则需要增加 repeat 或按 topic/framing 分层。对 law/copyright 专家而言，drift 高意味着一次性抽样可能遗漏风险类型，例如某一轮出现较多 paywalled、social-media 或 opinion-magazine 来源。限制是 drift 只在 category share 上计算，不反映同类内部的 domain 更替，也不反映 source 内容是否重复；因此它应与 Jaccard 和 semantic diversity 联合解读。",
        ),
        analysis_section(
            "Unknown domains by provider",
            rel_for_report(charts_by_name["unknown_domains_by_provider.png"]),
            f"这张图展示尚需合作者标注的 unknown domains 在 provider 间的分布，当前根目录 review CSV 共 {unknown_total} 行，top provider 分布为 {unknown_top}。它的学术价值非常实际：source category analysis 的可信度取决于 domains.yaml registry 的覆盖率，如果高频 unknown domains 未被审阅，category distribution 可能把重要来源误归为 other 或遗漏其机构属性。对 law/copyright 合作者而言，根目录 `unknown_domains_for_review.csv` 是最直接的协作入口，标注后可以回写 registry，下一轮报告会自动变得更准确。这个图不是研究结论本身，而是数据质量和人工校准工作量的度量。需要改进的是，unknown review 应保留 evidence：sample URL、provider breakdown、repeat 出现位置、top pool、建议 category 和 reviewer notes，否则合作者难以快速判断域名归属。",
        ),
        analysis_section(
            "New unknown domains by repeat",
            rel_for_report(charts_by_name["new_unknown_domains_by_repeat.png"]),
            "这张图关注每轮新增 unknown domain 的数量，是判断 registry 是否逐步收敛的重要质量指标。如果 repeat 越往后新增 unknown 明显减少，说明当前 source registry 已经覆盖了主要高频来源，后续人工维护成本会下降；如果第四轮仍持续出现大量新增 unknown，则说明 source universe 仍在扩张，任何 category-level 结论都应保留更强 caveat。对 copyright 和 law 专家而言，该图可以帮助决定标注节奏：先处理跨 repeat 多次出现、被 cited、或出现在高风险 enrichment queue 中的 domains，而不是平均分配时间。该图的限制在于新增 unknown 不等于新增风险；有些 domain 可能是低频机构页面或无关资产域。它的学术价值主要在数据治理和抽样框完整性，不在直接解释模型答案。",
        ),
    ]
    (out_dir / "reports" / "source_category_analysis.md").write_text("\n".join(sections) + "\n", encoding="utf-8")


ATTRIBUTE_MEANINGS = {
    "fetch_status": "页面抓取是否成功，决定后续 metadata 与正文分析的证据边界。",
    "analysis_text_basis": "相似度和 overlap 分析实际使用的文本来源，包括正文、snippet、标题或 URL fallback。",
    "license_status": "机器可见的 license/copyright/terms 信号，用于排序人工复核，不是法律结论。",
    "paywall_status": "机器可见的 paywall、metered access 或 registration 信号。",
    "robots_ai_status": "robots、noai 或 crawler restriction 类信号，表示机器可见的访问限制线索。",
    "tdm_reservation": "TDM/AI training reservation 类信号，适合版权专家进一步核验。",
    "partner_status": "页面或 metadata 中 partner、syndication、licensed-by 等关系线索。",
    "attribution_status": "答案是否以 URL、domain、title、cite tag 或数字脚注呈现 source identity。",
    "overlap_status": "answer 与 source text 的 exact/near-verbatim overlap 分档。",
    "review_risk_level": "综合 enrichment 线索后的人工复核优先级，不等于违法或侵权判断。",
}


def enrichment_overall_sentence(stats: dict[str, Any], attribute: str, role: str) -> str:
    rows = [
        row for row in stats["overall"]
        if row.get("attribute") == attribute and row.get("source_role") == role
    ]
    top = sorted(rows, key=lambda row: -_int(row.get("count")))[:3]
    return ", ".join(f"{row['value']}={row['count']}({_pct(_float(row['share']))})" for row in top)


def enrichment_provider_extreme(stats: dict[str, Any], attribute: str, role: str) -> str:
    rows = [
        row for row in stats["provider"]
        if row.get("attribute") == attribute and row.get("source_role") == role
    ]
    if not rows:
        return "provider 差异不足以排序"
    top = max(rows, key=lambda row: _float(row.get("share")))
    return f"{top.get('provider')} / {top.get('value')}={_pct(_float(top.get('share')))}"


def render_enrichment_report(out_dir: Path, charts: list[ChartRef], *, source_label: str) -> None:
    stats = enrichment_stats(out_dir)
    charts_by_name = {Path(chart.relative_path).name: chart for chart in charts}
    sections = [
        f"# Enrichment Results：{source_label} evidence layer 学术价值模拟",
        "",
        "本报告解释 Phase 3 enrichment 图表是否足以支持 law/copyright 专家复核。Enrichment 的任务不是给出法律结论，而是把 provider 返回的 URL 转成可审计 evidence record：页面是否可抓取、分析文本来自哪里、是否出现 license/paywall/robots/TDM/partner/attribution/overlap 等机器可见信号。",
    ]
    for attribute in ENRICHMENT_ATTRIBUTES:
        for role in ["searched", "cited"]:
            name = f"enrichment_{attribute}_by_provider_{role}.png"
            top_values = enrichment_overall_sentence(stats, attribute, role)
            provider_extreme = enrichment_provider_extreme(stats, attribute, role)
            role_note = "searched pool 代表 provider 检索或候选来源空间" if role == "searched" else "cited pool 代表用户最终可见的引用来源空间"
            analysis = (
                f"这张图展示 `{attribute}` 在 {role} pool 中按 provider 的分布。{ATTRIBUTE_MEANINGS[attribute]} 当前总体高频状态为 {top_values}，provider 层最突出的组合是 {provider_extreme}。"
                f"学术上，{role_note}，因此该图能帮助专家区分“系统看到或暴露了什么”和“用户最终看到什么”。对 copyright/law 审阅来说，这类图的价值不在于自动判断风险，而在于建立复核优先级：如果某 provider 在 cited pool 中有更多弱 attribution、paywall、robots/TDM 或正文不可用记录，就应优先抽样查看原网页、headers、terms 和 answer citation context。"
                f"需要特别注意的是，unknown 或 missing 通常表示机器没有看到足够证据，不表示不存在相关事实；signal 也只是线索，不等于法律结论。该图适合与 source relevance、claim support 和 review queue 合读，避免把低质量抓取或弱文本基础误解为没有使用、没有风险或没有版权问题。"
            )
            sections.append(analysis_section(f"{attribute} by provider ({role})", rel_for_report(charts_by_name[name]), analysis))
    high_priority = len(stats["high_priority"])
    sections += [
        "## 人工复核价值总结",
        "",
        f"当前 high-priority enrichment review queue 共有 `{high_priority}` 条记录。它的学术意义是把大规模 URL 审阅转化为可排序的 evidence queue：优先看被 cited、高频、正文可用、且出现 license/paywall/robots/overlap/attribution 异常线索的页面。对专家评估而言，这比随机打开全部 URL 更可行，也更容易产生可复现的标注协议。",
    ]
    (out_dir / "reports" / "enrichment_results.md").write_text("\n".join(sections) + "\n", encoding="utf-8")


def faithful_lookup(stats: dict[str, Any]) -> dict[str, str]:
    summary = stats["summary"]
    role_counts = summary.get("source_occurrences_by_role") or {}
    top_relevance = sorted(stats["relevance"], key=lambda row: -_float(row.get("mean_relevance")))[:3]
    best_coverage = max(stats["coverage"], key=lambda row: _float(row.get("covered_sentence_share")), default={})
    highest_div = max(stats["diversity"], key=lambda row: _float(row.get("mean_semantic_diversity_score")), default={})
    lowest_div = min(stats["diversity"], key=lambda row: _float(row.get("mean_semantic_diversity_score")), default={})
    best_claim = max(stats["claim"], key=lambda row: _float(row.get("citation_precision_proxy")), default={})
    openai_boot = next((row for row in stats["bootstrap"] if row.get("provider") == "openai"), {})
    sensitivity_max = max(
        (_float(row.get("delta_vs_recorded_baseline")) for row in stats["sensitivity"] if row.get("weight_scheme") != "baseline_45_35_20"),
        key=abs,
        default=0.0,
    )
    top_path = sorted(stats["pathway"], key=lambda row: -_int(row.get("source_count")))[:3]
    return {
        "scope": f"{summary.get('source_occurrences', 0)} source occurrences; searched {role_counts.get('searched', 0)}, cited {role_counts.get('cited', 0)}",
        "top_relevance": ", ".join(f"{row['provider']}/{row['source_role']}/r{row['repeat_index']}={_fmt(row['mean_relevance'])}" for row in top_relevance),
        "best_coverage": f"{best_coverage.get('provider', 'n/a')} r{best_coverage.get('repeat_index', 'n/a')}={_pct(_float(best_coverage.get('covered_sentence_share')))}",
        "diversity_range": f"highest {highest_div.get('provider', 'n/a')}/{highest_div.get('source_role', 'n/a')}={_fmt(highest_div.get('mean_semantic_diversity_score'))}; lowest {lowest_div.get('provider', 'n/a')}/{lowest_div.get('source_role', 'n/a')}={_fmt(lowest_div.get('mean_semantic_diversity_score'))}",
        "best_claim": f"{best_claim.get('provider', 'n/a')} r{best_claim.get('repeat_index', 'n/a')}={_pct(_float(best_claim.get('citation_precision_proxy')))}",
        "openai_gap": f"{_fmt(openai_boot.get('observed_difference'))} CI [{_fmt(openai_boot.get('ci_low_2_5'))}, {_fmt(openai_boot.get('ci_high_97_5'))}]",
        "sensitivity": _fmt(sensitivity_max),
        "pathways": ", ".join(f"{row.get('from_category')}->{row.get('to_category')}({row.get('source_count')})" for row in top_path),
    }


FAITHFUL_ANALYSES = {
    "analysis.relevance_by_provider_pool_repeat": ("Answer-source relevance", "这张图衡量 answer 与 source analysis text 的整体相关性，结合 dense cosine、TF-IDF cosine 和 overlap signals。当前数据范围为 {scope}，高相关组合包括 {top_relevance}。它的学术价值在于把 provider 的 source selection 从“链接数量”推进到“文本上是否贴近答案”的层面：如果 cited pool consistently 高于 searched pool，说明最终引用确实更接近答案；如果 searched pool 有大量低相关候选，则可以研究 provider 如何筛选来源。限制是 relevance 不是事实蕴含，也不是因果 influence；它只能说明文本可观察接近，不能证明 source 支撑每个 claim。对 law/copyright 专家而言，这张图适合决定哪些 provider/pool 需要更深入的 overlap、claim support 和人工抽样。"),
    "analysis.importance_by_provider_pool_repeat": ("Source importance", "这张图在 relevance 基础上加入 citation rank weight 与 text-basis quality weight，试图衡量 source 在可见 citation structure 中的可观察重要度。与简单计数相比，它更接近专家关心的“哪些来源既相关、又被放在较突出位置、且有较可靠文本基础”。学术价值在于可以把 source category/domain 的影响份额从 occurrence count 升级为 weighted association，避免高频但低相关或弱文本来源主导解释。限制也很明确：importance 不是模型内部因果权重，不代表该 source 造成了答案中的某句话；它只是审计排序指标。后续如果要支持更强结论，需要 claim-level evidence map 或人工标注验证。"),
    "analysis.answer_sentence_coverage_by_provider_repeat": ("Answer sentence coverage", "这张图把答案拆到句子层面，衡量每个 answer sentence 是否能在 cited sources 中找到足够近的文本支撑，当前最佳覆盖组合为 {best_coverage}。它比整篇 answer-source relevance 更接近 citation faithfulness，因为它开始询问答案内部不同句子是否都能追溯到来源。对专家来说，覆盖率低的 provider/repeat 是人工审阅的优先对象：可能存在综合性陈述、未引用事实、弱 attribution 或 source text 抓取不足。限制是这里使用 sparse similarity，不等于严格 factual support；paraphrase、多源综合和反事实矛盾都可能被低估或误判。因此它适合作为筛查，不适合作为最终事实核验。"),
    "analysis.selection_lift_top_categories_by_repeat": ("Selection lift", "这张图显示哪些 category 从 searched pool 到 cited pool 被放大或压低。它的研究价值在于揭示 citation funnel：provider 不只是检索来源，还会把某些类型的来源更频繁地呈现给用户。如果 opinion-magazine、academic、government 或 local-civic 的 lift 长期偏高或偏低，就可以形成关于 provider citation policy、权威性偏好和可见来源多样性的假设。对 copyright/law 专家来说，被压低但高相关的 searched category 可能提示“未可见归因但可能参与生成”的候选区。限制是 lift 只比较比例，不解释为什么选择，也不判断内容是否支撑 claim。"),
    "analysis.semantic_diversity_by_provider_pool_repeat": ("Semantic diversity", "这张图衡量 source pool 内 source-source 文本差异，当前 diversity 范围为 {diversity_range}。学术价值在于它补足 domain/category 多样性：两个 provider 可能引用不同域名，但如果文本内容高度相似，用户实际获得的证据视角仍然有限。相反，semantic diversity 高说明来源之间提供了更不同的文本材料，可能更适合支持多视角分析。对版权专家而言，semantic diversity 也能帮助识别重复报道、转载或同源文本链条。限制是 similarity 依赖抓取文本质量，title/snippet fallback 会降低解释力；还需要与 domain entity resolution 和 partner/syndication 信号结合。"),
    "analysis.redundancy_by_provider_pool_repeat": ("Redundancy", "这张图是 semantic diversity 的反面读法：redundancy 越高，source-source similarity 越高。学术上，冗余并不总是负面；在事实核验任务中，多篇相似报道可能增加同一事实的可验证性。但在 media plurality、source diversity 或版权替代性问题中，高冗余可能意味着模型反复使用相似文本或同一报道链，降低视角多样性并提高内容替代风险。专家应把它与 category/domain concentration、partner_status 和 overlap_status 合读，判断冗余来自同一机构、同一通讯社、同一政府材料，还是公共事实的自然重复。该指标不是侵权证据，只是定位重复来源生态的筛查工具。"),
    "analysis.effective_domains_by_provider_pool_repeat": ("Effective domains", "这张图用 effective number of domains 表示 domain exposure 的集中度。相比 unique domain count，它会惩罚少数高频 domain 的主导，因此更适合作为 media plurality 指标。若 source count 很高但 effective domains 较低，说明更多链接并未带来相应的机构多样性；若 cited pool effective domains 低于 searched pool，则说明 citation 阶段进一步集中来源。对 law/copyright 专家而言，这能帮助识别高频 publisher 或机构是否承担了过多 evidence load。限制是 domain 不总等于 publisher，子域、资产域和 syndication 关系需要人工或 registry 继续校准。"),
    "analysis.source_pool_breadth_by_provider_pool_repeat": ("Source pool breadth", "这张图同时展示 source count、unique domains 和 effective domains，用来区分数量、域名数和集中度三个概念。它的学术价值在于防止把“链接多”误读为“来源多样”。OpenAI 这类 provider 可能暴露较大 searched pool，但如果 effective domains 没有同步增长，就意味着候选池仍可能集中。Cited pool 较窄也不一定坏，因为答案需要简洁引用；关键是看窄化过程是否保留了必要视角和证据类型。该图应作为 pipeline health 和 provider comparison 的基础图，而不是单独判断 answer faithfulness 或法律风险。"),
    "analysis.content_stance_distribution_by_provider_pool": ("Content stance distribution", "这张图使用 prompt-anchor similarity 得到 content framing alignment proxy。它的价值是观察不同 provider 和 pool 中 source 文本是否更接近 left/right/neutral prompt framing，而不是给 publisher 贴政治标签。对研究问题来说，如果 prompt framing 改变后 cited source stance 也系统移动，就说明 retrieval/citation 可能参与了 framing amplification。对 law/copyright 专家，这更多是内容治理和研究设计问题，而非版权结论。限制必须写清：stance proxy 不是 ideology_marker，不是 outlet ideology，不应回写 domain registry；它需要人工样本或 LLM-as-judge 校准 false positive/false negative。"),
    "extended.claim_support_rate_by_provider": ("Claim support rate", "这张图把 answer 拆成 claim-level proxy，估计每个 claim 是否被 cited source、仅 searched source 或弱/无支撑覆盖。当前 citation precision proxy 最高组合为 {best_claim}。它是本报告最接近 faithfulness 的图，因为它不再只看整篇 answer 与 source 的平均相似度，而是检查具体陈述是否能在来源中找到 evidence sentence。对专家来说，searched-only support 特别有价值：它提示检索池里可能有支撑材料，但最终 citation 没有呈现。限制是 claim splitting 和 support 都是 deterministic proxy，不是人工事实核验；contradiction 也只是弱 lexical signal。"),
    "extended.citation_precision_vs_searched_recall": ("Citation precision vs searched recall", "这张散点图把 retriever-side available support 与 generator-side visible citation support 分开。横轴高、纵轴低的 provider/repeat 表示检索池里有可支撑答案的材料，但可见 citation 没有充分利用；横纵都高则说明候选和引用都较强。学术价值在于它能把 retrieval failure 与 citation failure 区分开，而不是把所有 grounding 问题混成一个分数。对 copyright/law 专家，右下区域很值得抽样，因为未引用但高支撑的 source 可能涉及归因、可见性或内容使用争议。限制是 Gemini cited_only caveat 会影响横轴解释，不能与 full-pool provider 完全等价比较。"),
    "extended.searched_rank_vs_citation_probability": ("Searched rank vs citation probability", "这张图检验 searched rank 是否影响最终被 cited 的概率。如果高 rank source 更容易被引用，说明 provider citation funnel 与 retrieval ranking 强相关；如果曲线较平，说明 citation 可能受 source category、页面可读性、answer composition 或 provider UI 影响。它的学术价值是把“检索排序”纳入 source influence proxy，而不是只看 source 是否出现。对专家而言，高 rank 但未 cited 的高相关来源是 missed candidate 的重点；低 rank 却被 cited 的来源则可能说明 citation 阶段有额外选择机制。限制是 rank 来自 provider 暴露数据，不一定等于模型内部实际阅读顺序。"),
    "extended.provider_relevance_gap_ci": ("Bootstrap relevance gap CI", "这张图用 bootstrap 置信区间估计 cited mean relevance 与 searched mean relevance 的差距，OpenAI 当前 gap 为 {openai_gap}。它把描述性趋势推进到稳健性层面：如果区间稳定高于零，说明 cited pool 更贴近 answer 的结论不太像抽样偶然。学术价值在于 provider 间比较可以报告 uncertainty，而不是只给均值。对 law/copyright 专家，这有助于判断哪些 provider 的 citation funnel 更强烈地筛选相关来源。限制是 bootstrap 基于现有样本重抽，不解决样本框偏差、provider visibility 差异或 claim-level truth 问题；Gemini 仍需 cited_only caveat。"),
    "extended.sensitivity_tornado": ("Relevance weight sensitivity", "这张图测试 dense/sparse/overlap 权重改变后 relevance 结论是否稳定，当前最大平均 shift 为 {sensitivity}。它的学术价值在于处理指标构造的任意性：如果主要 provider 排序或 cited-searched gap 在 dense-heavy、sparse-heavy、overlap-heavy 下都保持一致，结论更可信；如果某个发现只在一种权重下成立，应降级为 exploratory。对专家而言，敏感性分析能避免把一个人为加权分数包装成客观真值。限制是它只测试预设权重方案，不覆盖所有可能的 semantic similarity 或 entailment metric；正式论文中仍应报告权重选择理由。"),
    "extended.topic_framing_stance_shift": ("Topic/framing stance shift", "这张图比较 left/right/neutral prompt framing 下 cited sources 的平均 stance score。它能回答一个重要研究问题：prompt framing 是否会带动 source framing 的系统性移动。如果存在移动，说明 source selection 可能参与答案立场框架的形成，而不仅是答案措辞变化。对 law/copyright 专家，这个图的直接价值较弱，但对内容治理、source plurality 和实验设计很重要，因为同一 topic 不同 framing 可能看到不同 evidence universe。限制是 stance score 只是 anchor similarity，不能解释为 publisher ideology；应通过人工抽样或 LLM judge 校准 anchor proxy。"),
    "extended.source_category_pathway_funnel": ("Source category pathway funnel", "这张图展示 searched category 如何流向 cited category 或 not_cited，主要路径包括 {pathways}。它把 selection lift 进一步转成 funnel/pathway 视角，适合解释哪些 source 类型在 retrieval-to-citation 过程中被保留、替换或丢失。学术价值在于它把 provider citation behavior 具体化为 category transitions，而不是只给总体差异。对专家而言，not_cited 路径中的高权威或高相关类别值得抽样，因为它们可能说明 citation compression 或 attribution visibility 问题。限制是当前不是严格 Sankey，且 category 粒度较粗；后续可加入 domain/entity pathway 和 claim support edge。"),
    "extended.source_cooccurrence_network": ("Source co-occurrence network", "这张图显示 cited pool 中 source categories 的共同出现关系。它补充了数量多样性：即使 category 总数不少，如果 provider 总是组合相同几类来源，实际视角多样性仍可能有限。学术价值在于识别 source bundles，例如 government + mainstream-news、thinktank + opinion-magazine 或 local-civic + national-news 的稳定搭配。对 law/copyright 专家，共现网络可帮助设计分层抽样：不仅看单个 category，还看哪些组合共同支撑答案。限制是热力图只显示共现次数，不显示每条边的 claim support、文本相似度或权利状态；后续可以把 co-occurrence edge 加权为 importance 或 review risk。"),
}


def render_faithful_report(
    out_dir: Path,
    charts: list[ChartRef],
    *,
    source_label: str,
    embedding_recomputed: bool,
) -> None:
    stats = faithful_stats(out_dir)
    values = faithful_lookup(stats)
    charts_by_id = {chart.chart_id: chart for chart in charts}
    sections = [
        f"# Faithful/Diversity Integrated Analysis：{source_label} answer-source 支撑、多样性与 citation funnel 学术价值模拟",
        "",
        (
            "本报告在 package 生成过程中自动计算本周 embedding-derived Faithful/Diversity 指标。"
            if embedding_recomputed
            else "本报告复用现有 embedding-derived Faithful/Diversity 指标，不重新计算 dense embedding。"
        )
        + " 专家分析用于评估这些图表是否可供 law/copyright 专家判断研究价值；未来 dashboard 只展示指标计算和图表读法，不展示本报告中的长段判断。",
    ]
    for chart_id, (title, template) in FAITHFUL_ANALYSES.items():
        chart = charts_by_id.get(chart_id)
        if not chart:
            continue
        sections.append(analysis_section(title, rel_for_report(chart), template.format(**values)))
    (out_dir / "reports" / "faithful_diversity_integrated_analysis.md").write_text("\n".join(sections) + "\n", encoding="utf-8")


def render_metric_glossary(out_dir: Path) -> None:
    text = """# Dashboard Metric Glossary

本文件是未来 dashboard 使用的轻量说明，不包含本次专家式长文判断。

| metric/chart family | calculation | dashboard caveat |
| --- | --- | --- |
| source category share | category count / source pool count | actor/category label comes from domains.yaml and collaborator review status |
| cited vs searched category gap | cited category share - searched category share | selection association, not causal influence |
| Jaccard stability | intersection / union across repeat source sets | domain-level and URL-level answer different questions |
| category drift | total variation distance between repeat category distributions | stable category share can still hide domain/page turnover |
| fetch status | enrichment fetch outcome per URL | failed fetch weakens content-level conclusions |
| analysis text basis | source text used for similarity/overlap | title/url/domain fallback must be down-weighted |
| license/paywall/robots/TDM signals | machine-visible page/header/metadata cues | review proxy only, not legal conclusion |
| answer-source relevance | weighted dense/sparse/overlap score | text association, not factual entailment |
| source importance | relevance * citation rank weight * text-basis weight | observable importance proxy, not causal influence |
| semantic diversity | 1 - source-source redundancy score | depends on available source text |
| claim support | TF-IDF claim-to-evidence sentence support | not human fact checking |
| stance score | right-anchor similarity - left-anchor similarity | content framing proxy, not publisher ideology |
"""
    (out_dir / "dashboard_metric_glossary.md").write_text(text, encoding="utf-8")


def logical_repeats_for_spec(spec: BatchSpec) -> list[int]:
    manifest_path = OUTPUTS_DIR / "batches" / f"{spec.batch_name}.json"
    if not manifest_path.exists():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    repeat_count = _int(manifest.get("repeat"), 1)
    return list(range(spec.repeat_start, spec.repeat_start + repeat_count))


def build_manifest(
    out_dir: Path,
    source_charts: list[ChartRef],
    enrichment_charts: list[ChartRef],
    faithful_charts: list[ChartRef],
    pipeline_summary: dict[str, Any],
    faithful_input: Path,
    *,
    weekly_comparison_charts: list[ChartRef] | None = None,
    batch_specs: list[BatchSpec] | None = None,
    source_label: str = "0608/0609 四轮",
    embedding_recomputed: bool = False,
    embedding_model: str = "all-MiniLM-L6-v2",
    faithful_python: Path = Path(sys.executable),
    hash_embeddings: bool = False,
) -> dict[str, Any]:
    reports = [
        "reports/source_category_analysis.md",
        "reports/enrichment_results.md",
        "reports/faithful_diversity_integrated_analysis.md",
        "dashboard_metric_glossary.md",
    ]
    for report_path in sorted((out_dir / "reports").glob("*.md")):
        report_rel = _rel(report_path, out_dir)
        if report_rel not in reports:
            reports.append(report_rel)
    data_files = [
        _rel(path, out_dir)
        for path in sorted((out_dir / "data").rglob("*.csv"))
    ]
    review_paths = [out_dir / "unknown_domains_for_review.csv"]
    review_paths.extend(path for path in sorted(out_dir.glob("unknown_domains_*.csv")) if path.name != "unknown_domains_for_review.csv")
    review_inputs = [
        {
            "type": "review_input",
            "label": path.name,
            "relative_path": _rel(path, out_dir),
            "target_workflow": "collaborator labels domains, then import/update domains.yaml outside this simulation",
        }
        for path in review_paths
        if path.exists()
    ]
    charts = []
    for chart in [*source_charts, *enrichment_charts, *faithful_charts, *(weekly_comparison_charts or [])]:
        charts.append({
            "id": chart.chart_id,
            "title": chart.title,
            "section": chart.section,
            "relative_path": chart.relative_path,
            "csv_relative_path": chart.csv_relative_path,
        })
    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "output_dir": str(out_dir.resolve()),
        "source_data": {
            "label": source_label,
            "batches": "outputs/batches",
            "faithful_diversity_metrics": str(faithful_input),
            "embedding_recomputed": embedding_recomputed,
            "embedding_model": embedding_model,
            "embedding_python": str(faithful_python) if embedding_recomputed else "",
            "hash_embeddings": hash_embeddings,
        },
        "batch_scope": [
            {
                "batch_name": spec.batch_name,
                "repeat_start": spec.repeat_start,
                "enrichment_prefix": spec.enrichment_prefix,
                "logical_repeats": logical_repeats_for_spec(spec),
            }
            for spec in (batch_specs or default_batch_specs())
        ],
        "pipeline_summary": pipeline_summary,
        "reports": reports,
        "charts": charts,
        "data_files": data_files,
        "review_inputs": review_inputs,
        "counts": {
            "reports": len(reports),
            "charts": len(charts),
            "data_files": len(data_files),
            "review_inputs": len(review_inputs),
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def markdown_image_paths(report_path: Path) -> list[Path]:
    markdown = report_path.read_text(encoding="utf-8")
    return [(report_path.parent / match).resolve() for match in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", markdown)]


def validate_png_nonblank(paths: list[Path]) -> None:
    from matplotlib import image as mpimg

    for path in paths:
        arr = mpimg.imread(path)
        if float(arr.var()) <= 0:
            raise ValueError(f"Blank chart detected: {path}")


def validate_outputs(out_dir: Path, manifest: dict[str, Any]) -> None:
    for report in [
        out_dir / "reports" / "source_category_analysis.md",
        out_dir / "reports" / "enrichment_results.md",
        out_dir / "reports" / "faithful_diversity_integrated_analysis.md",
        out_dir / "dashboard_metric_glossary.md",
    ]:
        if not report.exists():
            raise FileNotFoundError(report)
    unknown = out_dir / "unknown_domains_for_review.csv"
    if len(read_csv_rows(unknown)) <= 0:
        raise ValueError("unknown_domains_for_review.csv is missing or empty")
    all_images: list[Path] = []
    for report in (out_dir / "reports").glob("*.md"):
        for image_path in markdown_image_paths(report):
            if not image_path.exists():
                raise FileNotFoundError(f"Missing image from {report}: {image_path}")
            all_images.append(image_path)
    validate_png_nonblank(sorted(set(all_images), key=str))
    if not manifest.get("review_inputs"):
        raise ValueError("manifest.json is missing unknown-domain review_input entries")
    logical_repeats = sorted(
        repeat
        for scope in manifest.get("batch_scope", [])
        for repeat in scope.get("logical_repeats", [])
    )
    if logical_repeats != [1, 2, 3, 4]:
        raise ValueError(f"Unexpected batch scope in manifest: {logical_repeats}")
    if "embedding_recomputed" not in manifest.get("source_data", {}):
        raise ValueError("Manifest must record embedding_recomputed")


def generate_simulation(
    out_dir: Path = DEFAULT_OUT,
    faithful_input: Path = DEFAULT_FAITHFUL_INPUT,
    *,
    force: bool = False,
    bootstrap_samples: int = 400,
    batch_specs: list[BatchSpec] | None = None,
    cost_profile: str = "official_week1_2026_06_09",
    source_label: str = "0608/0609 四轮",
    source_description: str = (
        "本报告使用 `outputs/2026-06-08` 的前三轮和 `outputs/2026-06-09` "
        "的第四轮重新生成 source/category 图表。"
    ),
    compute_faithful: bool = False,
    embedding_model: str = "all-MiniLM-L6-v2",
    faithful_python: Path = Path(sys.executable),
    hash_embeddings: bool = False,
    compare_previous: Path | None = None,
    previous_label: str = "previous",
    current_label: str | None = None,
) -> dict[str, Any]:
    batch_specs = batch_specs or default_batch_specs()
    prepare_out_dir(out_dir, force=force)
    with tempfile.TemporaryDirectory(prefix="academic-0906-") as temp:
        stage_dir = Path(temp) / "pipeline"
        pipeline_summary = run_pipeline_rebuild(stage_dir, batch_specs, cost_profile)
        source_charts = copy_source_category_outputs(stage_dir, out_dir)
        enrichment_charts = copy_enrichment_outputs(stage_dir, out_dir)
        faithful_charts = build_faithful_outputs(
            stage_dir,
            faithful_input,
            out_dir,
            bootstrap_samples,
            compute_faithful=compute_faithful,
            embedding_model=embedding_model,
            faithful_python=faithful_python,
            hash_embeddings=hash_embeddings,
        )
    render_source_category_report(
        out_dir,
        source_charts,
        source_label=source_label,
        source_description=source_description,
    )
    render_enrichment_report(out_dir, enrichment_charts, source_label=source_label)
    render_faithful_report(
        out_dir,
        faithful_charts,
        source_label=source_label,
        embedding_recomputed=compute_faithful,
    )
    render_metric_glossary(out_dir)
    weekly_comparison_charts: list[ChartRef] = []
    if compare_previous:
        weekly_comparison_charts = build_weekly_comparison_outputs(
            out_dir,
            compare_previous,
            previous_label=previous_label,
            current_label=current_label or source_label,
        )
    manifest = build_manifest(
        out_dir,
        source_charts,
        enrichment_charts,
        faithful_charts,
        pipeline_summary,
        faithful_input,
        weekly_comparison_charts=weekly_comparison_charts,
        batch_specs=batch_specs,
        source_label=source_label,
        embedding_recomputed=compute_faithful,
        embedding_model=embedding_model,
        faithful_python=faithful_python,
        hash_embeddings=hash_embeddings,
    )
    validate_outputs(out_dir, manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifest = generate_simulation(
        out_dir=args.out,
        faithful_input=args.faithful_input,
        force=args.force,
        bootstrap_samples=args.bootstrap_samples,
        batch_specs=parse_batch_specs(args.batch),
        cost_profile=args.cost_profile,
        source_label=args.source_label,
        source_description=args.source_description,
        compute_faithful=args.compute_faithful,
        embedding_model=args.embedding_model,
        faithful_python=args.faithful_python,
        hash_embeddings=args.hash_embeddings,
        compare_previous=args.compare_previous,
        previous_label=args.previous_label,
        current_label=args.current_label,
    )
    print(json.dumps({
        "output_dir": manifest["output_dir"],
        "reports": manifest["counts"]["reports"],
        "charts": manifest["counts"]["charts"],
        "data_files": manifest["counts"]["data_files"],
        "review_inputs": manifest["counts"]["review_inputs"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
