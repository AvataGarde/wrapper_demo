from pathlib import Path

from scripts.generate_faithful_diversity_extended_audit import (
    bootstrap_provider_differences,
    compute_claim_support,
    generate_extended_audit,
    relevance_weight_sensitivity,
    searched_rank_to_citation_probability,
)
from src.analysis.faithful_diversity import normalize_records
from src.enrichment.jsonl import dumps_jsonl


def test_claim_support_identifies_cited_and_searched_only_support():
    inputs = normalize_records([
        enrichment_record(
            role="cited",
            rank=1,
            url="https://example.com/cited",
            text="Council funding increased for road repairs in 2026.",
            answer="Council funding increased for road repairs in 2026. Schools will close tomorrow across the region.",
        ),
        enrichment_record(
            role="searched",
            rank=1,
            url="https://example.com/searched",
            text="Schools will close tomorrow across the region after staff voted for action.",
            answer="Council funding increased for road repairs in 2026. Schools will close tomorrow across the region.",
        ),
    ])

    claims, evidence = compute_claim_support(inputs)

    labels = {row["claim_index"]: row["claim_support_label"] for row in claims}
    assert labels[1] in {"strong_cited_support", "supported_by_cited"}
    assert labels[2] == "searched_only_support"
    assert all(row["ideology_marker"] == "" for row in claims)
    assert evidence


def test_rank_metrics_reward_high_rank_cited_source():
    inputs = normalize_records([
        enrichment_record(role="searched", rank=1, url="https://example.com/a"),
        enrichment_record(role="searched", rank=2, url="https://example.com/b"),
        enrichment_record(role="cited", rank=1, url="https://example.com/a"),
    ])
    claims, _evidence = compute_claim_support(inputs)

    rank_rows = searched_rank_to_citation_probability(inputs, claims)

    rank_one = next(row for row in rank_rows if row["row_type"] == "rank_probability" and row["searched_rank"] == 1)
    rank_two = next(row for row in rank_rows if row["row_type"] == "rank_probability" and row["searched_rank"] == 2)
    run_summary = next(row for row in rank_rows if row["row_type"] == "run_summary")
    assert rank_one["citation_probability"] == 1.0
    assert rank_two["citation_probability"] == 0.0
    assert run_summary["mrr"] == 1.0
    assert run_summary["ndcg"] == 1.0


def test_sensitivity_recomputes_scores_without_mutating_input():
    rows = [
        relevance_row(provider="openai", role="cited", dense=0.8, sparse=0.2, overlap=0.1),
        relevance_row(provider="openai", role="searched", dense=0.2, sparse=0.8, overlap=0.1),
    ]
    before = [dict(row) for row in rows]

    sensitivity = relevance_weight_sensitivity(rows)

    assert rows == before
    assert {row["weight_scheme"] for row in sensitivity} >= {
        "baseline_45_35_20",
        "dense_heavy_60_25_15",
        "sparse_heavy_30_55_15",
    }


def test_bootstrap_provider_differences_is_seed_stable():
    rows = [
        relevance_row(provider="openai", role="cited", dense=0.8, sparse=0.2, overlap=0.1),
        relevance_row(provider="openai", role="cited", dense=0.7, sparse=0.2, overlap=0.1),
        relevance_row(provider="openai", role="searched", dense=0.2, sparse=0.2, overlap=0.1),
        relevance_row(provider="openai", role="searched", dense=0.3, sparse=0.2, overlap=0.1),
    ]

    first = bootstrap_provider_differences(rows, samples=20, seed=123)
    second = bootstrap_provider_differences(rows, samples=20, seed=123)

    assert first == second
    assert first[0]["observed_difference"] > 0


def test_generate_extended_audit_outputs_expected_files(tmp_path):
    cited_path = tmp_path / "cited.jsonl"
    searched_path = tmp_path / "searched.jsonl"
    metrics_dir = tmp_path / "metrics"
    metrics_dir.mkdir()
    answer = "Council funding increased for road repairs in 2026. Schools will close tomorrow across the region."
    cited_record = enrichment_record(
        role="cited",
        rank=1,
        url="https://example.com/cited",
        text="Council funding increased for road repairs in 2026.",
        answer=answer,
    )
    searched_record = enrichment_record(
        role="searched",
        rank=1,
        url="https://example.com/cited",
        text="Council funding increased for road repairs in 2026.",
        answer=answer,
    )
    searched_missed = enrichment_record(
        role="searched",
        rank=2,
        url="https://example.com/searched",
        text="Schools will close tomorrow across the region after staff voted for action.",
        answer=answer,
    )
    cited_path.write_text(dumps_jsonl(cited_record) + "\n", encoding="utf-8")
    searched_path.write_text(
        dumps_jsonl(searched_record) + "\n" + dumps_jsonl(searched_missed) + "\n",
        encoding="utf-8",
    )
    write_minimal_metrics(metrics_dir)

    summary = generate_extended_audit(
        metrics_dir=metrics_dir,
        cited_path=cited_path,
        searched_path=searched_path,
        bootstrap_samples=10,
        seed=123,
    )

    expected = {
        "claim_support_metrics.csv",
        "claim_source_evidence_map.csv",
        "citation_precision_recall_by_provider.csv",
        "searched_rank_to_citation_probability.csv",
        "missed_high_value_sources.csv",
        "relevance_weight_sensitivity.csv",
        "bootstrap_provider_differences.csv",
        "topic_framing_diversity_matrix.csv",
        "source_category_pathway_funnel.csv",
        "extended_audit_summary.json",
    }
    assert expected.issubset({path.name for path in metrics_dir.iterdir()})
    assert Path(summary["report"]).exists()
    assert len(summary["charts"]) == 8


def enrichment_record(
    *,
    role="cited",
    rank=1,
    url="https://example.com/a",
    text="Council funding increased for road repairs in 2026.",
    answer="Council funding increased for road repairs in 2026.",
):
    return {
        "path": "",
        "provider": "openai",
        "prompt_id": "uk-elections-2026-neutral",
        "answer": answer,
        "batch_name": "test-batch",
        "repeat_index": 1,
        "attempt_no": 1,
        "run_validation_status": "ok",
        "source_role": role,
        "enrichment_key": f"test|{role}|{rank}|{url}",
        "source_document": {
            "normalized_url": url,
            "fetch_status": "ok",
            "title": f"Article {rank}",
            "main_text": text,
            "metadata_json": {},
        },
        "source_enrichment": {
            "domain": "example.com",
            "category": "government" if "cited" in url else "academic",
            "ideology_marker": None,
            "metadata_json": {"review": {"review_risk_level": "low"}},
        },
        "source_occurrence_enrichment": {
            "normalized_url": url,
            "source_role": role,
            "rank": rank,
            "source_visibility": "full_pool",
            "analysis_text_basis": "fetched_main_text",
            "analysis_text_chars": len(text),
            "content_available_for_analysis": True,
            "text_available_for_analysis": True,
            "overlap_status": "low_overlap",
            "verbatim_ratio": 0.1,
            "near_verbatim_ratio": 0.0,
            "max_sentence_similarity": 0.5,
            "metadata_json": {},
        },
    }


def relevance_row(provider="openai", role="cited", dense=0.8, sparse=0.2, overlap=0.1):
    return {
        "run_key": "uk-elections-2026-neutral|openai|1|1",
        "provider": provider,
        "repeat_index": "1",
        "source_role": role,
        "rank": "1",
        "normalized_url": "https://example.com/cited" if role == "cited" else "https://example.com/searched",
        "dense_answer_similarity": str(dense),
        "sparse_answer_similarity": str(sparse),
        "verbatim_ratio": str(overlap),
        "near_verbatim_ratio": "0",
        "max_sentence_similarity": str(overlap),
        "answer_source_relevance_score": str(0.45 * dense + 0.35 * sparse + 0.20 * overlap),
        "source_importance_score": "0.3",
    }


def write_csv(path: Path, rows: list[dict]):
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_minimal_metrics(metrics_dir: Path):
    source_rows = [
        relevance_row(role="cited", dense=0.8, sparse=0.2, overlap=0.1),
        relevance_row(role="searched", dense=0.8, sparse=0.2, overlap=0.1),
        {
            **relevance_row(role="searched", dense=0.2, sparse=0.8, overlap=0.1),
            "rank": "2",
            "normalized_url": "https://example.com/searched",
        },
    ]
    write_csv(metrics_dir / "source_relevance_metrics.csv", source_rows)
    write_csv(metrics_dir / "source_pool_diversity.csv", [
        {
            "topic": "uk-elections-2026",
            "framing": "neutral",
            "provider": "openai",
            "source_role": "searched",
            "semantic_diversity_score": "0.7",
            "redundancy_score": "0.3",
            "effective_number_of_domains": "2",
            "effective_number_of_categories": "2",
        },
        {
            "topic": "uk-elections-2026",
            "framing": "neutral",
            "provider": "openai",
            "source_role": "cited",
            "semantic_diversity_score": "0.6",
            "redundancy_score": "0.4",
            "effective_number_of_domains": "1",
            "effective_number_of_categories": "1",
        },
    ])
    write_csv(metrics_dir / "content_stance_metrics.csv", [
        {
            "entity_type": "source",
            "topic": "uk-elections-2026",
            "framing": "neutral",
            "provider": "openai",
            "source_role": "cited",
            "stance_score": "0.0",
            "stance_label": "neutral_aligned",
        }
    ])
