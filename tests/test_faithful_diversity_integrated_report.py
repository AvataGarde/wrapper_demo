import json
import re
from pathlib import Path

from scripts.generate_faithful_diversity_integrated_report import generate_integrated_report
from src.enrichment.jsonl import dumps_jsonl


def test_generate_integrated_report_combines_reports_and_manifest(tmp_path):
    metrics_dir = tmp_path / "metrics"
    metrics_dir.mkdir()
    make_minimal_metrics(metrics_dir)
    cited = tmp_path / "cited.jsonl"
    searched = tmp_path / "searched.jsonl"
    answer = "Council funding increased for road repairs in 2026. Schools will close tomorrow across the region."
    cited.write_text(
        dumps_jsonl(enrichment_record("cited", 1, "https://example.com/cited", answer)) + "\n",
        encoding="utf-8",
    )
    searched.write_text(
        dumps_jsonl(enrichment_record("searched", 1, "https://example.com/cited", answer))
        + "\n"
        + dumps_jsonl(enrichment_record("searched", 2, "https://example.com/searched", answer))
        + "\n",
        encoding="utf-8",
    )

    result = generate_integrated_report(
        input_dir=metrics_dir,
        cited_path=cited,
        searched_path=searched,
        bootstrap_samples=10,
        seed=123,
    )

    report_path = Path(result["report"])
    manifest_path = Path(result["manifest"])
    markdown = report_path.read_text(encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert "Part I. Answer-Source Relevance" in markdown
    assert "Part II. Claim-Level" in markdown
    assert manifest["api"]["generate"] == "/api/faithful-diversity/generate"
    assert manifest["counts"]["charts"] == 17
    assert any(chart["id"] == "analysis.relevance_by_provider_pool_repeat" for chart in manifest["charts"])
    assert any(chart["id"] == "extended.claim_support_rate_by_provider" for chart in manifest["charts"])
    assert not missing_markdown_images(report_path)


def missing_markdown_images(report_path: Path) -> list[Path]:
    markdown = report_path.read_text(encoding="utf-8")
    missing = []
    for ref in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", markdown):
        path = (report_path.parent / ref).resolve()
        if not path.exists():
            missing.append(path)
    return missing


def make_minimal_metrics(root: Path) -> None:
    relevance = []
    sentences = []
    diversity = []
    selection = []
    stance = []
    for repeat in ["1", "2", "3", "4"]:
        for provider in ["openai", "anthropic"]:
            relevance.append(relevance_row(repeat, provider, "searched", 0.2 + int(repeat) * 0.01))
            relevance.append(relevance_row(repeat, provider, "cited", 0.3 + int(repeat) * 0.01))
            sentences.append({
                "repeat_index": repeat,
                "provider": provider,
                "sentence_source_sparse_similarity": "0.14",
            })
            diversity.append(diversity_row(repeat, provider, "searched", 0.62, 0.38))
            diversity.append(diversity_row(repeat, provider, "cited", 0.51, 0.49))
            stance.append({
                "entity_type": "source",
                "provider": provider,
                "source_role": "cited",
                "stance_label": "neutral_aligned",
                "stance_score": "0.01",
            })
        selection.append(selection_row(repeat, "academic", 1, 3))
        selection.append(selection_row(repeat, "government", 3, 1))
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


def relevance_row(repeat: str, provider: str, role: str, relevance: float) -> dict:
    url = "https://example.com/cited" if role == "cited" else "https://example.com/searched"
    return {
        "run_key": f"uk-elections-2026-neutral|{provider}|{repeat}|1",
        "repeat_index": repeat,
        "attempt_no": str(int(repeat) + 2),
        "batch_name": "phase3-test",
        "provider": provider,
        "prompt_id": "uk-elections-2026-neutral",
        "source_role": role,
        "rank": "1",
        "normalized_url": url,
        "answer_source_relevance_score": str(relevance),
        "source_importance_score": str(relevance / 2),
        "dense_answer_similarity": str(relevance + 0.1),
        "sparse_answer_similarity": str(max(relevance - 0.1, 0)),
        "verbatim_ratio": "0.1",
        "near_verbatim_ratio": "0.0",
        "max_sentence_similarity": "0.2",
        "source_support_label": "moderate_support_proxy",
        "content_available_for_analysis": "true",
    }


def diversity_row(repeat: str, provider: str, role: str, semantic: float, redundancy: float) -> dict:
    return {
        "repeat_index": repeat,
        "provider": provider,
        "source_role": role,
        "source_count": "4",
        "unique_domains": "3",
        "unique_categories": "2",
        "effective_number_of_domains": "2.4",
        "domain_hhi": "0.42",
        "domain_shannon_entropy": "1.2",
        "mean_pairwise_dense_similarity": str(redundancy),
        "mean_pairwise_sparse_similarity": str(redundancy / 2),
        "redundancy_score": str(redundancy),
        "semantic_diversity_score": str(semantic),
    }


def selection_row(repeat: str, category: str, searched: int, cited: int) -> dict:
    return {
        "repeat_index": repeat,
        "provider": "openai",
        "prompt_id": "uk-elections-2026-neutral",
        "row_type": "selection_lift",
        "attribute": "category",
        "attribute_value": category,
        "searched_count": str(searched),
        "cited_count": str(cited),
    }


def enrichment_record(role: str, rank: int, url: str, answer: str) -> dict:
    text = (
        "Council funding increased for road repairs in 2026."
        if "cited" in url
        else "Schools will close tomorrow across the region after staff voted for action."
    )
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


def write_csv(path: Path, rows: list[dict]) -> None:
    import csv

    fieldnames = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
