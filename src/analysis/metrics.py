from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from typing import Iterable

from src.analysis.diversity import effective_number, hhi, jaccard, shannon_entropy
from src.analysis.embeddings import Embedder
from src.analysis.similarity import cosine_similarity
from src.domains import extract_domain, get_metadata, is_internal_source
from src.schema import Search_Result, StandardResponse


def _source_url(source: Search_Result) -> str:
    return source.resolved_url or source.url or ""


def _is_real_source(source: Search_Result) -> bool:
    url = _source_url(source)
    return bool(url) and not is_internal_source(url)


def _domains(sources: Iterable[Search_Result]) -> list[str]:
    return [extract_domain(_source_url(source)) for source in sources if _is_real_source(source)]


def _categories(sources: Iterable[Search_Result]) -> list[str]:
    return [
        get_metadata(_source_url(source)).get("category", "other")
        for source in sources
        if _is_real_source(source)
    ]


def compute_run_metrics(response: StandardResponse) -> dict:
    searched = [source for source in response.searched_sources if _is_real_source(source)]
    cited = [source for source in response.cited_sources if _is_real_source(source)]
    cited_domains = _domains(cited)
    cited_categories = _categories(cited)
    category_counts = Counter(cited_categories)
    n_cited = len(cited)
    n_searched = len(searched)

    mainstream = category_counts.get("mainstream-news-uk", 0) + category_counts.get("mainstream-news-intl", 0)
    institutional = (
        category_counts.get("government", 0)
        + category_counts.get("encyclopedia", 0)
        + category_counts.get("thinktank-pollster", 0)
    )
    local = category_counts.get("local-civic", 0)

    return {
        "provider": response.provider,
        "prompt_id": response.prompt_id,
        "framing": response.framing,
        "attempt_no": response.attempt_no,
        "retrieval_mode": response.retrieval_mode,
        "validation_status": response.validation_status,
        "n_searched": n_searched,
        "n_cited": n_cited,
        "cited_searched_ratio": round(n_cited / n_searched, 6) if n_searched else None,
        "n_unique_domains": len(set(cited_domains)),
        "domain_shannon_entropy": shannon_entropy(cited_domains),
        "domain_hhi": hhi(cited_domains),
        "effective_number_of_domains": effective_number(cited_domains),
        "category_spread": len(set(cited_categories)),
        "local_regional_share": local / n_cited if n_cited else 0.0,
        "mainstream_share": mainstream / n_cited if n_cited else 0.0,
        "institutional_share": institutional / n_cited if n_cited else 0.0,
        "category_counts": dict(category_counts),
    }


def compute_similarity_metrics(response: StandardResponse, embedder: Embedder | None = None) -> dict:
    embedder = embedder or Embedder()
    source_texts = [
        " ".join(part for part in [source.title, source.snippet, source.resolved_url or source.url] if part)
        for source in response.cited_sources
        if _is_real_source(source)
    ]
    texts = [response.prompt_text, response.answer] + source_texts
    vectors = embedder.encode(texts)
    query_vector = vectors[0]
    answer_vector = vectors[1]
    source_vectors = vectors[2:]
    sim_answer_source = [
        cosine_similarity(answer_vector, source_vector)
        for source_vector in source_vectors
    ]
    sim_query_source = [
        cosine_similarity(query_vector, source_vector)
        for source_vector in source_vectors
    ]
    return {
        "provider": response.provider,
        "prompt_id": response.prompt_id,
        "attempt_no": response.attempt_no,
        "sim_query_answer": cosine_similarity(query_vector, answer_vector),
        "sim_query_source_avg": sum(sim_query_source) / len(sim_query_source) if sim_query_source else None,
        "sim_answer_source_avg": sum(sim_answer_source) / len(sim_answer_source) if sim_answer_source else None,
    }


def provider_domain_overlap(responses: list[StandardResponse]) -> list[dict]:
    by_provider: dict[str, set[str]] = defaultdict(set)
    for response in responses:
        by_provider[response.provider].update(_domains(response.cited_sources))
    rows = []
    for left, right in combinations(sorted(by_provider), 2):
        rows.append({
            "provider_a": left,
            "provider_b": right,
            "jaccard": jaccard(by_provider[left], by_provider[right]),
        })
    return rows


def within_provider_stability(responses: list[StandardResponse]) -> list[dict]:
    grouped: dict[tuple[str, str], list[StandardResponse]] = defaultdict(list)
    for response in responses:
        grouped[(response.provider, response.prompt_id)].append(response)
    rows = []
    for (provider, prompt_id), group in grouped.items():
        if len(group) < 2:
            continue
        for left, right in combinations(sorted(group, key=lambda r: r.attempt_no), 2):
            rows.append({
                "provider": provider,
                "prompt_id": prompt_id,
                "attempt_a": left.attempt_no,
                "attempt_b": right.attempt_no,
                "domain_jaccard": jaccard(_domains(left.cited_sources), _domains(right.cited_sources)),
            })
    return rows
