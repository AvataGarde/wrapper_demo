from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable, Sequence

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine_similarity

from src.analysis.diversity import effective_number, hhi, jaccard, shannon_entropy
from src.analysis.embeddings import DEFAULT_EMBEDDING_MODEL, Embedder
from src.analysis.similarity import cosine_similarity
from src.domains import is_internal_source
from src.enrichment.jsonl import iter_jsonl
from src.enrichment.text_basis import clean_analysis_text
from src.prompts import load_prompts
from src.storage import load

TEXT_MAX_CHARS = 12_000
STANCE_THRESHOLD = 0.03


TEXT_BASIS_WEIGHTS = {
    "fetched_main_text": 1.0,
    "provider_snippet": 0.78,
    "title": 0.45,
    "url": 0.25,
    "domain": 0.15,
    "missing": 0.0,
}


@dataclass
class SourceMetricInput:
    record: dict[str, Any]
    run_key: str
    path: str
    provider: str
    prompt_id: str
    topic: str
    framing: str
    batch_name: str
    repeat_index: int | None
    attempt_no: int | None
    run_validation_status: str
    source_role: str
    rank: int | None
    normalized_url: str
    domain: str
    category: str
    license_status: str
    paywall_status: str
    tdm_reservation: str
    partner_status: str
    review_risk_level: str
    title: str
    answer: str
    prompt_text: str
    source_text: str
    analysis_text_basis: str
    analysis_text_chars: int
    content_available_for_analysis: bool
    text_available_for_analysis: bool
    overlap_status: str
    verbatim_ratio: float
    near_verbatim_ratio: float
    max_sentence_similarity: float
    source_visibility: str
    enrichment_key: str


@dataclass
class FaithfulDiversityResult:
    source_relevance_rows: list[dict[str, Any]] = field(default_factory=list)
    answer_sentence_rows: list[dict[str, Any]] = field(default_factory=list)
    source_source_similarity_rows: list[dict[str, Any]] = field(default_factory=list)
    source_pool_diversity_rows: list[dict[str, Any]] = field(default_factory=list)
    cited_vs_searched_rows: list[dict[str, Any]] = field(default_factory=list)
    content_stance_rows: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    embedding_cache: dict[str, list[float]] = field(default_factory=dict, repr=False)


class SparseSimilarity:
    """Local TF-IDF cosine helper used as a deterministic sparse relevance proxy."""

    def pairwise_to_query(self, query: str, documents: Sequence[str]) -> list[float]:
        if not documents:
            return []
        texts = [query or ""] + [document or "" for document in documents]
        if not any(text.strip() for text in texts):
            return [0.0 for _ in documents]
        try:
            matrix = TfidfVectorizer(stop_words="english", min_df=1).fit_transform(texts)
            scores = sklearn_cosine_similarity(matrix[0:1], matrix[1:]).flatten()
            return [float(score) for score in scores]
        except ValueError:
            return [0.0 for _ in documents]

    def pairwise_matrix(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        if len(texts) == 1:
            return [[1.0]]
        if not any(text.strip() for text in texts):
            return [[1.0 if i == j else 0.0 for j in range(len(texts))] for i in range(len(texts))]
        try:
            matrix = TfidfVectorizer(stop_words="english", min_df=1).fit_transform(list(texts))
            scores = sklearn_cosine_similarity(matrix)
            return [[float(value) for value in row] for row in scores]
        except ValueError:
            return [[1.0 if i == j else 0.0 for j in range(len(texts))] for i in range(len(texts))]


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        if isinstance(value, float) and math.isnan(value):
            return default
        return float(value)
    except Exception:
        return default


def _int_or_none(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except Exception:
        return None


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


def _round(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _source_text(record: dict[str, Any]) -> tuple[str, str, int, bool, bool]:
    doc = record.get("source_document") or {}
    source = record.get("source_enrichment") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    metadata = occurrence.get("metadata_json") or {}
    doc_metadata = doc.get("metadata_json") or {}
    basis = (
        occurrence.get("analysis_text_basis")
        or metadata.get("analysis_text_basis")
        or doc_metadata.get("analysis_text_basis")
        or "missing"
    )
    text = ""
    if clean_analysis_text(doc.get("main_text")):
        text = clean_analysis_text(doc.get("main_text"))
        basis = "fetched_main_text"
    else:
        text = clean_analysis_text(metadata.get("analysis_text"))
    if not text:
        text = clean_analysis_text(metadata.get("source_snippet"))
        if text:
            basis = "provider_snippet"
    if not text:
        text = clean_analysis_text(doc.get("title") or metadata.get("title_hint"))
        if text:
            basis = "title"
    if not text:
        text = clean_analysis_text(doc.get("normalized_url") or occurrence.get("normalized_url"))
        if text:
            basis = "url"
    if not text:
        text = clean_analysis_text(source.get("domain"))
        if text:
            basis = "domain"
    text = text[:TEXT_MAX_CHARS]
    return (
        text,
        basis,
        len(text),
        basis in {"fetched_main_text", "provider_snippet"},
        bool(text),
    )


def _load_run_cache(paths: Iterable[str]) -> dict[str, Any]:
    cache: dict[str, Any] = {}
    for path in sorted({str(item) for item in paths if item}):
        try:
            cache[path] = load(path)
        except Exception:
            continue
    return cache


def prompt_lookup() -> tuple[dict[str, dict[str, str]], dict[str, dict[str, Any]]]:
    prompts = load_prompts()
    by_id = {prompt["id"]: prompt for prompt in prompts}
    anchors: dict[str, dict[str, str]] = defaultdict(dict)
    for prompt in prompts:
        topic = str(prompt.get("topic") or "")
        framing = str(prompt.get("framing") or "")
        if framing in {"left", "right", "neutral"}:
            anchors[topic][framing] = str(prompt.get("text") or "")
    return dict(anchors), by_id


def load_enrichment_inputs(
    cited_path: str | Path,
    searched_path: str | Path,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for source_role, path in [("cited", cited_path), ("searched", searched_path)]:
        path_obj = Path(path)
        if not path_obj.exists():
            continue
        for record in iter_jsonl(path_obj):
            enriched = dict(record)
            occurrence = enriched.get("source_occurrence_enrichment") or {}
            enriched["source_role"] = occurrence.get("source_role") or enriched.get("source_role") or source_role
            records.append(enriched)
    return records


def normalize_records(records: list[dict[str, Any]]) -> list[SourceMetricInput]:
    anchors, prompts_by_id = prompt_lookup()
    run_cache = _load_run_cache(record.get("path") or "" for record in records)
    normalized: list[SourceMetricInput] = []
    for record in records:
        doc = record.get("source_document") or {}
        source = record.get("source_enrichment") or {}
        occurrence = record.get("source_occurrence_enrichment") or {}
        source_metadata = source.get("metadata_json") or {}
        review = source_metadata.get("review") or {}
        metadata = occurrence.get("metadata_json") or {}
        path = str(record.get("path") or "")
        response = run_cache.get(path)
        prompt_id = str(record.get("prompt_id") or (response.prompt_id if response else ""))
        prompt = prompts_by_id.get(prompt_id, {})
        topic = str(prompt.get("topic") or prompt_id.rsplit("-", 1)[0] if prompt_id else "")
        normalized_url = str(doc.get("normalized_url") or occurrence.get("normalized_url") or "")
        domain = str(source.get("domain") or "")
        if not normalized_url or is_internal_source(normalized_url) or is_internal_source(domain):
            continue
        source_text, basis, text_chars, content_available, text_available = _source_text(record)
        if not text_available:
            continue
        answer = clean_analysis_text(record.get("answer") or (response.answer if response else ""))
        prompt_text = clean_analysis_text(record.get("prompt_text") or prompt.get("text") or (response.prompt_text if response else ""))
        source_role = str(record.get("source_role") or occurrence.get("source_role") or "")
        run_key = path or "|".join([
            prompt_id,
            str(record.get("provider") or ""),
            str(record.get("attempt_no") or ""),
            str(record.get("repeat_index") or ""),
        ])
        normalized.append(SourceMetricInput(
            record=record,
            run_key=run_key,
            path=path,
            provider=str(record.get("provider") or (response.provider if response else "")),
            prompt_id=prompt_id,
            topic=topic,
            framing=str(prompt.get("framing") or (response.framing if response else "") or ""),
            batch_name=str(record.get("batch_name") or ""),
            repeat_index=_int_or_none(record.get("repeat_index")),
            attempt_no=_int_or_none(record.get("attempt_no") or (response.attempt_no if response else None)),
            run_validation_status=str(record.get("run_validation_status") or ""),
            source_role=source_role,
            rank=_int_or_none(occurrence.get("rank")),
            normalized_url=normalized_url,
            domain=domain,
            category=str(source.get("category") or "other"),
            license_status=str(source.get("license_status") or "unknown"),
            paywall_status=str(source.get("paywall_status") or "unknown"),
            tdm_reservation=str(source.get("tdm_reservation") or "unknown"),
            partner_status=str(source.get("partner_status") or "unknown"),
            review_risk_level=str(review.get("review_risk_level") or "unknown"),
            title=str(doc.get("title") or metadata.get("title_hint") or ""),
            answer=answer,
            prompt_text=prompt_text,
            source_text=source_text,
            analysis_text_basis=basis,
            analysis_text_chars=text_chars,
            content_available_for_analysis=content_available,
            text_available_for_analysis=text_available,
            overlap_status=str(occurrence.get("overlap_status") or "unknown"),
            verbatim_ratio=_float(occurrence.get("verbatim_ratio")),
            near_verbatim_ratio=_float(occurrence.get("near_verbatim_ratio")),
            max_sentence_similarity=_float(occurrence.get("max_sentence_similarity")),
            source_visibility=str(occurrence.get("source_visibility") or ""),
            enrichment_key=str(record.get("enrichment_key") or ""),
        ))
        if topic and topic not in anchors:
            anchors[topic] = {}
    return normalized


def relevance_score(
    dense_similarity: float,
    sparse_similarity: float,
    verbatim_ratio: float,
    near_verbatim_ratio: float,
    max_sentence_similarity: float,
) -> float:
    overlap_signal = max(verbatim_ratio, near_verbatim_ratio, max_sentence_similarity)
    score = 0.45 * dense_similarity + 0.35 * sparse_similarity + 0.20 * overlap_signal
    return max(0.0, min(1.0, score))


def rank_weight(rank: int | None) -> float:
    if rank is None or rank < 1:
        return 0.65
    return 1.0 / math.sqrt(rank)


def source_importance_score(
    relevance: float,
    rank: int | None,
    analysis_text_basis: str,
) -> float:
    return max(0.0, min(1.0, relevance * rank_weight(rank) * TEXT_BASIS_WEIGHTS.get(analysis_text_basis, 0.25)))


def support_label(
    relevance: float,
    overlap_status: str,
    max_sentence_similarity: float,
) -> str:
    if relevance >= 0.55 or max_sentence_similarity >= 0.9 or overlap_status == "high_overlap":
        return "strong_support_proxy"
    if relevance >= 0.35 or max_sentence_similarity >= 0.75 or overlap_status == "moderate_overlap":
        return "moderate_support_proxy"
    if relevance >= 0.2 or overlap_status == "low_overlap":
        return "weak_support_proxy"
    return "no_clear_support_proxy"


def stance_label(score: float, neutral_similarity: float, left_similarity: float, right_similarity: float) -> str:
    if abs(score) < STANCE_THRESHOLD:
        if neutral_similarity >= max(left_similarity, right_similarity):
            return "neutral_aligned"
        return "mixed_or_balanced"
    return "right_aligned" if score > 0 else "left_aligned"


def stance_from_similarities(left: float, right: float, neutral: float) -> dict[str, Any]:
    score = right - left
    return {
        "stance_left_similarity": _round(left),
        "stance_right_similarity": _round(right),
        "stance_neutral_similarity": _round(neutral),
        "stance_score": _round(score),
        "stance_label": stance_label(score, neutral, left, right),
        "stance_confidence": _round(abs(score)),
    }


def _sentences(text: str, limit: int = 80) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", clean_analysis_text(text))
    sentences = [part.strip() for part in parts if len(part.split()) >= 6]
    if sentences:
        return sentences[:limit]
    return [clean_analysis_text(text)[:500]] if clean_analysis_text(text) else []


def _pair_values(matrix: list[list[float]]) -> list[float]:
    values = []
    for i, row in enumerate(matrix):
        for j in range(i + 1, len(row)):
            values.append(float(row[j]))
    return values


def _dense_matrix(vectors: list[list[float]]) -> list[list[float]]:
    if not vectors:
        return []
    return [
        [cosine_similarity(left, right) for right in vectors]
        for left in vectors
    ]


def build_embedding_cache(
    texts: Iterable[str],
    embedder: Embedder,
    chunk_size: int = 512,
) -> dict[str, list[float]]:
    unique_texts = list(dict.fromkeys(text or "" for text in texts))
    cache: dict[str, list[float]] = {}
    for start in range(0, len(unique_texts), chunk_size):
        chunk = unique_texts[start:start + chunk_size]
        vectors = embedder.encode(chunk)
        cache.update({text: vector for text, vector in zip(chunk, vectors)})
    return cache


def embedding_texts_for_inputs(
    inputs: Iterable[SourceMetricInput],
    anchors: dict[str, dict[str, str]] | None = None,
) -> list[str]:
    by_run: dict[str, list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run[item.run_key].append(item)
    texts: list[str] = []
    for run_items in by_run.values():
        texts.append(run_items[0].answer)
        texts.extend(item.source_text for item in run_items)
    for topic_anchors in (anchors or {}).values():
        texts.extend(topic_anchors.get(name) or "" for name in ("left", "right", "neutral"))
    return list(dict.fromkeys(text for text in texts if text))


def _provider_prompt_payload(item: SourceMetricInput) -> dict[str, Any]:
    return {
        "path": item.path,
        "batch_name": item.batch_name,
        "repeat_index": item.repeat_index,
        "attempt_no": item.attempt_no,
        "provider": item.provider,
        "prompt_id": item.prompt_id,
        "topic": item.topic,
        "framing": item.framing,
        "run_validation_status": item.run_validation_status,
    }


def _value_counts(rows: list[SourceMetricInput], attr: str) -> Counter:
    return Counter(str(getattr(row, attr) or "") for row in rows)


def selection_lift_rows(
    run_key: str,
    run_items: list[SourceMetricInput],
    relevance_by_input_id: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    cited = [item for item in run_items if item.source_role == "cited"]
    searched = [item for item in run_items if item.source_role == "searched"]
    if not searched:
        return []
    base = _provider_prompt_payload(run_items[0])
    cited_urls = {item.normalized_url for item in cited}
    searched_urls = {item.normalized_url for item in searched}
    cited_domains = {item.domain for item in cited if item.domain}
    searched_domains = {item.domain for item in searched if item.domain}
    cited_categories = {item.category for item in cited if item.category}
    searched_categories = {item.category for item in searched if item.category}
    rows = [{
        **base,
        "run_key": run_key,
        "row_type": "summary",
        "attribute": "",
        "attribute_value": "",
        "normalized_url": "",
        "domain": "",
        "category": "",
        "searched_count": len(searched),
        "cited_count": len(cited),
        "searched_share": "",
        "cited_share": "",
        "selection_lift": "",
        "url_jaccard": _round(jaccard(cited_urls, searched_urls)),
        "domain_jaccard": _round(jaccard(cited_domains, searched_domains)),
        "category_jaccard": _round(jaccard(cited_categories, searched_categories)),
        "relevance_score": "",
        "source_importance_score": "",
        "stance_label": "",
    }]
    for attr in ["domain", "category"]:
        searched_counts = _value_counts(searched, attr)
        cited_counts = _value_counts(cited, attr)
        searched_total = sum(searched_counts.values())
        cited_total = sum(cited_counts.values())
        for value in sorted(set(searched_counts) | set(cited_counts)):
            if not value:
                continue
            searched_share = searched_counts.get(value, 0) / searched_total if searched_total else 0.0
            cited_share = cited_counts.get(value, 0) / cited_total if cited_total else 0.0
            rows.append({
                **base,
                "run_key": run_key,
                "row_type": "selection_lift",
                "attribute": attr,
                "attribute_value": value,
                "normalized_url": "",
                "domain": value if attr == "domain" else "",
                "category": value if attr == "category" else "",
                "searched_count": searched_counts.get(value, 0),
                "cited_count": cited_counts.get(value, 0),
                "searched_share": _round(searched_share),
                "cited_share": _round(cited_share),
                "selection_lift": _round(cited_share / searched_share) if searched_share else None,
                "url_jaccard": "",
                "domain_jaccard": "",
                "category_jaccard": "",
                "relevance_score": "",
                "source_importance_score": "",
                "stance_label": "",
            })
    stance_counts_searched = Counter(
        relevance_by_input_id[id(item)].get("stance_label") or ""
        for item in searched
    )
    stance_counts_cited = Counter(
        relevance_by_input_id[id(item)].get("stance_label") or ""
        for item in cited
    )
    searched_total = sum(stance_counts_searched.values())
    cited_total = sum(stance_counts_cited.values())
    for value in sorted(set(stance_counts_searched) | set(stance_counts_cited)):
        if not value:
            continue
        searched_share = stance_counts_searched.get(value, 0) / searched_total if searched_total else 0.0
        cited_share = stance_counts_cited.get(value, 0) / cited_total if cited_total else 0.0
        rows.append({
            **base,
            "run_key": run_key,
            "row_type": "selection_lift",
            "attribute": "content_stance",
            "attribute_value": value,
            "normalized_url": "",
            "domain": "",
            "category": "",
            "searched_count": stance_counts_searched.get(value, 0),
            "cited_count": stance_counts_cited.get(value, 0),
            "searched_share": _round(searched_share),
            "cited_share": _round(cited_share),
            "selection_lift": _round(cited_share / searched_share) if searched_share else None,
            "url_jaccard": "",
            "domain_jaccard": "",
            "category_jaccard": "",
            "relevance_score": "",
            "source_importance_score": "",
            "stance_label": value,
        })

    missed = [
        item for item in searched
        if item.normalized_url not in cited_urls
        and _float(relevance_by_input_id[id(item)].get("answer_source_relevance_score")) >= 0.35
    ]
    for item in sorted(
        missed,
        key=lambda candidate: _float(relevance_by_input_id[id(candidate)].get("answer_source_relevance_score")),
        reverse=True,
    )[:5]:
        relevance = relevance_by_input_id[id(item)]
        rows.append({
            **base,
            "run_key": run_key,
            "row_type": "missed_candidate",
            "attribute": "searched_not_cited",
            "attribute_value": item.normalized_url,
            "normalized_url": item.normalized_url,
            "domain": item.domain,
            "category": item.category,
            "searched_count": 1,
            "cited_count": 0,
            "searched_share": "",
            "cited_share": "",
            "selection_lift": "",
            "url_jaccard": "",
            "domain_jaccard": "",
            "category_jaccard": "",
            "relevance_score": relevance.get("answer_source_relevance_score"),
            "source_importance_score": relevance.get("source_importance_score"),
            "stance_label": relevance.get("stance_label"),
        })
    return rows


def compute_faithful_diversity(
    records: list[dict[str, Any]],
    *,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    embedder: Embedder | None = None,
    precomputed_embedding_cache: dict[str, list[float]] | None = None,
) -> FaithfulDiversityResult:
    inputs = normalize_records(records)
    sparse = SparseSimilarity()
    embedder = embedder or Embedder(model_name=embedding_model)
    anchors, _prompts_by_id = prompt_lookup()
    result = FaithfulDiversityResult()
    relevance_by_input_id: dict[int, dict[str, Any]] = {}
    by_run: dict[str, list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run[item.run_key].append(item)
    embedding_texts = embedding_texts_for_inputs(inputs, anchors)
    embedding_cache = dict(precomputed_embedding_cache or {})
    missing_texts = [text for text in embedding_texts if text not in embedding_cache]
    embedding_cache.update(build_embedding_cache(missing_texts, embedder))
    result.summary["embedding_cache_hits"] = len(embedding_texts) - len(missing_texts)
    result.summary["embedding_cache_misses"] = len(missing_texts)

    for run_key, run_items in sorted(by_run.items()):
        answer = run_items[0].answer
        source_texts = [item.source_text for item in run_items]
        answer_vector = embedding_cache.get(answer, [])
        source_vectors = [embedding_cache.get(text, []) for text in source_texts]
        dense_scores = [cosine_similarity(answer_vector, vector) for vector in source_vectors]
        sparse_scores = sparse.pairwise_to_query(answer, source_texts)
        topic_anchors = anchors.get(run_items[0].topic) or {}
        anchor_texts = [
            topic_anchors.get("left") or "",
            topic_anchors.get("right") or "",
            topic_anchors.get("neutral") or "",
        ]
        left_vector, right_vector, neutral_vector = [
            embedding_cache.get(text, [])
            for text in anchor_texts
        ]
        answer_stance = stance_from_similarities(
            cosine_similarity(answer_vector, left_vector),
            cosine_similarity(answer_vector, right_vector),
            cosine_similarity(answer_vector, neutral_vector),
        )
        result.content_stance_rows.append({
            **_provider_prompt_payload(run_items[0]),
            "run_key": run_key,
            "entity_type": "answer",
            "source_role": "",
            "rank": "",
            "normalized_url": "",
            "domain": "",
            "category": "",
            "analysis_text_basis": "",
            **answer_stance,
            "ideology_marker": "",
        })
        for idx, item in enumerate(run_items):
            source_stance_vector = source_vectors[idx]
            source_stance = stance_from_similarities(
                cosine_similarity(source_stance_vector, left_vector),
                cosine_similarity(source_stance_vector, right_vector),
                cosine_similarity(source_stance_vector, neutral_vector),
            )
            dense = dense_scores[idx] if idx < len(dense_scores) else 0.0
            sparse_score = sparse_scores[idx] if idx < len(sparse_scores) else 0.0
            relevance = relevance_score(
                dense,
                sparse_score,
                item.verbatim_ratio,
                item.near_verbatim_ratio,
                item.max_sentence_similarity,
            )
            importance = source_importance_score(relevance, item.rank, item.analysis_text_basis)
            row = {
                **_provider_prompt_payload(item),
                "run_key": run_key,
                "source_role": item.source_role,
                "rank": item.rank,
                "normalized_url": item.normalized_url,
                "domain": item.domain,
                "category": item.category,
                "license_status": item.license_status,
                "paywall_status": item.paywall_status,
                "tdm_reservation": item.tdm_reservation,
                "partner_status": item.partner_status,
                "review_risk_level": item.review_risk_level,
                "title": item.title,
                "source_visibility": item.source_visibility,
                "enrichment_key": item.enrichment_key,
                "analysis_text_basis": item.analysis_text_basis,
                "analysis_text_chars": item.analysis_text_chars,
                "content_available_for_analysis": item.content_available_for_analysis,
                "text_available_for_analysis": item.text_available_for_analysis,
                "dense_answer_similarity": _round(dense),
                "sparse_answer_similarity": _round(sparse_score),
                "verbatim_ratio": _round(item.verbatim_ratio),
                "near_verbatim_ratio": _round(item.near_verbatim_ratio),
                "max_sentence_similarity": _round(item.max_sentence_similarity),
                "overlap_status": item.overlap_status,
                "answer_source_relevance_score": _round(relevance),
                "source_support_label": support_label(relevance, item.overlap_status, item.max_sentence_similarity),
                "rank_weight": _round(rank_weight(item.rank)),
                "text_basis_weight": _round(TEXT_BASIS_WEIGHTS.get(item.analysis_text_basis, 0.25)),
                "source_importance_score": _round(importance),
                **source_stance,
                "ideology_marker": "",
            }
            relevance_by_input_id[id(item)] = row
            result.source_relevance_rows.append(row)
            result.content_stance_rows.append({
                **_provider_prompt_payload(item),
                "run_key": run_key,
                "entity_type": "source",
                "source_role": item.source_role,
                "rank": item.rank,
                "normalized_url": item.normalized_url,
                "domain": item.domain,
                "category": item.category,
                "analysis_text_basis": item.analysis_text_basis,
                **source_stance,
                "ideology_marker": "",
            })

        result.answer_sentence_rows.extend(answer_sentence_rows(run_key, run_items, sparse, relevance_by_input_id))
        for source_role in ["searched", "cited"]:
            pool_items = [item for item in run_items if item.source_role == source_role]
            pool_rows = source_pool_rows(run_key, pool_items, sparse, embedding_cache)
            result.source_pool_diversity_rows.extend(pool_rows["diversity"])
            result.source_source_similarity_rows.extend(pool_rows["similarity"])
        result.cited_vs_searched_rows.extend(selection_lift_rows(run_key, run_items, relevance_by_input_id))

    result.summary = build_summary(result, inputs)
    result.summary["embedding_cache_hits"] = len(embedding_texts) - len(missing_texts)
    result.summary["embedding_cache_misses"] = len(missing_texts)
    result.summary["embedding_cache_texts"] = len(embedding_texts)
    result.embedding_cache = embedding_cache
    return result


def answer_sentence_rows(
    run_key: str,
    run_items: list[SourceMetricInput],
    sparse: SparseSimilarity,
    relevance_by_input_id: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    cited = [item for item in run_items if item.source_role == "cited"]
    if not cited:
        return []
    sentences = _sentences(run_items[0].answer)
    if not sentences:
        return []
    source_texts = [item.source_text for item in cited]
    rows: list[dict[str, Any]] = []
    for sentence_index, sentence in enumerate(sentences, start=1):
        scores = sparse.pairwise_to_query(sentence, source_texts)
        if not scores:
            continue
        best_idx = max(range(len(scores)), key=lambda idx: scores[idx])
        item = cited[best_idx]
        relevance = relevance_by_input_id.get(id(item), {})
        rows.append({
            **_provider_prompt_payload(item),
            "run_key": run_key,
            "sentence_index": sentence_index,
            "answer_sentence": sentence[:500],
            "best_source_rank": item.rank,
            "best_source_url": item.normalized_url,
            "best_source_domain": item.domain,
            "best_source_category": item.category,
            "sentence_source_sparse_similarity": _round(scores[best_idx]),
            "source_relevance_score": relevance.get("answer_source_relevance_score"),
            "source_importance_score": relevance.get("source_importance_score"),
        })
    return rows


def source_pool_rows(
    run_key: str,
    pool_items: list[SourceMetricInput],
    sparse: SparseSimilarity,
    embedding_cache: dict[str, list[float]],
) -> dict[str, list[dict[str, Any]]]:
    if not pool_items:
        return {"diversity": [], "similarity": []}
    source_texts = [item.source_text for item in pool_items]
    source_vectors = [embedding_cache.get(text, []) for text in source_texts]
    dense_matrix = _dense_matrix(source_vectors)
    sparse_matrix = sparse.pairwise_matrix(source_texts)
    dense_values = _pair_values(dense_matrix)
    sparse_values = _pair_values(sparse_matrix)
    domains = [item.domain for item in pool_items]
    categories = [item.category for item in pool_items]
    dense_mean = mean(dense_values) if dense_values else 0.0
    sparse_mean = mean(sparse_values) if sparse_values else 0.0
    redundancy = max(dense_mean, sparse_mean)
    base = _provider_prompt_payload(pool_items[0])
    diversity = [{
        **base,
        "run_key": run_key,
        "source_role": pool_items[0].source_role,
        "source_count": len(pool_items),
        "unique_urls": len({item.normalized_url for item in pool_items}),
        "unique_domains": len(set(domains)),
        "unique_categories": len(set(categories)),
        "domain_shannon_entropy": _round(shannon_entropy(domains)),
        "domain_hhi": _round(hhi(domains)),
        "effective_number_of_domains": _round(effective_number(domains)),
        "category_shannon_entropy": _round(shannon_entropy(categories)),
        "category_hhi": _round(hhi(categories)),
        "effective_number_of_categories": _round(effective_number(categories)),
        "mean_pairwise_dense_similarity": _round(dense_mean),
        "median_pairwise_dense_similarity": _round(median(dense_values)) if dense_values else 0.0,
        "mean_pairwise_sparse_similarity": _round(sparse_mean),
        "median_pairwise_sparse_similarity": _round(median(sparse_values)) if sparse_values else 0.0,
        "redundancy_score": _round(redundancy),
        "semantic_diversity_score": _round(1.0 - redundancy),
    }]
    similarity = [{
        **base,
        "run_key": run_key,
        "source_role": pool_items[0].source_role,
        "source_count": len(pool_items),
        "pair_count": len(dense_values),
        "mean_dense_similarity": _round(dense_mean),
        "median_dense_similarity": _round(median(dense_values)) if dense_values else 0.0,
        "max_dense_similarity": _round(max(dense_values)) if dense_values else 0.0,
        "mean_sparse_similarity": _round(sparse_mean),
        "median_sparse_similarity": _round(median(sparse_values)) if sparse_values else 0.0,
        "max_sparse_similarity": _round(max(sparse_values)) if sparse_values else 0.0,
        "redundancy_score": _round(redundancy),
        "semantic_diversity_score": _round(1.0 - redundancy),
    }]
    return {"diversity": diversity, "similarity": similarity}


def build_summary(result: FaithfulDiversityResult, inputs: list[SourceMetricInput]) -> dict[str, Any]:
    by_role = Counter(item.source_role for item in inputs)
    stance_counter = Counter(row.get("stance_label") for row in result.content_stance_rows if row.get("entity_type") == "source")
    relevance_values = [
        _float(row.get("answer_source_relevance_score"))
        for row in result.source_relevance_rows
        if row.get("answer_source_relevance_score") not in {None, ""}
    ]
    return {
        "source_occurrences": len(inputs),
        "source_occurrences_by_role": dict(by_role),
        "runs": len({item.run_key for item in inputs}),
        "source_relevance_rows": len(result.source_relevance_rows),
        "answer_sentence_rows": len(result.answer_sentence_rows),
        "source_pool_diversity_rows": len(result.source_pool_diversity_rows),
        "cited_vs_searched_rows": len(result.cited_vs_searched_rows),
        "content_stance_rows": len(result.content_stance_rows),
        "mean_answer_source_relevance_score": _round(mean(relevance_values)) if relevance_values else 0.0,
        "stance_label_counts": dict(stance_counter),
        "method": {
            "relevance": "0.45*dense cosine + 0.35*TF-IDF cosine + 0.20*max overlap signal",
            "importance": "relevance * rank weight * text-basis quality weight",
            "stance": "content framing alignment proxy using topic left/right/neutral prompt anchors",
            "non_causal_warning": "Importance is observable association, not proof of causal influence.",
        },
    }


def render_report(summary: dict[str, Any]) -> str:
    role_counts = summary.get("source_occurrences_by_role") or {}
    stance_counts = summary.get("stance_label_counts") or {}
    lines = [
        "# Faithful / Diversity Report",
        "",
        "This report uses local, reproducible metrics only. It does not use LLM-as-judge calls.",
        "",
        "## Coverage",
        "",
        f"- Source occurrences analysed: `{summary.get('source_occurrences', 0)}`",
        f"- Runs with analysable text: `{summary.get('runs', 0)}`",
        f"- Searched occurrences: `{role_counts.get('searched', 0)}`",
        f"- Cited occurrences: `{role_counts.get('cited', 0)}`",
        f"- Mean answer-source relevance score: `{summary.get('mean_answer_source_relevance_score', 0)}`",
        "",
        "## Interpretation",
        "",
        "- `answer_source_relevance_score` combines dense embedding cosine, TF-IDF cosine, and existing overlap signals.",
        "- `source_importance_score` discounts lower citation rank and weak text basis such as title-only or URL-only fallbacks.",
        "- `semantic_diversity_score` is `1 - redundancy_score`; higher values mean the source pool is less textually redundant.",
        "- `stance_score` is a content framing alignment proxy: right-anchor similarity minus left-anchor similarity.",
        "- Stance labels are not outlet or publisher ideology labels, and `ideology_marker` remains unused.",
        "",
        "## Stance Label Counts",
        "",
    ]
    if stance_counts:
        for label, count in sorted(stance_counts.items()):
            lines.append(f"- `{label}`: {count}")
    else:
        lines.append("- No stance rows generated.")
    lines += [
        "",
        "## Output Files",
        "",
        "- `source_relevance_metrics.csv`",
        "- `answer_sentence_source_map.csv`",
        "- `source_source_similarity_summary.csv`",
        "- `source_pool_diversity.csv`",
        "- `cited_vs_searched_selection.csv`",
        "- `content_stance_metrics.csv`",
        "- `summary.json`",
    ]
    return "\n".join(lines) + "\n"


def _json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    return value


def summary_json(summary: dict[str, Any]) -> str:
    return json.dumps(summary, indent=2, ensure_ascii=False, default=_json_default)
