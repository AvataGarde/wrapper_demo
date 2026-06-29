import json
from pathlib import Path

from scripts.generate_faithful_diversity_analysis_report import (
    generate_analysis_report,
    missing_markdown_image_paths,
    repeat_scope,
    summarize_diversity,
    summarize_selection_lift,
    write_csv,
)


def test_repeat_scope_uses_repeat_index_not_attempt_no():
    rows = [
        {"repeat_index": "1", "attempt_no": "3", "batch_name": "phase3-a"},
        {"repeat_index": "1", "attempt_no": "4", "batch_name": "phase3-a"},
        {"repeat_index": "2", "attempt_no": "4", "batch_name": "phase3-a"},
        {"repeat_index": "3", "attempt_no": "5", "batch_name": "phase3-a"},
        {"repeat_index": "4", "attempt_no": "6", "batch_name": "phase3-b"},
        {"repeat_index": "4", "attempt_no": "7", "batch_name": "phase3-b"},
    ]

    scope = repeat_scope(rows)

    assert scope["is_four_repeat_scope"] is True
    assert scope["repeats"] == [1, 2, 3, 4]
    assert scope["attempts_by_repeat"][1] == [3, 4]
    assert scope["attempts_by_repeat"][4] == [6, 7]


def test_diversity_summary_keeps_searched_and_cited_pools_separate():
    rows = [
        diversity_row("1", "openai", "searched", semantic=0.7, redundancy=0.3),
        diversity_row("1", "openai", "cited", semantic=0.4, redundancy=0.6),
    ]

    summary = summarize_diversity(rows)

    by_role = {row["source_role"]: row for row in summary}
    assert set(by_role) == {"searched", "cited"}
    assert by_role["searched"]["mean_semantic_diversity_score"] == 0.7
    assert by_role["cited"]["mean_redundancy_score"] == 0.6


def test_selection_lift_aggregates_by_repeat_and_category():
    rows = [
        selection_row("1", "government", searched=9, cited=1),
        selection_row("1", "academic", searched=1, cited=9),
        selection_row("2", "government", searched=5, cited=5),
        selection_row("2", "academic", searched=5, cited=5),
    ]

    summary = summarize_selection_lift(rows)

    academic_repeat1 = next(row for row in summary if row["repeat_index"] == 1 and row["category"] == "academic")
    government_repeat1 = next(row for row in summary if row["repeat_index"] == 1 and row["category"] == "government")
    assert academic_repeat1["selection_lift"] == 9.0
    assert government_repeat1["selection_lift"] == 0.111111


def test_generate_analysis_report_outputs_markdown_charts_and_existing_image_paths(tmp_path):
    make_minimal_input(tmp_path)

    result = generate_analysis_report(input_dir=tmp_path)
    report_path = Path(result["report_path"])
    markdown = report_path.read_text(encoding="utf-8")

    assert report_path.exists()
    assert len(result["charts"]) == 9
    assert not missing_markdown_image_paths(report_path)
    assert result["scope"]["repeats"] == [1, 2, 3, 4]
    assert "repeat_index=1..4" in markdown
    assert "不是 publisher ideology" in markdown
    assert "Gemini" in markdown
    assert (tmp_path / "data" / "analysis" / "provider_repeat_relevance_summary.csv").exists()


def relevance_row(repeat: str, provider: str, role: str, relevance: float, importance: float) -> dict:
    return {
        "repeat_index": repeat,
        "attempt_no": str(int(repeat) + 2),
        "batch_name": "phase3-test",
        "provider": provider,
        "source_role": role,
        "answer_source_relevance_score": relevance,
        "source_importance_score": importance,
        "dense_answer_similarity": relevance + 0.1,
        "sparse_answer_similarity": relevance - 0.1,
        "source_support_label": "moderate_support_proxy",
        "content_available_for_analysis": "true",
    }


def sentence_row(repeat: str, provider: str, score: float) -> dict:
    return {
        "repeat_index": repeat,
        "provider": provider,
        "sentence_source_sparse_similarity": score,
    }


def diversity_row(repeat: str, provider: str, role: str, semantic: float, redundancy: float) -> dict:
    return {
        "repeat_index": repeat,
        "provider": provider,
        "source_role": role,
        "source_count": "4",
        "unique_domains": "3",
        "effective_number_of_domains": "2.5",
        "domain_hhi": "0.4",
        "mean_pairwise_dense_similarity": redundancy,
        "mean_pairwise_sparse_similarity": redundancy / 2,
        "redundancy_score": redundancy,
        "semantic_diversity_score": semantic,
    }


def selection_row(repeat: str, category: str, searched: int, cited: int) -> dict:
    return {
        "repeat_index": repeat,
        "provider": "openai",
        "row_type": "selection_lift",
        "attribute": "category",
        "attribute_value": category,
        "searched_count": searched,
        "cited_count": cited,
    }


def stance_row(provider: str, role: str, label: str, count: int = 1) -> list[dict]:
    return [
        {
            "entity_type": "source",
            "provider": provider,
            "source_role": role,
            "stance_label": label,
        }
        for _ in range(count)
    ]


def make_minimal_input(root: Path) -> None:
    relevance = []
    sentences = []
    diversity = []
    selection = []
    stance = []
    providers = ["openai", "anthropic"]
    for repeat in ["1", "2", "3", "4"]:
        for provider in providers:
            relevance.append(relevance_row(repeat, provider, "searched", 0.2 + int(repeat) * 0.01, 0.1))
            relevance.append(relevance_row(repeat, provider, "cited", 0.3 + int(repeat) * 0.01, 0.2))
            sentences.append(sentence_row(repeat, provider, 0.13 if provider == "openai" else 0.09))
            diversity.append(diversity_row(repeat, provider, "searched", semantic=0.6, redundancy=0.4))
            diversity.append(diversity_row(repeat, provider, "cited", semantic=0.5, redundancy=0.5))
            stance.extend(stance_row(provider, "searched", "neutral_aligned", count=2))
            stance.extend(stance_row(provider, "cited", "mixed_or_balanced", count=1))
        selection.append(selection_row(repeat, "academic", searched=1, cited=3))
        selection.append(selection_row(repeat, "government", searched=3, cited=1))
    selection.append({
        "repeat_index": "4",
        "provider": "openai",
        "prompt_id": "test-neutral",
        "row_type": "missed_candidate",
        "domain": "example.com",
        "category": "academic",
        "normalized_url": "https://example.com/high",
        "relevance_score": "0.9",
        "source_importance_score": "0.8",
        "stance_label": "neutral_aligned",
    })
    write_csv(root / "source_relevance_metrics.csv", relevance)
    write_csv(root / "answer_sentence_source_map.csv", sentences)
    write_csv(root / "source_pool_diversity.csv", diversity)
    write_csv(root / "source_source_similarity_summary.csv", diversity)
    write_csv(root / "cited_vs_searched_selection.csv", selection)
    write_csv(root / "content_stance_metrics.csv", stance)
    (root / "summary.json").write_text(
        json.dumps({
            "source_occurrences": len(relevance),
            "source_occurrences_by_role": {"searched": len(relevance) // 2, "cited": len(relevance) // 2},
            "runs": 8,
            "mean_answer_source_relevance_score": 0.25,
        }),
        encoding="utf-8",
    )
