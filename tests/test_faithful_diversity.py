import json
from pathlib import Path

from scripts.compute_faithful_diversity import main as faithful_cli_main
from src.analysis.faithful_diversity import (
    SparseSimilarity,
    compute_faithful_diversity,
    embedding_texts_for_inputs,
    load_enrichment_inputs,
    normalize_records,
    prompt_lookup,
    relevance_score,
    source_importance_score,
)
from src.analysis.embedding_cache import embedding_text_hash, parse_pgvector, vector_to_pgvector
from src.enrichment.jsonl import dumps_jsonl


class FakeEmbedder:
    model_name = "fake-embedder"

    def encode(self, texts):
        return [self._vector(text) for text in texts]

    def _vector(self, text):
        text = (text or "").lower()
        if "right" in text:
            return [0.0, 1.0, 0.0]
        if "left" in text:
            return [1.0, 0.0, 0.0]
        if "duplicate" in text or "same policy" in text or "matching" in text:
            return [1.0, 1.0, 0.0]
        if "different" in text or "unrelated" in text:
            return [0.0, 0.0, 1.0]
        return [0.5, 0.5, 0.0]


class RaisingEmbedder:
    model_name = "raising"

    def encode(self, texts):
        raise AssertionError("Embedder should not be called when all texts are cached")


def enrichment_record(
    *,
    role="cited",
    rank=1,
    url="https://example.com/a",
    domain="example.com",
    category="mainstream-news-uk",
    text="matching same policy evidence",
    answer="The answer discusses matching same policy evidence.",
    prompt_id="uk-elections-2026-neutral",
):
    return {
        "path": "",
        "provider": "openai",
        "prompt_id": prompt_id,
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
            "domain": domain,
            "category": category,
            "ideology_marker": None,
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


def test_sparse_similarity_prefers_matching_text():
    sparse = SparseSimilarity()

    scores = sparse.pairwise_to_query(
        "local accountability and housing policy",
        [
            "housing policy affects local accountability",
            "football fixtures and weather",
        ],
    )

    assert scores[0] > scores[1]


def test_relevance_and_importance_score_rank_and_text_basis_weights():
    rel = relevance_score(0.8, 0.7, 0.1, 0.0, 0.6)

    high = source_importance_score(rel, rank=1, analysis_text_basis="fetched_main_text")
    low_rank = source_importance_score(rel, rank=4, analysis_text_basis="fetched_main_text")
    weak_basis = source_importance_score(rel, rank=1, analysis_text_basis="title")

    assert high > low_rank
    assert high > weak_basis


def test_dense_relevance_uses_fake_embedder_path():
    result = compute_faithful_diversity(
        [
            enrichment_record(
                text="matching same policy evidence",
                answer="matching same policy evidence",
            )
        ],
        embedder=FakeEmbedder(),
    )

    row = result.source_relevance_rows[0]
    assert row["dense_answer_similarity"] > 0.9
    assert row["answer_source_relevance_score"] > 0.5


def test_source_pool_diversity_drops_for_near_duplicates():
    duplicate_result = compute_faithful_diversity(
        [
            enrichment_record(role="cited", rank=1, url="https://example.com/a", text="duplicate same policy"),
            enrichment_record(role="cited", rank=2, url="https://example.com/b", text="duplicate same policy"),
        ],
        embedder=FakeEmbedder(),
    )
    diverse_result = compute_faithful_diversity(
        [
            enrichment_record(role="cited", rank=1, url="https://example.com/a", text="duplicate same policy"),
            enrichment_record(role="cited", rank=2, url="https://example.com/c", text="different unrelated material"),
        ],
        embedder=FakeEmbedder(),
    )

    duplicate_diversity = duplicate_result.source_pool_diversity_rows[0]["semantic_diversity_score"]
    diverse_diversity = diverse_result.source_pool_diversity_rows[0]["semantic_diversity_score"]
    assert diverse_diversity > duplicate_diversity


def test_source_pool_diversity_outputs_searched_and_cited_pools():
    result = compute_faithful_diversity(
        [
            enrichment_record(role="searched", rank=1, url="https://example.com/a", text="duplicate same policy"),
            enrichment_record(role="searched", rank=2, url="https://example.com/b", text="different unrelated material"),
            enrichment_record(role="cited", rank=1, url="https://example.com/a", text="duplicate same policy"),
        ],
        embedder=FakeEmbedder(),
    )

    roles = {row["source_role"] for row in result.source_pool_diversity_rows}

    assert roles == {"searched", "cited"}


def test_selection_lift_identifies_cited_overrepresented_category():
    result = compute_faithful_diversity(
        [
            enrichment_record(role="searched", rank=1, url="https://example.com/a", category="government"),
            enrichment_record(role="searched", rank=2, url="https://news.example/b", domain="news.example", category="mainstream-news-uk"),
            enrichment_record(role="cited", rank=1, url="https://example.com/a", category="government"),
        ],
        embedder=FakeEmbedder(),
    )

    category_lifts = [
        row for row in result.cited_vs_searched_rows
        if row["row_type"] == "selection_lift"
        and row["attribute"] == "category"
        and row["attribute_value"] == "government"
    ]
    assert category_lifts
    assert category_lifts[0]["selection_lift"] == 2.0


def test_stance_proxy_uses_prompt_anchors_without_ideology_marker():
    result = compute_faithful_diversity(
        [
            enrichment_record(
                text="right policy source",
                answer="right answer",
                prompt_id="uk-elections-2026-right",
            )
        ],
        embedder=FakeEmbedder(),
    )

    source_row = result.source_relevance_rows[0]
    stance_rows = result.content_stance_rows
    assert source_row["stance_label"] == "right_aligned"
    assert source_row["ideology_marker"] == ""
    assert all(row["ideology_marker"] == "" for row in stance_rows)


def test_cli_generates_expected_output_files(tmp_path):
    cited_path = tmp_path / "cited.jsonl"
    searched_path = tmp_path / "searched.jsonl"
    cited_path.write_text(
        dumps_jsonl(enrichment_record(role="cited", rank=1, url="https://example.com/a")) + "\n",
        encoding="utf-8",
    )
    searched_path.write_text(
        dumps_jsonl(enrichment_record(role="searched", rank=1, url="https://example.com/a")) + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"

    assert faithful_cli_main([
        "--cited", str(cited_path),
        "--searched", str(searched_path),
        "--out", str(out_dir),
    ], embedder=FakeEmbedder()) == 0

    expected = {
        "source_relevance_metrics.csv",
        "answer_sentence_source_map.csv",
        "source_source_similarity_summary.csv",
        "source_pool_diversity.csv",
        "cited_vs_searched_selection.csv",
        "content_stance_metrics.csv",
        "faithful_diversity_report.md",
        "category_selection_lift.csv",
        "summary.json",
    }
    assert expected.issubset({path.name for path in out_dir.iterdir()})
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["source_occurrences_by_role"] == {"cited": 1, "searched": 1}


def test_load_enrichment_inputs_preserves_roles(tmp_path):
    cited_path = tmp_path / "cited.jsonl"
    searched_path = tmp_path / "searched.jsonl"
    cited_path.write_text(dumps_jsonl(enrichment_record(role="cited")) + "\n", encoding="utf-8")
    searched_path.write_text(dumps_jsonl(enrichment_record(role="searched")) + "\n", encoding="utf-8")

    records = load_enrichment_inputs(cited_path, searched_path)

    assert [record["source_role"] for record in records] == ["cited", "searched"]


def test_precomputed_embedding_cache_avoids_embedder_call():
    records = [enrichment_record(role="cited", rank=1, url="https://example.com/a")]
    anchors, _prompts = prompt_lookup()
    inputs = normalize_records(records)
    texts = embedding_texts_for_inputs(inputs, anchors)
    cache = {text: [1.0, 0.0, 0.0] for text in texts}

    result = compute_faithful_diversity(
        records,
        embedder=RaisingEmbedder(),
        precomputed_embedding_cache=cache,
    )

    assert result.summary["embedding_cache_hits"] == len(texts)
    assert result.summary["embedding_cache_misses"] == 0


def test_embedding_cache_helpers_round_trip_vector_and_hash():
    vector = [0.1, -0.2, 0.3]
    serialized = vector_to_pgvector(vector)

    assert embedding_text_hash(" text\nvalue ") == embedding_text_hash("text value")
    assert parse_pgvector(serialized) == [0.1, -0.2, 0.3]
