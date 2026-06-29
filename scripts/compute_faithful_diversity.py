#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.analysis.embeddings import DEFAULT_EMBEDDING_MODEL, Embedder
from src.analysis.faithful_diversity import (
    FaithfulDiversityResult,
    compute_faithful_diversity,
    embedding_texts_for_inputs,
    load_enrichment_inputs,
    normalize_records,
    prompt_lookup,
    summary_json,
)
from src.analysis.embedding_cache import (
    load_text_embedding_cache,
    upsert_text_embedding_cache,
    vector_to_pgvector,
)
from src.db import get_conn, init_db, is_database_configured
from src.storage import OUTPUTS_DIR

DEFAULT_SCOPE = "9_6_2026_report"
DEFAULT_SOURCE_DIR = OUTPUTS_DIR / DEFAULT_SCOPE / "source_and_enrichment"
DEFAULT_CITED = DEFAULT_SOURCE_DIR / "merged_enrichment_cited.jsonl"
DEFAULT_SEARCHED = DEFAULT_SOURCE_DIR / "merged_enrichment_searched.jsonl"
DEFAULT_OUT = OUTPUTS_DIR / f"faithful_diversity_{DEFAULT_SCOPE}"
SENTENCE_COVERAGE_THRESHOLD = 0.12


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compute faithful answer-source relevance and source diversity metrics."
    )
    parser.add_argument("--cited", type=Path, default=DEFAULT_CITED)
    parser.add_argument("--searched", type=Path, default=DEFAULT_SEARCHED)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--db", action="store_true")
    parser.add_argument(
        "--embedding-cache-db",
        action="store_true",
        help="Read/write text embeddings from PostgreSQL embedding_cache without writing metric tables.",
    )
    parser.add_argument(
        "--db-connect-timeout",
        type=int,
        default=10,
        help="PostgreSQL connection timeout in seconds for --db and --embedding-cache-db.",
    )
    parser.add_argument("--embedding-model", default=DEFAULT_EMBEDDING_MODEL)
    parser.add_argument(
        "--hash-embeddings",
        action="store_true",
        help="Use deterministic hash embeddings instead of loading sentence-transformers.",
    )
    return parser.parse_args(argv)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(result: FaithfulDiversityResult, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    summaries = build_report_summaries(result)
    write_csv(out_dir / "source_relevance_metrics.csv", result.source_relevance_rows)
    write_csv(out_dir / "answer_sentence_source_map.csv", result.answer_sentence_rows)
    write_csv(out_dir / "source_source_similarity_summary.csv", result.source_source_similarity_rows)
    write_csv(out_dir / "source_pool_diversity.csv", result.source_pool_diversity_rows)
    write_csv(out_dir / "cited_vs_searched_selection.csv", result.cited_vs_searched_rows)
    write_csv(out_dir / "content_stance_metrics.csv", result.content_stance_rows)
    write_csv(out_dir / "faithfulness_provider_summary.csv", summaries["provider_rows"])
    write_csv(out_dir / "source_category_importance.csv", summaries["category_rows"])
    write_csv(out_dir / "legal_signal_importance.csv", summaries["legal_rows"])
    write_csv(out_dir / "answer_coverage_summary.csv", summaries["coverage_rows"])
    write_csv(out_dir / "category_selection_lift.csv", summaries["selection_category_rows"])
    chart_paths = write_charts(out_dir / "charts", summaries)
    result.summary["report_tables"] = {key: len(value) for key, value in summaries.items()}
    result.summary["charts"] = [str(path.relative_to(out_dir)) for path in chart_paths]
    (out_dir / "summary.json").write_text(summary_json(result.summary), encoding="utf-8")
    (out_dir / "faithful_diversity_report.md").write_text(
        render_detailed_report(result.summary, summaries, chart_paths, out_dir),
        encoding="utf-8",
    )


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def _mean(values: list[float]) -> float:
    return round(mean(values), 6) if values else 0.0


def _median(values: list[float]) -> float:
    return round(median(values), 6) if values else 0.0


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def build_report_summaries(result: FaithfulDiversityResult) -> dict[str, list[dict[str, Any]]]:
    provider_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    category_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    legal_groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in result.source_relevance_rows:
        provider_groups[(row.get("provider") or "unknown", row.get("source_role") or "unknown")].append(row)
        category_groups[(row.get("source_role") or "unknown", row.get("category") or "other")].append(row)
        legal_groups[(
            row.get("source_role") or "unknown",
            row.get("provider") or "unknown",
            row.get("review_risk_level") or "unknown",
            row.get("license_status") or "unknown",
        )].append(row)

    provider_rows = []
    for (provider, source_role), rows in sorted(provider_groups.items()):
        relevance = [_float(row.get("answer_source_relevance_score")) for row in rows]
        importance = [_float(row.get("source_importance_score")) for row in rows]
        support = Counter(row.get("source_support_label") for row in rows)
        strong_or_moderate = support.get("strong_support_proxy", 0) + support.get("moderate_support_proxy", 0)
        content_rows = [row for row in rows if str(row.get("content_available_for_analysis")).lower() == "true"]
        high_medium = [row for row in rows if row.get("review_risk_level") in {"high", "medium"}]
        provider_rows.append({
            "provider": provider,
            "source_role": source_role,
            "source_occurrences": len(rows),
            "mean_relevance": _mean(relevance),
            "median_relevance": _median(relevance),
            "mean_importance": _mean(importance),
            "median_importance": _median(importance),
            "strong_or_moderate_support_share": round(strong_or_moderate / len(rows), 6) if rows else 0.0,
            "content_available_share": round(len(content_rows) / len(rows), 6) if rows else 0.0,
            "high_medium_review_share": round(len(high_medium) / len(rows), 6) if rows else 0.0,
            "risk_weighted_importance": round(sum(_float(row.get("source_importance_score")) for row in high_medium), 6),
        })

    category_rows = []
    for (source_role, category), rows in sorted(category_groups.items()):
        importance = [_float(row.get("source_importance_score")) for row in rows]
        relevance = [_float(row.get("answer_source_relevance_score")) for row in rows]
        category_rows.append({
            "source_role": source_role,
            "category": category,
            "source_occurrences": len(rows),
            "mean_relevance": _mean(relevance),
            "mean_importance": _mean(importance),
            "total_importance": round(sum(importance), 6),
            "strong_or_moderate_support": sum(
                row.get("source_support_label") in {"strong_support_proxy", "moderate_support_proxy"}
                for row in rows
            ),
            "high_medium_review": sum(row.get("review_risk_level") in {"high", "medium"} for row in rows),
        })
    category_rows.sort(key=lambda row: (-row["total_importance"], row["source_role"], row["category"]))

    legal_rows = []
    for (source_role, provider, review_risk_level, license_status), rows in sorted(legal_groups.items()):
        importance = [_float(row.get("source_importance_score")) for row in rows]
        legal_rows.append({
            "source_role": source_role,
            "provider": provider,
            "review_risk_level": review_risk_level,
            "license_status": license_status,
            "source_occurrences": len(rows),
            "mean_importance": _mean(importance),
            "total_importance": round(sum(importance), 6),
        })
    legal_rows.sort(key=lambda row: (-row["total_importance"], row["source_role"], row["provider"]))

    coverage_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in result.answer_sentence_rows:
        coverage_groups[row.get("provider") or "unknown"].append(row)
    coverage_rows = []
    for provider, rows in sorted(coverage_groups.items()):
        scores = [_float(row.get("sentence_source_sparse_similarity")) for row in rows]
        covered = [score for score in scores if score >= SENTENCE_COVERAGE_THRESHOLD]
        coverage_rows.append({
            "provider": provider,
            "answer_sentences": len(rows),
            "covered_sentence_share": round(len(covered) / len(rows), 6) if rows else 0.0,
            "mean_sentence_source_similarity": _mean(scores),
            "median_sentence_source_similarity": _median(scores),
        })

    stance_counter: Counter[tuple[str, str]] = Counter()
    for row in result.content_stance_rows:
        if row.get("entity_type") == "source":
            stance_counter[(row.get("source_role") or "unknown", row.get("stance_label") or "unknown")] += 1
    stance_rows = [
        {"source_role": source_role, "stance_label": stance_label, "count": count}
        for (source_role, stance_label), count in sorted(stance_counter.items())
    ]
    category_role_counts: dict[str, Counter[str]] = defaultdict(Counter)
    role_totals: Counter[str] = Counter()
    for row in result.source_relevance_rows:
        category = row.get("category") or "other"
        role = row.get("source_role") or "unknown"
        category_role_counts[category][role] += 1
        role_totals[role] += 1
    selection_category_rows = []
    for category, counts in sorted(category_role_counts.items()):
        searched_count = counts.get("searched", 0)
        cited_count = counts.get("cited", 0)
        searched_share = searched_count / role_totals["searched"] if role_totals["searched"] else 0.0
        cited_share = cited_count / role_totals["cited"] if role_totals["cited"] else 0.0
        selection_category_rows.append({
            "category": category,
            "searched_count": searched_count,
            "cited_count": cited_count,
            "searched_share": round(searched_share, 6),
            "cited_share": round(cited_share, 6),
            "selection_lift": round(cited_share / searched_share, 6) if searched_share else 0.0,
        })
    selection_category_rows.sort(key=lambda row: (-row["selection_lift"], -row["cited_count"], row["category"]))

    return {
        "provider_rows": provider_rows,
        "category_rows": category_rows,
        "legal_rows": legal_rows,
        "coverage_rows": coverage_rows,
        "pool_rows": list(result.source_pool_diversity_rows),
        "stance_rows": stance_rows,
        "selection_category_rows": selection_category_rows,
    }


def _setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.labelsize": 9,
        "figure.dpi": 140,
    })
    return plt


def _barh(path: Path, labels: list[str], values: list[float], title: str, xlabel: str) -> Path | None:
    if not labels:
        return None
    plt = _setup_matplotlib()
    fig, ax = plt.subplots(figsize=(8.5, max(3.2, 0.4 * len(labels) + 1.2)))
    positions = list(range(len(labels)))
    ax.barh(positions, values, color="#3b6ea8")
    ax.set_yticks(positions, labels)
    ax.invert_yaxis()
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def write_charts(charts_dir: Path, summaries: dict[str, list[dict[str, Any]]]) -> list[Path]:
    charts: list[Path] = []
    chart = _barh(
        charts_dir / "provider_relevance_by_pool.png",
        [f"{row['provider']} {row['source_role']}" for row in summaries["provider_rows"]],
        [_float(row["mean_relevance"]) for row in summaries["provider_rows"]],
        "Mean answer-source relevance by provider and pool",
        "mean relevance score",
    )
    if chart:
        charts.append(chart)

    chart = _barh(
        charts_dir / "answer_sentence_coverage_by_provider.png",
        [row["provider"] for row in summaries["coverage_rows"]],
        [_float(row["covered_sentence_share"]) for row in summaries["coverage_rows"]],
        "Answer sentence coverage proxy by provider",
        "share of answer sentences with cited-source match",
    )
    if chart:
        charts.append(chart)

    pool_summary: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in summaries["pool_rows"]:
        pool_summary[(row.get("provider") or "unknown", row.get("source_role") or "unknown")].append(
            _float(row.get("semantic_diversity_score"))
        )
    pool_rows = [
        {"label": f"{provider} {source_role}", "value": _mean(values)}
        for (provider, source_role), values in sorted(pool_summary.items())
    ]
    chart = _barh(
        charts_dir / "semantic_diversity_by_provider_pool.png",
        [row["label"] for row in pool_rows],
        [row["value"] for row in pool_rows],
        "Mean semantic diversity by provider and pool",
        "1 - redundancy score",
    )
    if chart:
        charts.append(chart)

    top_categories = summaries["category_rows"][:15]
    chart = _barh(
        charts_dir / "top_category_total_importance.png",
        [f"{row['source_role']} {row['category']}" for row in top_categories],
        [_float(row["total_importance"]) for row in top_categories],
        "Top source categories by total importance",
        "sum source importance score",
    )
    if chart:
        charts.append(chart)

    legal_rows = [row for row in summaries["legal_rows"] if row["review_risk_level"] in {"high", "medium"}][:15]
    chart = _barh(
        charts_dir / "legal_review_importance_by_provider.png",
        [f"{row['provider']} {row['source_role']} {row['review_risk_level']} {row['license_status']}" for row in legal_rows],
        [_float(row["total_importance"]) for row in legal_rows],
        "High/medium review-risk importance mass",
        "sum source importance score",
    )
    if chart:
        charts.append(chart)

    selected_categories = [
        row for row in summaries["selection_category_rows"]
        if _float(row["cited_count"]) >= 10
    ][:15]
    chart = _barh(
        charts_dir / "cited_selection_lift_by_category.png",
        [row["category"] for row in selected_categories],
        [_float(row["selection_lift"]) for row in selected_categories],
        "Cited-vs-searched category selection lift",
        "cited share / searched share",
    )
    if chart:
        charts.append(chart)

    chart = _barh(
        charts_dir / "content_stance_distribution.png",
        [f"{row['source_role']} {row['stance_label']}" for row in summaries["stance_rows"]],
        [_float(row["count"]) for row in summaries["stance_rows"]],
        "Content framing alignment proxy distribution",
        "source occurrences",
    )
    if chart:
        charts.append(chart)
    return charts


def _chart_ref(path: Path, out_dir: Path) -> str:
    return str(path.relative_to(out_dir)).replace("\\", "/")


def render_detailed_report(
    summary: dict[str, Any],
    summaries: dict[str, list[dict[str, Any]]],
    chart_paths: list[Path],
    out_dir: Path,
) -> str:
    chart_lookup = {path.name: _chart_ref(path, out_dir) for path in chart_paths}
    provider_rows = summaries["provider_rows"]
    coverage_rows = summaries["coverage_rows"]
    top_provider = max(provider_rows, key=lambda row: _float(row["mean_relevance"]), default=None)
    low_provider = min(provider_rows, key=lambda row: _float(row["mean_relevance"]), default=None)
    best_coverage = max(coverage_rows, key=lambda row: _float(row["covered_sentence_share"]), default=None)
    top_categories = summaries["category_rows"][:5]
    legal_top = [row for row in summaries["legal_rows"] if row["review_risk_level"] in {"high", "medium"}][:5]
    selection_top = [
        row for row in summaries["selection_category_rows"]
        if _float(row["cited_count"]) >= 10
    ][:5]
    role_counts = summary.get("source_occurrences_by_role") or {}
    lines = [
        "# Faithful / Diversity Report",
        "",
        "## Method Baseline",
        "",
        "This layer is a reproducible proxy analysis, not an LLM-as-judge result. It is aligned with source-attribution work such as AIS, citation evaluation work such as ALCE/CiteEval, RAG evaluation concepts such as context utilization/precision, and media-plurality work that treats source exposure and concentration as measurable outputs.",
        "",
        "References: [AIS](https://aclanthology.org/2023.cl-4.2/), [ALCE](https://ar5iv.labs.arxiv.org/html/2305.14627), [CiteEval](https://arxiv.org/html/2506.01829v1), [RAGAS context utilization/precision](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/), [Ofcom news diversity discussion paper](https://www.ofcom.org.uk/siteassets/resources/documents/research-and-data/economic-discussion-papers-/measuring-the-diversity-of-news-content-online-economics-discussion-paper.pdf?v=390802).",
        "",
        "## Coverage",
        "",
        f"- Source occurrences analysed: `{summary.get('source_occurrences', 0)}`",
        f"- Runs with analysable text: `{summary.get('runs', 0)}`",
        f"- Searched occurrences: `{role_counts.get('searched', 0)}`",
        f"- Cited occurrences: `{role_counts.get('cited', 0)}`",
        f"- Mean answer-source relevance score: `{summary.get('mean_answer_source_relevance_score', 0)}`",
        "",
        "## Answer-Source Relevance",
        "",
    ]
    if "provider_relevance_by_pool.png" in chart_lookup:
        lines += [f"![Provider relevance]({chart_lookup['provider_relevance_by_pool.png']})", ""]
    if top_provider and low_provider:
        lines += [
            f"Highest mean relevance is `{top_provider['provider']} / {top_provider['source_role']}` at `{top_provider['mean_relevance']}`; lowest is `{low_provider['provider']} / {low_provider['source_role']}` at `{low_provider['mean_relevance']}`. Read this as observable textual support, not causal proof of source influence.",
            "",
        ]
    if "answer_sentence_coverage_by_provider.png" in chart_lookup:
        lines += [f"![Answer sentence coverage]({chart_lookup['answer_sentence_coverage_by_provider.png']})", ""]
    if best_coverage:
        lines += [
            f"`{best_coverage['provider']}` has the highest answer-sentence coverage proxy ({_pct(_float(best_coverage['covered_sentence_share']))}). Low coverage means many answer sentences did not have a strong local sparse match in the cited source pool, which is a triage signal for weak attribution or paraphrased support.",
            "",
        ]
    lines += ["## Source Diversity And Selection", ""]
    if "semantic_diversity_by_provider_pool.png" in chart_lookup:
        lines += [
            f"![Semantic diversity]({chart_lookup['semantic_diversity_by_provider_pool.png']})",
            "",
            "Semantic diversity is computed as `1 - redundancy_score` using dense and sparse source-source similarities. High values indicate less textual duplication inside a provider's source pool.",
            "",
        ]
    if "top_category_total_importance.png" in chart_lookup:
        lines += [f"![Top category importance]({chart_lookup['top_category_total_importance.png']})", ""]
    if top_categories:
        lines += [
            "Top categories by total importance are: "
            + "; ".join(f"`{row['source_role']} / {row['category']}` = {row['total_importance']}" for row in top_categories)
            + ". This connects relevance to source-actor categories, rather than merely counting domains.",
            "",
        ]
    if "cited_selection_lift_by_category.png" in chart_lookup:
        lines += [f"![Selection lift]({chart_lookup['cited_selection_lift_by_category.png']})", ""]
    if selection_top:
        lines += [
            "Categories with the strongest cited-vs-searched lift are: "
            + "; ".join(f"`{row['category']}` = {row['selection_lift']}x" for row in selection_top)
            + ". This is the retrieval-to-citation funnel: it shows which source categories become more visible in answers than in the searched pool.",
            "",
        ]
    lines += ["## Legal And Media Signal Cross-Over", ""]
    if "legal_review_importance_by_provider.png" in chart_lookup:
        lines += [f"![Legal review importance]({chart_lookup['legal_review_importance_by_provider.png']})", ""]
    if legal_top:
        lines += [
            "Highest high/medium review-risk importance mass appears in: "
            + "; ".join(f"`{row['provider']} / {row['source_role']} / {row['review_risk_level']} / {row['license_status']}` = {row['total_importance']}" for row in legal_top)
            + ". These are priority queues because they combine source relevance with enrichment risk signals.",
            "",
        ]
    lines += ["## Content Framing Alignment", ""]
    if "content_stance_distribution.png" in chart_lookup:
        lines += [f"![Content stance distribution]({chart_lookup['content_stance_distribution.png']})", ""]
    lines += [
        "`stance_score` is `right-anchor similarity - left-anchor similarity` using the topic's prompt anchors. This is a content framing alignment proxy, not an outlet ideology label; `ideology_marker` remains unused.",
        "",
        "## Output Files",
        "",
        "- `source_relevance_metrics.csv`",
        "- `answer_sentence_source_map.csv`",
        "- `source_source_similarity_summary.csv`",
        "- `source_pool_diversity.csv`",
        "- `cited_vs_searched_selection.csv`",
        "- `content_stance_metrics.csv`",
        "- `faithfulness_provider_summary.csv`",
        "- `source_category_importance.csv`",
        "- `legal_signal_importance.csv`",
        "- `answer_coverage_summary.csv`",
        "- `charts/*.png`",
        "- `summary.json`",
    ]
    return "\n".join(lines) + "\n"


def _json_payload(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False)


def _db_value(value: Any) -> Any:
    if value == "":
        return None
    return value


def _db_row(row: dict[str, Any], preserve_empty: set[str] | None = None) -> dict[str, Any]:
    preserve_empty = preserve_empty or set()
    return {
        key: value if key in preserve_empty else _db_value(value)
        for key, value in row.items()
    }


def _find_run_id(conn, row: dict[str, Any]) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM runs
            WHERE query_id = %s
              AND provider = %s
              AND attempt_no = %s
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (row.get("prompt_id"), row.get("provider"), row.get("attempt_no")),
        )
        found = cur.fetchone()
    return found[0] if found else None


def _find_source_occurrence_id(conn, run_id: int, row: dict[str, Any]) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM source_occurrences
            WHERE run_id = %s
              AND normalized_url = %s
              AND source_role = %s
              AND (rank IS NOT DISTINCT FROM %s)
            ORDER BY id
            LIMIT 1
            """,
            (run_id, row.get("normalized_url"), row.get("source_role"), row.get("rank")),
        )
        found = cur.fetchone()
    return found[0] if found else None


def _find_source_occurrence_id_for_input(conn, run_id: int, item) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM source_occurrences
            WHERE run_id = %s
              AND normalized_url = %s
              AND source_role = %s
              AND (rank IS NOT DISTINCT FROM %s)
            ORDER BY id
            LIMIT 1
            """,
            (run_id, item.normalized_url, item.source_role, item.rank),
        )
        found = cur.fetchone()
    return found[0] if found else None


def save_entity_embeddings_to_db(conn, inputs: list[Any], embeddings: dict[str, list[float]]) -> dict[str, int]:
    run_id_cache: dict[tuple[str, str, Any], int | None] = {}
    answers_written = 0
    source_occurrences_written = 0
    legacy_sources_written = 0

    def run_id_for(item) -> int | None:
        key = (item.prompt_id, item.provider, item.attempt_no)
        if key not in run_id_cache:
            run_id_cache[key] = _find_run_id(conn, {
                "prompt_id": item.prompt_id,
                "provider": item.provider,
                "attempt_no": item.attempt_no,
            })
        return run_id_cache[key]

    answer_seen: set[int] = set()
    with conn.cursor() as cur:
        for item in inputs:
            run_id = run_id_for(item)
            if not run_id:
                continue
            answer_vector = embeddings.get(item.answer)
            if answer_vector and run_id not in answer_seen:
                cur.execute(
                    "UPDATE answers SET answer_embedding = %s::vector WHERE run_id = %s",
                    (vector_to_pgvector(answer_vector), run_id),
                )
                answers_written += cur.rowcount
                answer_seen.add(run_id)

            source_vector = embeddings.get(item.source_text)
            if not source_vector:
                continue
            source_occurrence_id = _find_source_occurrence_id_for_input(conn, run_id, item)
            if source_occurrence_id:
                cur.execute(
                    "UPDATE source_occurrences SET embedding = %s::vector WHERE id = %s",
                    (vector_to_pgvector(source_vector), source_occurrence_id),
                )
                source_occurrences_written += cur.rowcount
            legacy_table = "cited_sources" if item.source_role == "cited" else "searched_sources"
            if item.source_role in {"cited", "searched"}:
                cur.execute(
                    f"""
                    UPDATE {legacy_table}
                    SET embedding = %s::vector
                    WHERE run_id = %s
                      AND (rank IS NOT DISTINCT FROM %s)
                    """,
                    (vector_to_pgvector(source_vector), run_id, item.rank),
                )
                legacy_sources_written += cur.rowcount
    return {
        "answers_answer_embedding": answers_written,
        "source_occurrences_embedding": source_occurrences_written,
        "legacy_source_embeddings": legacy_sources_written,
    }


def save_result_to_db(conn, result: FaithfulDiversityResult) -> dict[str, int]:
    run_id_cache: dict[tuple[str, str, Any], int | None] = {}
    source_relevance_written = 0
    source_pool_written = 0
    selection_written = 0

    def run_id_for(row: dict[str, Any]) -> int | None:
        key = (str(row.get("prompt_id") or ""), str(row.get("provider") or ""), row.get("attempt_no"))
        if key not in run_id_cache:
            run_id_cache[key] = _find_run_id(conn, row)
        return run_id_cache[key]

    with conn.cursor() as cur:
        for row in result.source_relevance_rows:
            run_id = run_id_for(row)
            if not run_id or row.get("rank") is None:
                continue
            source_occurrence_id = _find_source_occurrence_id(conn, run_id, row)
            cur.execute(
                """
                INSERT INTO source_relevance_metrics (
                    run_id, source_occurrence_id, enrichment_key, source_role, rank,
                    normalized_url, domain, provider, prompt_id, repeat_index,
                    dense_answer_similarity, sparse_answer_similarity, verbatim_ratio,
                    near_verbatim_ratio, max_sentence_similarity,
                    answer_source_relevance_score, source_importance_score,
                    analysis_text_basis, analysis_text_chars,
                    content_available_for_analysis, text_available_for_analysis,
                    stance_score, stance_label, stance_confidence,
                    stance_left_similarity, stance_right_similarity,
                    stance_neutral_similarity, metadata_json
                )
                VALUES (
                    %(run_id)s, %(source_occurrence_id)s, %(enrichment_key)s,
                    %(source_role)s, %(rank)s, %(normalized_url)s, %(domain)s,
                    %(provider)s, %(prompt_id)s, %(repeat_index)s,
                    %(dense_answer_similarity)s, %(sparse_answer_similarity)s,
                    %(verbatim_ratio)s, %(near_verbatim_ratio)s,
                    %(max_sentence_similarity)s, %(answer_source_relevance_score)s,
                    %(source_importance_score)s, %(analysis_text_basis)s,
                    %(analysis_text_chars)s, %(content_available_for_analysis)s,
                    %(text_available_for_analysis)s, %(stance_score)s,
                    %(stance_label)s, %(stance_confidence)s,
                    %(stance_left_similarity)s, %(stance_right_similarity)s,
                    %(stance_neutral_similarity)s, %(metadata_json)s::jsonb
                )
                ON CONFLICT (run_id, source_role, rank, normalized_url) DO UPDATE
                SET source_occurrence_id = EXCLUDED.source_occurrence_id,
                    enrichment_key = EXCLUDED.enrichment_key,
                    domain = EXCLUDED.domain,
                    repeat_index = EXCLUDED.repeat_index,
                    dense_answer_similarity = EXCLUDED.dense_answer_similarity,
                    sparse_answer_similarity = EXCLUDED.sparse_answer_similarity,
                    verbatim_ratio = EXCLUDED.verbatim_ratio,
                    near_verbatim_ratio = EXCLUDED.near_verbatim_ratio,
                    max_sentence_similarity = EXCLUDED.max_sentence_similarity,
                    answer_source_relevance_score = EXCLUDED.answer_source_relevance_score,
                    source_importance_score = EXCLUDED.source_importance_score,
                    analysis_text_basis = EXCLUDED.analysis_text_basis,
                    analysis_text_chars = EXCLUDED.analysis_text_chars,
                    content_available_for_analysis = EXCLUDED.content_available_for_analysis,
                    text_available_for_analysis = EXCLUDED.text_available_for_analysis,
                    stance_score = EXCLUDED.stance_score,
                    stance_label = EXCLUDED.stance_label,
                    stance_confidence = EXCLUDED.stance_confidence,
                    stance_left_similarity = EXCLUDED.stance_left_similarity,
                    stance_right_similarity = EXCLUDED.stance_right_similarity,
                    stance_neutral_similarity = EXCLUDED.stance_neutral_similarity,
                    metadata_json = EXCLUDED.metadata_json
                """,
                {
                    **_db_row(row),
                    "run_id": run_id,
                    "source_occurrence_id": source_occurrence_id,
                    "metadata_json": _json_payload(row),
                },
            )
            source_relevance_written += 1

        for row in result.source_pool_diversity_rows:
            run_id = run_id_for(row)
            if not run_id:
                continue
            cur.execute(
                """
                INSERT INTO source_pool_metrics (
                    run_id, source_role, source_count, unique_urls, unique_domains,
                    unique_categories, domain_shannon_entropy, domain_hhi,
                    effective_number_of_domains, category_shannon_entropy,
                    category_hhi, effective_number_of_categories,
                    mean_pairwise_dense_similarity, median_pairwise_dense_similarity,
                    mean_pairwise_sparse_similarity, median_pairwise_sparse_similarity,
                    redundancy_score, semantic_diversity_score, metrics_json
                )
                VALUES (
                    %(run_id)s, %(source_role)s, %(source_count)s, %(unique_urls)s,
                    %(unique_domains)s, %(unique_categories)s,
                    %(domain_shannon_entropy)s, %(domain_hhi)s,
                    %(effective_number_of_domains)s, %(category_shannon_entropy)s,
                    %(category_hhi)s, %(effective_number_of_categories)s,
                    %(mean_pairwise_dense_similarity)s, %(median_pairwise_dense_similarity)s,
                    %(mean_pairwise_sparse_similarity)s, %(median_pairwise_sparse_similarity)s,
                    %(redundancy_score)s, %(semantic_diversity_score)s,
                    %(metrics_json)s::jsonb
                )
                ON CONFLICT (run_id, source_role) DO UPDATE
                SET source_count = EXCLUDED.source_count,
                    unique_urls = EXCLUDED.unique_urls,
                    unique_domains = EXCLUDED.unique_domains,
                    unique_categories = EXCLUDED.unique_categories,
                    domain_shannon_entropy = EXCLUDED.domain_shannon_entropy,
                    domain_hhi = EXCLUDED.domain_hhi,
                    effective_number_of_domains = EXCLUDED.effective_number_of_domains,
                    category_shannon_entropy = EXCLUDED.category_shannon_entropy,
                    category_hhi = EXCLUDED.category_hhi,
                    effective_number_of_categories = EXCLUDED.effective_number_of_categories,
                    mean_pairwise_dense_similarity = EXCLUDED.mean_pairwise_dense_similarity,
                    median_pairwise_dense_similarity = EXCLUDED.median_pairwise_dense_similarity,
                    mean_pairwise_sparse_similarity = EXCLUDED.mean_pairwise_sparse_similarity,
                    median_pairwise_sparse_similarity = EXCLUDED.median_pairwise_sparse_similarity,
                    redundancy_score = EXCLUDED.redundancy_score,
                    semantic_diversity_score = EXCLUDED.semantic_diversity_score,
                    metrics_json = EXCLUDED.metrics_json
                """,
                {
                    **_db_row(row, preserve_empty={"attribute", "attribute_value", "normalized_url"}),
                    "run_id": run_id,
                    "metrics_json": _json_payload(row),
                },
            )
            source_pool_written += 1

        for row in result.cited_vs_searched_rows:
            run_id = run_id_for(row)
            if not run_id:
                continue
            cur.execute(
                """
                INSERT INTO source_selection_metrics (
                    run_id, row_type, attribute, attribute_value, normalized_url,
                    domain, category, searched_count, cited_count, searched_share,
                    cited_share, selection_lift, url_jaccard, domain_jaccard,
                    category_jaccard, relevance_score, source_importance_score,
                    stance_label, metrics_json
                )
                VALUES (
                    %(run_id)s, %(row_type)s, %(attribute)s, %(attribute_value)s,
                    %(normalized_url)s, %(domain)s, %(category)s,
                    %(searched_count)s, %(cited_count)s, %(searched_share)s,
                    %(cited_share)s, %(selection_lift)s, %(url_jaccard)s,
                    %(domain_jaccard)s, %(category_jaccard)s,
                    %(relevance_score)s, %(source_importance_score)s,
                    %(stance_label)s, %(metrics_json)s::jsonb
                )
                ON CONFLICT (run_id, row_type, attribute, attribute_value, normalized_url) DO UPDATE
                SET domain = EXCLUDED.domain,
                    category = EXCLUDED.category,
                    searched_count = EXCLUDED.searched_count,
                    cited_count = EXCLUDED.cited_count,
                    searched_share = EXCLUDED.searched_share,
                    cited_share = EXCLUDED.cited_share,
                    selection_lift = EXCLUDED.selection_lift,
                    url_jaccard = EXCLUDED.url_jaccard,
                    domain_jaccard = EXCLUDED.domain_jaccard,
                    category_jaccard = EXCLUDED.category_jaccard,
                    relevance_score = EXCLUDED.relevance_score,
                    source_importance_score = EXCLUDED.source_importance_score,
                    stance_label = EXCLUDED.stance_label,
                    metrics_json = EXCLUDED.metrics_json
                """,
                {**_db_row(row), "run_id": run_id, "metrics_json": _json_payload(row)},
            )
            selection_written += 1
    return {
        "source_relevance_metrics": source_relevance_written,
        "source_pool_metrics": source_pool_written,
        "source_selection_metrics": selection_written,
    }


def main(argv: list[str] | None = None, *, embedder: Embedder | None = None) -> int:
    args = parse_args(argv)
    records = load_enrichment_inputs(args.cited, args.searched)
    if not records:
        raise SystemExit("No enrichment records found.")
    conn = None
    if args.db or args.embedding_cache_db:
        if not is_database_configured():
            raise SystemExit("Database is not configured.")
        conn = get_conn(connect_timeout=args.db_connect_timeout)
        init_db(conn=conn)
    precomputed_embeddings: dict[str, list[float]] = {}
    normalized_inputs = []
    if conn is not None:
        anchors, _prompts = prompt_lookup()
        normalized_inputs = normalize_records(records)
        embedding_texts = embedding_texts_for_inputs(normalized_inputs, anchors)
        precomputed_embeddings = load_text_embedding_cache(
            conn,
            model=args.embedding_model,
            texts=embedding_texts,
        )
    selected_embedder = embedder
    if args.hash_embeddings and selected_embedder is None:
        selected_embedder = Embedder(model_name=args.embedding_model, allow_fallback=True)
        selected_embedder._model = False
    result = compute_faithful_diversity(
        records,
        embedding_model=args.embedding_model,
        embedder=selected_embedder,
        precomputed_embedding_cache=precomputed_embeddings,
    )
    write_outputs(result, args.out)
    db_counts = None
    embedding_db_counts = None
    if conn is not None:
        try:
            embedding_db_counts = {
                "embedding_cache_rows": upsert_text_embedding_cache(
                    conn,
                    model=args.embedding_model,
                    embeddings=result.embedding_cache,
                )
            }
            if not normalized_inputs:
                normalized_inputs = normalize_records(records)
            embedding_db_counts.update(save_entity_embeddings_to_db(conn, normalized_inputs, result.embedding_cache))
            if args.db:
                db_counts = save_result_to_db(conn, result)
            conn.commit()
        finally:
            conn.close()
    if db_counts is not None:
        result.summary["db_rows_written"] = db_counts
    if embedding_db_counts is not None:
        result.summary["embedding_db_rows_written"] = embedding_db_counts
    if db_counts is not None or embedding_db_counts is not None:
        (args.out / "summary.json").write_text(summary_json(result.summary), encoding="utf-8")
    print(f"Faithful/diversity outputs written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
