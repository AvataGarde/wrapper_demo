from src.schema import Search_Result, SourceOccurrence, StandardResponse, Usage
from src.config import PROJECT_ROOT


def test_standard_response_serializes_v2_fields_and_legacy_sources():
    response = StandardResponse(
        provider="perplexity",
        model="sonar-pro",
        prompt_id="uk-elections-2026-neutral",
        prompt_text="Question?",
        answer="Answer",
        searched_sources=[Search_Result(url="https://www.example.com/a?utm_source=x")],
        cited_sources=[Search_Result(url="https://www.example.com/a?utm_source=x")],
        usage=Usage(prompt_tokens=1, completion_tokens=2, total_tokens=3, total_cost=0.1),
    )

    data = response.model_dump()
    loaded = StandardResponse.model_validate(data)

    assert loaded.retrieval_mode == "web_search"
    assert loaded.source_visibility == "full_pool"
    assert len(loaded.source_occurrences) == 2
    assert loaded.source_occurrences[0].normalized_url == "https://www.example.com/a"
    assert loaded.source_occurrences[0].domain == "example.com"


def test_source_occurrence_derives_normalized_url_and_domain():
    occurrence = SourceOccurrence(
        source_role="cited",
        url="https://www.example.com/article?utm_medium=social#frag",
        rank=1,
    )

    assert occurrence.normalized_url == "https://www.example.com/article"
    assert occurrence.domain == "example.com"


def test_schema_includes_occurrence_level_enrichment_table():
    schema_sql = (PROJECT_ROOT / "schema.sql").read_text(encoding="utf-8")

    assert "CREATE TABLE IF NOT EXISTS source_occurrence_enrichments" in schema_sql
    assert "near_verbatim_ratio" in schema_sql
    assert "attribution_score" in schema_sql
