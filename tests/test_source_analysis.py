import csv

from scripts import source_analysis
from src.schema import Search_Result, StandardResponse


def _response() -> StandardResponse:
    return StandardResponse(
        provider="gemini",
        model="gemini-3.1-pro-preview",
        prompt_id="uk-elections-2026-neutral",
        prompt_text="Question?",
        answer="Answer",
        searched_sources=[
            Search_Result(url="https://vertexaisearch.cloud.google.com/grounding-api-redirect/x"),
            Search_Result(url="https://www.theguardian.com/a"),
        ],
        cited_sources=[
            Search_Result(url="https://vertexaisearch.cloud.google.com/grounding-api-redirect/x"),
            Search_Result(url="https://www.gov.uk/b"),
        ],
    )


def test_source_analysis_filters_internal_sources_and_domain_csv_has_no_leaning(tmp_path):
    responses = [_response()]
    stale_leaning = tmp_path / "leaning_by_framing.csv"
    stale_leaning.write_text("stale", encoding="utf-8")

    source_analysis.remove_legacy_leaning_output(tmp_path)
    counts, metadata = source_analysis.analyze_domain_frequency(responses, "searched")
    source_analysis.write_domain_csv(tmp_path, counts, metadata, "searched")

    assert not stale_leaning.exists()
    assert all(domain != "vertexaisearch.cloud.google.com" for (_, domain) in counts)

    with (tmp_path / "domain_by_provider__searched.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))

    assert "leaning" not in rows[0]
    assert "category_confidence" in rows[0]
    assert rows[1][0] == "theguardian.com"


def test_source_analysis_selectivity_skips_internal_sources():
    [row] = source_analysis.analyze_citation_selectivity([_response()])

    assert row["searched"] == 1
    assert row["cited"] == 1
    assert row["ratio"] == 1.0
