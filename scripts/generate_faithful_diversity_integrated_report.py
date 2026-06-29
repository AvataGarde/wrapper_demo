#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.compute_faithful_diversity import DEFAULT_CITED, DEFAULT_SEARCHED
from scripts.generate_faithful_diversity_analysis_report import (
    DEFAULT_INPUT_DIR,
    DEFAULT_REPORT_NAME,
    extract_markdown_image_paths,
    generate_analysis_report,
)
from scripts.generate_faithful_diversity_extended_audit import (
    BOOTSTRAP_SAMPLES,
    BOOTSTRAP_SEED,
    generate_extended_audit,
)

DEFAULT_INTEGRATED_REPORT_NAME = "faithful_diversity_integrated_analysis.md"
DEFAULT_MANIFEST_NAME = "faithful_diversity_artifact_manifest.json"

ANALYSIS_CHARTS = {
    "relevance_by_provider_pool_repeat.png": {
        "id": "analysis.relevance_by_provider_pool_repeat",
        "section": "answer_source_relevance",
        "title": "Answer-source relevance by provider, pool, and repeat",
        "kind": "line",
    },
    "importance_by_provider_pool_repeat.png": {
        "id": "analysis.importance_by_provider_pool_repeat",
        "section": "answer_source_relevance",
        "title": "Source importance by provider, pool, and repeat",
        "kind": "line",
    },
    "answer_sentence_coverage_by_provider_repeat.png": {
        "id": "analysis.answer_sentence_coverage_by_provider_repeat",
        "section": "answer_sentence_coverage",
        "title": "Answer sentence coverage by provider and repeat",
        "kind": "bar",
    },
    "selection_lift_top_categories_by_repeat.png": {
        "id": "analysis.selection_lift_top_categories_by_repeat",
        "section": "citation_funnel",
        "title": "Cited-vs-searched category selection lift by repeat",
        "kind": "bar",
    },
    "semantic_diversity_by_provider_pool_repeat.png": {
        "id": "analysis.semantic_diversity_by_provider_pool_repeat",
        "section": "source_pool_diversity",
        "title": "Semantic diversity by provider, pool, and repeat",
        "kind": "line",
    },
    "redundancy_by_provider_pool_repeat.png": {
        "id": "analysis.redundancy_by_provider_pool_repeat",
        "section": "source_pool_diversity",
        "title": "Redundancy by provider, pool, and repeat",
        "kind": "line",
    },
    "effective_domains_by_provider_pool_repeat.png": {
        "id": "analysis.effective_domains_by_provider_pool_repeat",
        "section": "source_pool_diversity",
        "title": "Effective domains by provider, pool, and repeat",
        "kind": "line",
    },
    "source_pool_breadth_by_provider_pool_repeat.png": {
        "id": "analysis.source_pool_breadth_by_provider_pool_repeat",
        "section": "source_pool_diversity",
        "title": "Source count, unique domains, and effective domains",
        "kind": "bar",
    },
    "content_stance_distribution_by_provider_pool.png": {
        "id": "analysis.content_stance_distribution_by_provider_pool",
        "section": "content_framing_proxy",
        "title": "Content stance distribution by provider and pool",
        "kind": "bar",
    },
}

EXTENDED_CHARTS = {
    "claim_support_rate_by_provider.png": {
        "id": "extended.claim_support_rate_by_provider",
        "section": "claim_level_faithfulness",
        "title": "Claim support rate by provider",
        "kind": "stacked_bar",
    },
    "citation_precision_vs_searched_recall.png": {
        "id": "extended.citation_precision_vs_searched_recall",
        "section": "claim_level_faithfulness",
        "title": "Citation precision proxy vs searched recall proxy",
        "kind": "scatter",
    },
    "searched_rank_vs_citation_probability.png": {
        "id": "extended.searched_rank_vs_citation_probability",
        "section": "retrieval_to_citation_funnel",
        "title": "Searched rank vs citation probability",
        "kind": "line",
    },
    "provider_relevance_gap_ci.png": {
        "id": "extended.provider_relevance_gap_ci",
        "section": "robustness",
        "title": "Provider cited-vs-searched relevance gap with bootstrap CI",
        "kind": "bar_error",
    },
    "sensitivity_tornado.png": {
        "id": "extended.sensitivity_tornado",
        "section": "robustness",
        "title": "Relevance weight sensitivity tornado",
        "kind": "barh",
    },
    "topic_framing_stance_shift.png": {
        "id": "extended.topic_framing_stance_shift",
        "section": "content_framing_proxy",
        "title": "Topic/framing stance shift proxy",
        "kind": "bar",
    },
    "source_category_pathway_funnel.png": {
        "id": "extended.source_category_pathway_funnel",
        "section": "retrieval_to_citation_funnel",
        "title": "Source category pathway funnel",
        "kind": "barh",
    },
    "source_cooccurrence_network.png": {
        "id": "extended.source_cooccurrence_network",
        "section": "diversity_beyond_counts",
        "title": "Source category co-occurrence network proxy",
        "kind": "heatmap",
    },
}

CORE_TABLES = [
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


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate the integrated Faithful/Diversity report and artifact manifest."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--cited", type=Path, default=DEFAULT_CITED)
    parser.add_argument("--searched", type=Path, default=DEFAULT_SEARCHED)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--bootstrap-samples", type=int, default=BOOTSTRAP_SAMPLES)
    parser.add_argument("--seed", type=int, default=BOOTSTRAP_SEED)
    parser.add_argument(
        "--skip-extended",
        action="store_true",
        help="Only regenerate the original deep relevance/diversity report before integration.",
    )
    return parser.parse_args(argv)


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _artifact_endpoint(rel_path: str) -> str:
    return f"/api/faithful-diversity/artifacts/{rel_path}"


def _strip_h1(markdown: str) -> str:
    return re.sub(r"\A# .+?\n+", "", markdown, count=1)


def _read_report(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _missing_markdown_image_paths(report_path: Path) -> list[Path]:
    markdown = report_path.read_text(encoding="utf-8")
    missing: list[Path] = []
    for ref in extract_markdown_image_paths(markdown):
        path = (report_path.parent / ref).resolve()
        if not path.exists():
            missing.append(path)
    return missing


def _chart_catalog(path: Path) -> dict[str, str]:
    if path.parent.name == "analysis":
        return ANALYSIS_CHARTS.get(path.name, {})
    if path.parent.name == "extended":
        return EXTENDED_CHARTS.get(path.name, {})
    return {}


def _chart_entry(path: Path, root: Path) -> dict[str, Any]:
    rel_path = _rel(path, root)
    catalog = _chart_catalog(path)
    chart_id = catalog.get("id") or f"{path.parent.name}.{path.stem}"
    return {
        "id": chart_id,
        "title": catalog.get("title") or path.stem.replace("_", " ").title(),
        "section": catalog.get("section") or path.parent.name,
        "kind": catalog.get("kind") or "chart",
        "relative_path": rel_path,
        "artifact_url": _artifact_endpoint(rel_path),
        "filename": path.name,
    }


def _file_entry(path: Path, root: Path, artifact_type: str, label: str | None = None) -> dict[str, Any]:
    rel_path = _rel(path, root)
    return {
        "label": label or path.name,
        "type": artifact_type,
        "relative_path": rel_path,
        "artifact_url": _artifact_endpoint(rel_path),
        "filename": path.name,
    }


def _write_integrated_markdown(
    report_path: Path,
    analysis_report: Path,
    extended_report: Path | None,
    manifest_path: Path,
    input_dir: Path,
) -> None:
    analysis_body = _strip_h1(_read_report(analysis_report))
    extended_body = _strip_h1(_read_report(extended_report)) if extended_report and extended_report.exists() else ""
    manifest_ref = os.path.relpath(manifest_path, report_path.parent).replace("\\", "/")
    analysis_ref = os.path.relpath(analysis_report, report_path.parent).replace("\\", "/")
    extended_ref = (
        os.path.relpath(extended_report, report_path.parent).replace("\\", "/")
        if extended_report and extended_report.exists()
        else ""
    )
    summary_path = input_dir / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    source_occurrences = summary.get("source_occurrences", "unknown")
    roles = summary.get("source_occurrences_by_role", {})
    markdown = "\n".join([
        "# Faithful/Diversity 相关性、多样性与 Claim-Level 审计整合报告",
        "",
        "## 报告定位",
        "",
        "这份报告把原来的 Faithful/Diversity 相关性与多样性深度分析，以及新补充的 claim/source/pool 三层扩展审计合并为同一个研究交付物。前半部分回答 answer 与 cited/searched source 的整体相关性、选择差异和 pool diversity；后半部分进一步下钻到 claim-level support、retrieval-to-citation funnel、bootstrap/sensitivity、category pathway 与 co-occurrence。",
        "",
        "本报告仍是可复现的非 LLM proxy analysis。`importance` / `influence` 只表示 observable relevance、support 与 selection association，不表示因果影响；stance 只表示 content framing alignment proxy，不表示 publisher ideology。",
        "",
        "## 自动化与调用入口",
        "",
        f"- Artifact manifest: [{manifest_path.name}]({manifest_ref})",
        f"- 原 deep report: [{analysis_report.name}]({analysis_ref})",
        f"- 扩展 audit report: [{extended_report.name}]({extended_ref})" if extended_ref else "- 扩展 audit report: 本次未生成",
        "- HTTP 生成端口脚本：`scripts/serve_faithful_diversity_api.py`",
        "- 默认服务地址：`http://127.0.0.1:8765`",
        "- 生成/刷新端点：`POST /api/faithful-diversity/generate`",
        "- manifest 端点：`GET /api/faithful-diversity/manifest`",
        "- chart/file 端点：`GET /api/faithful-diversity/artifacts/<relative_path>` 或 `GET /api/faithful-diversity/charts/<chart_id>`",
        "",
        f"当前输入目录：`{input_dir}`。source occurrences: `{source_occurrences}`; searched: `{roles.get('searched', 'unknown')}`; cited: `{roles.get('cited', 'unknown')}`。",
        "",
        "## Part I. Answer-Source Relevance 与 Source Pool Diversity",
        "",
        analysis_body,
        "",
        "## Part II. Claim-Level / Funnel / Robustness 扩展审计",
        "",
        extended_body or "本次运行未生成扩展审计。若要生成，请提供 cited/searched enrichment JSONL，并不要使用 `--skip-extended`。",
        "",
    ])
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(markdown, encoding="utf-8")
    missing = _missing_markdown_image_paths(report_path)
    if missing:
        raise FileNotFoundError("Missing integrated report images: " + ", ".join(str(path) for path in missing))


def build_artifact_manifest(
    *,
    input_dir: Path,
    integrated_report: Path,
    analysis_result: dict[str, Any],
    extended_summary: dict[str, Any] | None,
    manifest_path: Path,
) -> dict[str, Any]:
    root = input_dir.resolve()
    analysis_report = Path(analysis_result["report_path"]).resolve()
    extended_report = Path(extended_summary["report"]).resolve() if extended_summary and extended_summary.get("report") else None
    chart_paths = [Path(path).resolve() for path in analysis_result.get("charts", [])]
    if extended_summary:
        chart_paths.extend(Path(path).resolve() for path in extended_summary.get("charts", []))
    chart_entries = [_chart_entry(path, root) for path in chart_paths if path.exists()]

    report_paths = [
        root / "faithful_diversity_report.md",
        analysis_report,
        integrated_report.resolve(),
    ]
    if extended_report:
        report_paths.insert(2, extended_report)
    reports = [
        _file_entry(path, root, "markdown_report", label=path.stem)
        for path in report_paths
        if path.exists() and path.resolve().is_relative_to(root)
    ]

    tables = [
        _file_entry(path, root, "csv_table")
        for name in CORE_TABLES
        for path in [root / name]
        if path.exists()
    ]
    data_dir = Path(analysis_result.get("data_dir") or root / "data" / "analysis")
    if data_dir.exists():
        tables.extend(
            _file_entry(path, root, "derived_csv_table")
            for path in sorted(data_dir.glob("*.csv"))
            if path.exists()
        )

    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "metrics_dir": str(root),
        "integrated_report": _rel(integrated_report.resolve(), root),
        "api": {
            "base_path": "/api/faithful-diversity",
            "health": "/health",
            "generate": "/api/faithful-diversity/generate",
            "manifest": "/api/faithful-diversity/manifest",
            "artifact_pattern": "/api/faithful-diversity/artifacts/<relative_path>",
            "chart_pattern": "/api/faithful-diversity/charts/<chart_id>",
        },
        "reports": reports,
        "charts": chart_entries,
        "tables": tables,
        "summary_files": [
            _file_entry(path, root, "json_summary")
            for path in [root / "summary.json", root / "extended_audit_summary.json"]
            if path.exists()
        ],
        "generation": {
            "analysis_report_script": "scripts/generate_faithful_diversity_analysis_report.py",
            "extended_audit_script": "scripts/generate_faithful_diversity_extended_audit.py",
            "integrated_report_script": "scripts/generate_faithful_diversity_integrated_report.py",
            "source_policy": "reports/charts/manifest are regenerated from CSVs and enrichment JSONL; dense embeddings are not recomputed here.",
        },
        "counts": {
            "charts": len(chart_entries),
            "reports": len(reports),
            "tables": len(tables),
        },
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def generate_integrated_report(
    *,
    input_dir: Path = DEFAULT_INPUT_DIR,
    cited_path: Path = DEFAULT_CITED,
    searched_path: Path = DEFAULT_SEARCHED,
    report_path: Path | None = None,
    manifest_path: Path | None = None,
    bootstrap_samples: int = BOOTSTRAP_SAMPLES,
    seed: int = BOOTSTRAP_SEED,
    skip_extended: bool = False,
) -> dict[str, Any]:
    input_dir = input_dir.resolve()
    report_path = report_path or input_dir / "reports" / DEFAULT_INTEGRATED_REPORT_NAME
    manifest_path = manifest_path or input_dir / DEFAULT_MANIFEST_NAME
    analysis_result = generate_analysis_report(
        input_dir=input_dir,
        report_path=input_dir / "reports" / DEFAULT_REPORT_NAME,
        charts_dir=input_dir / "charts" / "analysis",
        data_dir=input_dir / "data" / "analysis",
    )
    extended_summary: dict[str, Any] | None = None
    if not skip_extended:
        if not cited_path.exists() or not searched_path.exists():
            raise FileNotFoundError(
                "Extended audit requires both cited and searched enrichment JSONL: "
                f"{cited_path} / {searched_path}"
            )
        extended_summary = generate_extended_audit(
            metrics_dir=input_dir,
            cited_path=cited_path,
            searched_path=searched_path,
            charts_dir=input_dir / "charts" / "extended",
            report_path=input_dir / "reports" / "faithful_diversity_extended_audit.md",
            bootstrap_samples=bootstrap_samples,
            seed=seed,
        )
    extended_report = Path(extended_summary["report"]) if extended_summary else None
    _write_integrated_markdown(
        report_path=report_path,
        analysis_report=Path(analysis_result["report_path"]),
        extended_report=extended_report,
        manifest_path=manifest_path,
        input_dir=input_dir,
    )
    manifest = build_artifact_manifest(
        input_dir=input_dir,
        integrated_report=report_path,
        analysis_result=analysis_result,
        extended_summary=extended_summary,
        manifest_path=manifest_path,
    )
    return {
        "input_dir": str(input_dir),
        "report": str(report_path),
        "manifest": str(manifest_path),
        "analysis_report": str(analysis_result["report_path"]),
        "extended_report": str(extended_report) if extended_report else None,
        "charts": manifest["charts"],
        "counts": manifest["counts"],
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = generate_integrated_report(
        input_dir=args.input,
        cited_path=args.cited,
        searched_path=args.searched,
        report_path=args.report,
        manifest_path=args.manifest,
        bootstrap_samples=args.bootstrap_samples,
        seed=args.seed,
        skip_extended=args.skip_extended,
    )
    print(f"Integrated report written to {result['report']}")
    print(f"Artifact manifest written to {result['manifest']}")
    print(f"Charts available: {result['counts']['charts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
