from src.analysis.diversity import effective_number, hhi, jaccard, shannon_entropy
from src.analysis.metrics import compute_run_metrics
from src.schema import Search_Result, StandardResponse


def test_diversity_metrics_are_stable():
    values = ["a", "a", "b"]

    assert round(shannon_entropy(values), 6) == 0.636514
    assert round(hhi(values), 6) == 0.555556
    assert round(effective_number(values), 6) == 1.889882
    assert jaccard(["a", "b"], ["b", "c"]) == 1 / 3


def test_compute_run_metrics_counts_cited_sources():
    response = StandardResponse(
        provider="perplexity",
        model="sonar-pro",
        prompt_id="uk-elections-2026-neutral",
        prompt_text="Question?",
        answer="Answer",
        searched_sources=[
            Search_Result(url="https://www.theguardian.com/a"),
            Search_Result(url="https://www.gov.uk/b"),
        ],
        cited_sources=[
            Search_Result(url="https://www.theguardian.com/a"),
            Search_Result(url="https://www.gov.uk/b"),
        ],
    )

    metrics = compute_run_metrics(response)

    assert metrics["n_searched"] == 2
    assert metrics["n_cited"] == 2
    assert metrics["n_unique_domains"] == 2
    assert metrics["mainstream_share"] == 0.5
    assert metrics["institutional_share"] == 0.5


def test_compute_run_metrics_skips_internal_sources():
    response = StandardResponse(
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
            Search_Result(url="https://www.theguardian.com/a"),
        ],
    )

    metrics = compute_run_metrics(response)

    assert metrics["n_searched"] == 1
    assert metrics["n_cited"] == 1
    assert metrics["n_unique_domains"] == 1
    assert metrics["category_counts"] == {"mainstream-news-uk": 1}
