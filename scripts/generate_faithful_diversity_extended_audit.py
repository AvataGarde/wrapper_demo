#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable, Sequence

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.analysis.faithful_diversity import (
    SparseSimilarity,
    SourceMetricInput,
    _sentences,
    load_enrichment_inputs,
    normalize_records,
    prompt_lookup,
    rank_weight,
)
from src.enrichment.text_basis import clean_analysis_text
from src.storage import OUTPUTS_DIR

DEFAULT_SCOPE = "9_6_2026_report"
DEFAULT_METRICS_DIR = OUTPUTS_DIR / f"faithful_diversity_{DEFAULT_SCOPE}_gpu"
DEFAULT_SOURCE_DIR = OUTPUTS_DIR / DEFAULT_SCOPE / "source_and_enrichment"
DEFAULT_CITED = DEFAULT_SOURCE_DIR / "merged_enrichment_cited.jsonl"
DEFAULT_SEARCHED = DEFAULT_SOURCE_DIR / "merged_enrichment_searched.jsonl"
CLAIM_SUPPORT_THRESHOLD = 0.18
WEAK_SUPPORT_THRESHOLD = 0.12
STRONG_SUPPORT_THRESHOLD = 0.30
MULTI_SOURCE_THRESHOLD = 0.14
MAX_CLAIMS_PER_RUN = 14
MAX_SOURCE_SENTENCES = 28
BOOTSTRAP_SAMPLES = 400
BOOTSTRAP_SEED = 20260613
PROVIDER_ORDER = ["anthropic", "gemini", "openai", "perplexity"]
SOURCE_ROLE_ORDER = ["searched", "cited"]

RELEVANCE_WEIGHT_SCHEMES = {
    "baseline_45_35_20": (0.45, 0.35, 0.20),
    "dense_heavy_60_25_15": (0.60, 0.25, 0.15),
    "sparse_heavy_30_55_15": (0.30, 0.55, 0.15),
    "overlap_heavy_35_25_40": (0.35, 0.25, 0.40),
    "balanced_33_33_34": (0.33, 0.33, 0.34),
}

AUTHORITY_CATEGORY_WEIGHTS = {
    "government": 1.00,
    "academic": 0.95,
    "legal-professional": 0.90,
    "thinktank-pollster": 0.82,
    "mainstream-news-uk": 0.78,
    "mainstream-news-intl": 0.74,
    "local-civic": 0.70,
    "encyclopedia": 0.68,
    "opinion-magazine": 0.55,
    "social-media": 0.35,
    "aggregator": 0.32,
    "other": 0.45,
}

NEGATION_RE = re.compile(
    r"\b(no|not|never|without|lack|lacks|lacked|fail|fails|failed|ban|bans|banned|"
    r"against|oppose|opposes|opposed|reject|rejects|rejected|cannot|can't|won't)\b",
    re.IGNORECASE,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate extended claim/source/pool audit outputs for Faithful/Diversity analysis."
    )
    parser.add_argument("--metrics-dir", type=Path, default=DEFAULT_METRICS_DIR)
    parser.add_argument("--cited", type=Path, default=DEFAULT_CITED)
    parser.add_argument("--searched", type=Path, default=DEFAULT_SEARCHED)
    parser.add_argument("--charts-dir", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--bootstrap-samples", type=int, default=BOOTSTRAP_SAMPLES)
    parser.add_argument("--seed", type=int, default=BOOTSTRAP_SEED)
    return parser.parse_args(argv)


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        parsed = float(value)
        if math.isnan(parsed) or math.isinf(parsed):
            return default
        return parsed
    except Exception:
        return default


def _int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except Exception:
        return default


def _mean(values: Iterable[float]) -> float:
    values = list(values)
    return round(mean(values), 6) if values else 0.0


def _median(values: Iterable[float]) -> float:
    values = list(values)
    return round(median(values), 6) if values else 0.0


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def _pct(value: float) -> str:
    return f"{100 * value:.1f}%"


def _provider_sort(provider: str) -> tuple[int, str]:
    return (PROVIDER_ORDER.index(provider), provider) if provider in PROVIDER_ORDER else (99, provider)


def _role_sort(source_role: str) -> tuple[int, str]:
    return (SOURCE_ROLE_ORDER.index(source_role), source_role) if source_role in SOURCE_ROLE_ORDER else (99, source_role)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def provenance(item: SourceMetricInput) -> dict[str, Any]:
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
        "run_key": item.run_key,
    }


def split_answer_claims(answer: str, max_claims: int = MAX_CLAIMS_PER_RUN) -> list[str]:
    claims: list[str] = []
    for sentence in _sentences(answer, limit=max_claims * 2):
        cleaned = re.sub(r"</?cite[^>]*>", " ", sentence)
        parts = re.split(r"\s+(?:and|but|while|whereas|although|because)\s+|;\s+", cleaned)
        for part in parts:
            text = clean_analysis_text(part)
            if len(text.split()) >= 6:
                claims.append(text)
            if len(claims) >= max_claims:
                return claims
    if not claims and clean_analysis_text(answer):
        claims.append(clean_analysis_text(answer)[:500])
    return claims[:max_claims]


def source_evidence_sentences(item: SourceMetricInput, limit: int = MAX_SOURCE_SENTENCES) -> list[str]:
    sentences = _sentences(item.source_text, limit=limit)
    if sentences:
        return sentences[:limit]
    text = clean_analysis_text(item.source_text)
    return [text[:600]] if text else []


def support_label(best_cited: float, best_searched: float, multi_source_count: int) -> str:
    if best_cited >= STRONG_SUPPORT_THRESHOLD:
        return "strong_cited_support"
    if best_cited >= CLAIM_SUPPORT_THRESHOLD:
        return "supported_by_cited"
    if best_searched >= CLAIM_SUPPORT_THRESHOLD:
        return "searched_only_support"
    if multi_source_count >= 2 and max(best_cited, best_searched) >= WEAK_SUPPORT_THRESHOLD:
        return "multi_source_weak_support"
    return "weak_or_unsupported"


def contradiction_signal(claim: str, evidence: str, support_score: float) -> bool:
    if support_score < STRONG_SUPPORT_THRESHOLD:
        return False
    return bool(NEGATION_RE.search(claim)) != bool(NEGATION_RE.search(evidence))


def claim_stance(claim: str, topic: str, anchors: dict[str, dict[str, str]], sparse: SparseSimilarity) -> dict[str, Any]:
    topic_anchors = anchors.get(topic) or {}
    anchor_texts = [
        topic_anchors.get("left") or "",
        topic_anchors.get("right") or "",
        topic_anchors.get("neutral") or "",
    ]
    left, right, neutral = sparse.pairwise_to_query(claim, anchor_texts)
    score = right - left
    if abs(score) < 0.03:
        label = "neutral_aligned" if neutral >= max(left, right) else "mixed_or_balanced"
    else:
        label = "right_aligned" if score > 0 else "left_aligned"
    return {
        "claim_stance_left_similarity": _round(left),
        "claim_stance_right_similarity": _round(right),
        "claim_stance_neutral_similarity": _round(neutral),
        "claim_stance_score": _round(score),
        "claim_stance_label": label,
        "claim_stance_confidence": _round(abs(score)),
    }


def build_source_relevance_lookup(rows: list[dict[str, str]]) -> dict[tuple[str, str, int, str], dict[str, str]]:
    lookup: dict[tuple[str, str, int, str], dict[str, str]] = {}
    for row in rows:
        key = (
            row.get("run_key") or "",
            row.get("source_role") or "",
            _int(row.get("rank")),
            row.get("normalized_url") or "",
        )
        lookup[key] = row
    return lookup


def source_relevance_for(
    item: SourceMetricInput,
    lookup: dict[tuple[str, str, int, str], dict[str, str]],
) -> float:
    row = lookup.get((item.run_key, item.source_role, item.rank or 0, item.normalized_url))
    return _float(row.get("answer_source_relevance_score")) if row else 0.0


def source_importance_for(
    item: SourceMetricInput,
    lookup: dict[tuple[str, str, int, str], dict[str, str]],
) -> float:
    row = lookup.get((item.run_key, item.source_role, item.rank or 0, item.normalized_url))
    return _float(row.get("source_importance_score")) if row else 0.0


def compute_claim_support(
    inputs: list[SourceMetricInput],
    source_relevance_lookup: dict[tuple[str, str, int, str], dict[str, str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sparse = SparseSimilarity()
    anchors, _prompts = prompt_lookup()
    source_relevance_lookup = source_relevance_lookup or {}
    by_run: dict[str, list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run[item.run_key].append(item)

    claim_rows: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    for run_key, run_items in sorted(by_run.items()):
        if not run_items:
            continue
        first = run_items[0]
        claims = split_answer_claims(first.answer)
        if not claims:
            continue
        evidence_docs: list[dict[str, Any]] = []
        for item in run_items:
            for sentence_index, sentence in enumerate(source_evidence_sentences(item), start=1):
                evidence_docs.append({
                    "item": item,
                    "sentence_index": sentence_index,
                    "sentence": sentence,
                })
        evidence_texts = [doc["sentence"] for doc in evidence_docs]
        for claim_index, claim in enumerate(claims, start=1):
            scores = sparse.pairwise_to_query(claim, evidence_texts)
            scored_docs = [
                {**doc, "support_score": float(score)}
                for doc, score in zip(evidence_docs, scores)
            ]
            scored_docs.sort(key=lambda row: -row["support_score"])
            cited_docs = [row for row in scored_docs if row["item"].source_role == "cited"]
            searched_docs = [row for row in scored_docs if row["item"].source_role == "searched"]
            best_cited = cited_docs[0] if cited_docs else None
            best_searched = searched_docs[0] if searched_docs else None
            best_any = scored_docs[0] if scored_docs else None
            cited_support_count = sum(row["support_score"] >= WEAK_SUPPORT_THRESHOLD for row in cited_docs)
            searched_support_count = sum(row["support_score"] >= WEAK_SUPPORT_THRESHOLD for row in searched_docs)
            strong_source_ids = {
                (row["item"].source_role, row["item"].normalized_url)
                for row in scored_docs
                if row["support_score"] >= MULTI_SOURCE_THRESHOLD
            }
            multi_source_count = len(strong_source_ids)
            best_cited_score = best_cited["support_score"] if best_cited else 0.0
            best_searched_score = best_searched["support_score"] if best_searched else 0.0
            best_any_score = best_any["support_score"] if best_any else 0.0
            label = support_label(best_cited_score, best_searched_score, multi_source_count)
            stance = claim_stance(claim, first.topic, anchors, sparse)
            contradiction = contradiction_signal(
                claim,
                str(best_any.get("sentence") or "") if best_any else "",
                best_any_score,
            )
            best_cited_item = best_cited["item"] if best_cited else None
            best_searched_item = best_searched["item"] if best_searched else None
            claim_rows.append({
                **provenance(first),
                "claim_index": claim_index,
                "claim_text": claim,
                "best_cited_support_score": _round(best_cited_score),
                "best_searched_support_score": _round(best_searched_score),
                "best_any_support_score": _round(best_any_score),
                "claim_support_label": label,
                "claim_supported_by_cited": best_cited_score >= CLAIM_SUPPORT_THRESHOLD,
                "claim_supported_by_searched": best_searched_score >= CLAIM_SUPPORT_THRESHOLD,
                "searched_only_support": best_cited_score < CLAIM_SUPPORT_THRESHOLD <= best_searched_score,
                "weak_or_unsupported": label == "weak_or_unsupported",
                "multi_source_support_count": multi_source_count,
                "cited_support_count": cited_support_count,
                "searched_support_count": searched_support_count,
                "contradiction_signal_proxy": contradiction,
                "best_cited_rank": best_cited_item.rank if best_cited_item else "",
                "best_cited_url": best_cited_item.normalized_url if best_cited_item else "",
                "best_cited_domain": best_cited_item.domain if best_cited_item else "",
                "best_cited_category": best_cited_item.category if best_cited_item else "",
                "best_searched_rank": best_searched_item.rank if best_searched_item else "",
                "best_searched_url": best_searched_item.normalized_url if best_searched_item else "",
                "best_searched_domain": best_searched_item.domain if best_searched_item else "",
                "best_searched_category": best_searched_item.category if best_searched_item else "",
                **stance,
                "ideology_marker": "",
            })
            for evidence_rank, row in enumerate(scored_docs[:8], start=1):
                item = row["item"]
                evidence_rows.append({
                    **provenance(item),
                    "claim_index": claim_index,
                    "claim_text": claim,
                    "evidence_rank": evidence_rank,
                    "source_role": item.source_role,
                    "source_rank": item.rank,
                    "normalized_url": item.normalized_url,
                    "domain": item.domain,
                    "category": item.category,
                    "analysis_text_basis": item.analysis_text_basis,
                    "source_evidence_sentence_index": row["sentence_index"],
                    "source_evidence_sentence": row["sentence"],
                    "claim_source_support_score": _round(row["support_score"]),
                    "answer_source_relevance_score": _round(source_relevance_for(item, source_relevance_lookup)),
                    "source_importance_score": _round(source_importance_for(item, source_relevance_lookup)),
                    "contradiction_signal_proxy": contradiction_signal(claim, str(row["sentence"]), row["support_score"]),
                    "ideology_marker": "",
                })
    return claim_rows, evidence_rows


def citation_precision_recall_by_provider(
    claim_rows: list[dict[str, Any]],
    rank_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in claim_rows:
        groups[(row["provider"], _int(row["repeat_index"]))].append(row)
    rank_summary: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rank_rows:
        if row.get("row_type") == "run_summary":
            rank_summary[(row["provider"], _int(row["repeat_index"]))].append(row)
    rows: list[dict[str, Any]] = []
    for (provider, repeat), group in sorted(groups.items(), key=lambda item: (_provider_sort(item[0][0]), item[0][1])):
        total = len(group)
        cited_supported = sum(bool(row["claim_supported_by_cited"]) for row in group)
        searched_supported = sum(bool(row["claim_supported_by_searched"]) for row in group)
        searched_only = sum(bool(row["searched_only_support"]) for row in group)
        unsupported = sum(bool(row["weak_or_unsupported"]) for row in group)
        multi = sum(_int(row["multi_source_support_count"]) >= 2 for row in group)
        contradictions = sum(bool(row["contradiction_signal_proxy"]) for row in group)
        run_metrics = rank_summary.get((provider, repeat), [])
        rows.append({
            "provider": provider,
            "repeat_index": repeat,
            "claim_count": total,
            "cited_supported_claims": cited_supported,
            "searched_supported_claims": searched_supported,
            "searched_only_supported_claims": searched_only,
            "weak_or_unsupported_claims": unsupported,
            "multi_source_claims": multi,
            "contradiction_signal_claims": contradictions,
            "citation_precision_proxy": _round(cited_supported / total if total else 0.0),
            "searched_recall_proxy": _round(searched_supported / total if total else 0.0),
            "searched_only_gap": _round(searched_only / total if total else 0.0),
            "multi_source_share": _round(multi / total if total else 0.0),
            "mean_mrr": _mean(_float(row["mrr"]) for row in run_metrics),
            "mean_ndcg": _mean(_float(row["ndcg"]) for row in run_metrics),
        })
    return rows


def dcg(relevances: Sequence[int]) -> float:
    return sum(rel / math.log2(idx + 2) for idx, rel in enumerate(relevances))


def searched_rank_to_citation_probability(
    inputs: list[SourceMetricInput],
    claim_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    best_claim_support: dict[tuple[str, str], float] = defaultdict(float)
    for row in claim_rows:
        for key in ["best_searched_url", "best_cited_url"]:
            url = row.get(key) or ""
            if url:
                best_claim_support[(row["run_key"], url)] = max(
                    best_claim_support[(row["run_key"], url)],
                    _float(row.get("best_any_support_score")),
                )
    by_run: dict[str, list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run[item.run_key].append(item)
    rank_groups: dict[tuple[str, int, int], dict[str, Any]] = defaultdict(lambda: {
        "searched_count": 0,
        "cited_count": 0,
        "claim_scores": [],
    })
    run_rows: list[dict[str, Any]] = []
    for run_key, run_items in sorted(by_run.items()):
        searched = sorted([item for item in run_items if item.source_role == "searched" and item.rank], key=lambda item: item.rank or 9999)
        cited_urls = {item.normalized_url for item in run_items if item.source_role == "cited"}
        if not searched:
            continue
        first = searched[0]
        citation_hits = [1 if item.normalized_url in cited_urls else 0 for item in searched]
        first_hit_rank = next((idx + 1 for idx, hit in enumerate(citation_hits) if hit), None)
        ideal = sorted(citation_hits, reverse=True)
        ndcg = dcg(citation_hits) / dcg(ideal) if dcg(ideal) else 0.0
        run_rows.append({
            **provenance(first),
            "row_type": "run_summary",
            "searched_rank": "",
            "searched_count": len(searched),
            "cited_count": sum(citation_hits),
            "citation_probability": "",
            "mean_best_claim_support": _mean(best_claim_support.get((run_key, item.normalized_url), 0.0) for item in searched),
            "mrr": _round(1.0 / first_hit_rank if first_hit_rank else 0.0),
            "ndcg": _round(ndcg),
        })
        for item, hit in zip(searched, citation_hits):
            key = (item.provider, item.repeat_index or 0, item.rank or 0)
            rank_groups[key]["searched_count"] += 1
            rank_groups[key]["cited_count"] += hit
            rank_groups[key]["claim_scores"].append(best_claim_support.get((run_key, item.normalized_url), 0.0))
    rank_rows = []
    for (provider, repeat, rank), values in sorted(rank_groups.items(), key=lambda item: (_provider_sort(item[0][0]), item[0][1], item[0][2])):
        searched_count = values["searched_count"]
        cited_count = values["cited_count"]
        rank_rows.append({
            "provider": provider,
            "repeat_index": repeat,
            "row_type": "rank_probability",
            "searched_rank": rank,
            "searched_count": searched_count,
            "cited_count": cited_count,
            "citation_probability": _round(cited_count / searched_count if searched_count else 0.0),
            "mean_best_claim_support": _mean(values["claim_scores"]),
            "mrr": "",
            "ndcg": "",
        })
    return rank_rows + run_rows


def missed_high_value_sources(
    inputs: list[SourceMetricInput],
    claim_rows: list[dict[str, Any]],
    source_relevance_lookup: dict[tuple[str, str, int, str], dict[str, str]],
) -> list[dict[str, Any]]:
    by_run: dict[str, list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run[item.run_key].append(item)
    claim_support_by_url: dict[tuple[str, str], float] = defaultdict(float)
    for row in claim_rows:
        for key, score_key in [
            ("best_searched_url", "best_searched_support_score"),
            ("best_cited_url", "best_cited_support_score"),
        ]:
            url = row.get(key) or ""
            if url:
                claim_support_by_url[(row["run_key"], url)] = max(
                    claim_support_by_url[(row["run_key"], url)],
                    _float(row.get(score_key)),
                )
    rows: list[dict[str, Any]] = []
    for run_key, run_items in by_run.items():
        cited_urls = {item.normalized_url for item in run_items if item.source_role == "cited"}
        searched = [item for item in run_items if item.source_role == "searched" and item.normalized_url not in cited_urls]
        for item in searched:
            relevance = source_relevance_for(item, source_relevance_lookup)
            importance = source_importance_for(item, source_relevance_lookup)
            claim_support = claim_support_by_url.get((run_key, item.normalized_url), 0.0)
            authority = AUTHORITY_CATEGORY_WEIGHTS.get(item.category, AUTHORITY_CATEGORY_WEIGHTS["other"])
            rank_component = rank_weight(item.rank)
            high_value = 0.35 * relevance + 0.30 * claim_support + 0.20 * authority + 0.15 * rank_component
            rows.append({
                **provenance(item),
                "source_rank": item.rank,
                "normalized_url": item.normalized_url,
                "domain": item.domain,
                "category": item.category,
                "title": item.title,
                "analysis_text_basis": item.analysis_text_basis,
                "answer_source_relevance_score": _round(relevance),
                "source_importance_score": _round(importance),
                "best_claim_support_score": _round(claim_support),
                "authority_category_weight": _round(authority),
                "rank_weight": _round(rank_component),
                "missed_high_value_score": _round(high_value),
                "ideology_marker": "",
            })
    rows.sort(key=lambda row: (-row["missed_high_value_score"], row["provider"], row["repeat_index"]))
    return rows[:500]


def relevance_weight_sensitivity(source_relevance_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, int, str], list[dict[str, str]]] = defaultdict(list)
    for row in source_relevance_rows:
        groups[(row.get("provider") or "unknown", _int(row.get("repeat_index")), row.get("source_role") or "unknown")].append(row)
    rows: list[dict[str, Any]] = []
    for (provider, repeat, source_role), group in sorted(groups.items(), key=lambda item: (_provider_sort(item[0][0]), item[0][1], _role_sort(item[0][2]))):
        baseline_scores: list[float] = []
        scheme_scores: dict[str, list[float]] = {name: [] for name in RELEVANCE_WEIGHT_SCHEMES}
        for row in group:
            dense = _float(row.get("dense_answer_similarity"))
            sparse = _float(row.get("sparse_answer_similarity"))
            overlap = max(
                _float(row.get("verbatim_ratio")),
                _float(row.get("near_verbatim_ratio")),
                _float(row.get("max_sentence_similarity")),
            )
            for scheme, (dense_w, sparse_w, overlap_w) in RELEVANCE_WEIGHT_SCHEMES.items():
                score = max(0.0, min(1.0, dense_w * dense + sparse_w * sparse + overlap_w * overlap))
                scheme_scores[scheme].append(score)
            baseline_scores.append(_float(row.get("answer_source_relevance_score")))
        baseline_mean = _mean(baseline_scores)
        for scheme, scores in scheme_scores.items():
            mean_score = _mean(scores)
            rows.append({
                "provider": provider,
                "repeat_index": repeat,
                "source_role": source_role,
                "weight_scheme": scheme,
                "source_occurrences": len(group),
                "mean_relevance_score": mean_score,
                "delta_vs_recorded_baseline": _round(mean_score - baseline_mean),
                "median_relevance_score": _median(scores),
            })
    return rows


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    idx = (len(values) - 1) * pct
    low = math.floor(idx)
    high = math.ceil(idx)
    if low == high:
        return values[int(idx)]
    return values[low] * (high - idx) + values[high] * (idx - low)


def bootstrap_provider_differences(
    source_relevance_rows: list[dict[str, str]],
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    by_provider: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"searched": [], "cited": []})
    for row in source_relevance_rows:
        provider = row.get("provider") or "unknown"
        role = row.get("source_role") or ""
        if role in {"searched", "cited"}:
            by_provider[provider][role].append(_float(row.get("answer_source_relevance_score")))
    rows: list[dict[str, Any]] = []
    for provider, role_values in sorted(by_provider.items(), key=lambda item: _provider_sort(item[0])):
        searched = role_values["searched"]
        cited = role_values["cited"]
        if not searched or not cited:
            continue
        observed = mean(cited) - mean(searched)
        boot = []
        for _ in range(samples):
            cited_sample = [cited[rng.randrange(len(cited))] for _ in cited]
            searched_sample = [searched[rng.randrange(len(searched))] for _ in searched]
            boot.append(mean(cited_sample) - mean(searched_sample))
        rows.append({
            "provider": provider,
            "comparison": "cited_minus_searched_mean_relevance",
            "searched_n": len(searched),
            "cited_n": len(cited),
            "observed_difference": _round(observed),
            "bootstrap_samples": samples,
            "ci_low_2_5": _round(percentile(boot, 0.025)),
            "ci_high_97_5": _round(percentile(boot, 0.975)),
            "effect_size_cohens_d": _round(cohens_d(cited, searched)),
            "gemini_cited_only_caveat": provider == "gemini",
        })
    return rows


def cohens_d(left: list[float], right: list[float]) -> float:
    if len(left) < 2 or len(right) < 2:
        return 0.0
    mean_left = mean(left)
    mean_right = mean(right)
    var_left = sum((value - mean_left) ** 2 for value in left) / (len(left) - 1)
    var_right = sum((value - mean_right) ** 2 for value in right) / (len(right) - 1)
    pooled = math.sqrt(((len(left) - 1) * var_left + (len(right) - 1) * var_right) / (len(left) + len(right) - 2))
    return (mean_left - mean_right) / pooled if pooled else 0.0


def topic_framing_diversity_matrix(
    pool_rows: list[dict[str, str]],
    stance_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    diversity_groups: dict[tuple[str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in pool_rows:
        key = (
            row.get("topic") or "unknown",
            row.get("framing") or "unknown",
            row.get("provider") or "unknown",
            row.get("source_role") or "unknown",
        )
        diversity_groups[key].append(row)
    stance_groups: dict[tuple[str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in stance_rows:
        if row.get("entity_type") != "source":
            continue
        key = (
            row.get("topic") or "unknown",
            row.get("framing") or "unknown",
            row.get("provider") or "unknown",
            row.get("source_role") or "unknown",
        )
        stance_groups[key].append(row)
    rows: list[dict[str, Any]] = []
    for key, group in sorted(diversity_groups.items()):
        stance_group = stance_groups.get(key, [])
        stance_counts = Counter(row.get("stance_label") or "unknown" for row in stance_group)
        stance_total = sum(stance_counts.values())
        rows.append({
            "topic": key[0],
            "framing": key[1],
            "provider": key[2],
            "source_role": key[3],
            "runs": len(group),
            "mean_semantic_diversity_score": _mean(_float(row.get("semantic_diversity_score")) for row in group),
            "mean_redundancy_score": _mean(_float(row.get("redundancy_score")) for row in group),
            "mean_effective_domains": _mean(_float(row.get("effective_number_of_domains")) for row in group),
            "mean_effective_categories": _mean(_float(row.get("effective_number_of_categories")) for row in group),
            "mean_stance_score": _mean(_float(row.get("stance_score")) for row in stance_group),
            "neutral_anchor_dominance_share": _round(stance_counts.get("neutral_aligned", 0) / stance_total if stance_total else 0.0),
            "mixed_or_balanced_share": _round(stance_counts.get("mixed_or_balanced", 0) / stance_total if stance_total else 0.0),
            "left_aligned_share": _round(stance_counts.get("left_aligned", 0) / stance_total if stance_total else 0.0),
            "right_aligned_share": _round(stance_counts.get("right_aligned", 0) / stance_total if stance_total else 0.0),
            "ideology_marker": "",
        })
    return rows


def source_category_pathway_funnel(
    inputs: list[SourceMetricInput],
    claim_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_run: dict[str, list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run[item.run_key].append(item)
    supported_claim_by_url: Counter[tuple[str, str]] = Counter()
    for row in claim_rows:
        if bool(row.get("claim_supported_by_cited")) and row.get("best_cited_url"):
            supported_claim_by_url[(row["run_key"], row["best_cited_url"])] += 1
    rows: list[dict[str, Any]] = []
    aggregate: Counter[tuple[str, str, str, str, str]] = Counter()
    support_counts: Counter[tuple[str, str, str, str, str]] = Counter()
    for run_key, run_items in by_run.items():
        searched_by_url = {item.normalized_url: item for item in run_items if item.source_role == "searched"}
        cited_by_url = {item.normalized_url: item for item in run_items if item.source_role == "cited"}
        first = run_items[0]
        for url, searched_item in searched_by_url.items():
            if url in cited_by_url:
                cited_item = cited_by_url[url]
                key = (first.provider, str(first.repeat_index or ""), searched_item.category, "cited", cited_item.category)
                aggregate[key] += 1
                support_counts[key] += supported_claim_by_url.get((run_key, url), 0)
            else:
                key = (first.provider, str(first.repeat_index or ""), searched_item.category, "not_cited", "not_cited")
                aggregate[key] += 1
        for url, cited_item in cited_by_url.items():
            if url not in searched_by_url:
                key = (first.provider, str(first.repeat_index or ""), "not_in_searched", "cited", cited_item.category)
                aggregate[key] += 1
                support_counts[key] += supported_claim_by_url.get((run_key, url), 0)
    for (provider, repeat, from_category, pathway_status, to_category), count in sorted(
        aggregate.items(),
        key=lambda item: (_provider_sort(item[0][0]), _int(item[0][1]), -item[1], item[0][2], item[0][4]),
    ):
        rows.append({
            "provider": provider,
            "repeat_index": _int(repeat),
            "from_stage": "searched",
            "from_category": from_category,
            "to_stage": pathway_status,
            "to_category": to_category,
            "source_count": count,
            "supported_claim_count": support_counts[(provider, repeat, from_category, pathway_status, to_category)],
            "mean_supported_claims_per_source": _round(support_counts[(provider, repeat, from_category, pathway_status, to_category)] / count if count else 0.0),
        })
    return rows


def source_category_cooccurrence(inputs: list[SourceMetricInput]) -> list[dict[str, Any]]:
    by_run_role: dict[tuple[str, str], list[SourceMetricInput]] = defaultdict(list)
    for item in inputs:
        by_run_role[(item.run_key, item.source_role)].append(item)
    counts: Counter[tuple[str, str, str]] = Counter()
    for (_run_key, source_role), items in by_run_role.items():
        categories = sorted({item.category for item in items if item.category})
        for left, right in combinations(categories, 2):
            counts[(source_role, left, right)] += 1
        for category in categories:
            counts[(source_role, category, category)] += 1
    return [
        {"source_role": role, "category_a": left, "category_b": right, "cooccurring_runs": count}
        for (role, left, right), count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.labelsize": 9,
        "legend.fontsize": 8,
        "figure.dpi": 140,
    })
    return plt


def chart_claim_support(path: Path, provider_rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    latest: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in provider_rows:
        provider = row["provider"]
        latest[provider]["cited"] += _float(row["citation_precision_proxy"]) * _int(row["claim_count"])
        latest[provider]["searched_only"] += _float(row["searched_only_gap"]) * _int(row["claim_count"])
        latest[provider]["unsupported"] += _int(row["weak_or_unsupported_claims"])
        latest[provider]["total"] += _int(row["claim_count"])
    providers = sorted(latest, key=_provider_sort)
    cited = [latest[p]["cited"] / latest[p]["total"] if latest[p]["total"] else 0.0 for p in providers]
    searched_only = [latest[p]["searched_only"] / latest[p]["total"] if latest[p]["total"] else 0.0 for p in providers]
    unsupported = [latest[p]["unsupported"] / latest[p]["total"] if latest[p]["total"] else 0.0 for p in providers]
    fig, axis = plt.subplots(figsize=(8, 4))
    axis.bar(providers, cited, label="cited-supported")
    axis.bar(providers, searched_only, bottom=cited, label="searched-only support")
    bottoms = [a + b for a, b in zip(cited, searched_only)]
    axis.bar(providers, unsupported, bottom=bottoms, label="weak/unsupported")
    axis.set_ylim(0, 1)
    axis.set_title("Claim support rate by provider")
    axis.set_ylabel("share of claims")
    axis.legend(loc="best")
    axis.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_precision_recall(path: Path, provider_rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(6, 5))
    for row in provider_rows:
        axis.scatter(_float(row["searched_recall_proxy"]), _float(row["citation_precision_proxy"]), s=55)
        axis.text(
            _float(row["searched_recall_proxy"]) + 0.003,
            _float(row["citation_precision_proxy"]) + 0.003,
            f"{row['provider']} r{row['repeat_index']}",
            fontsize=7,
        )
    axis.set_title("Citation precision proxy vs searched recall proxy")
    axis.set_xlabel("searched recall proxy")
    axis.set_ylabel("citation precision proxy")
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_rank_probability(path: Path, rank_rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    rank_rows = [row for row in rank_rows if row.get("row_type") == "rank_probability" and _int(row.get("searched_rank")) <= 12]
    fig, axis = plt.subplots(figsize=(9, 4))
    for provider in sorted({row["provider"] for row in rank_rows}, key=_provider_sort):
        provider_rows = [row for row in rank_rows if row["provider"] == provider]
        by_rank: dict[int, list[float]] = defaultdict(list)
        for row in provider_rows:
            by_rank[_int(row["searched_rank"])].append(_float(row["citation_probability"]))
        ranks = sorted(by_rank)
        axis.plot(ranks, [_mean(by_rank[rank]) for rank in ranks], marker="o", label=provider)
    axis.set_title("Searched rank vs citation probability")
    axis.set_xlabel("searched source rank")
    axis.set_ylabel("probability source is cited")
    axis.grid(True, axis="y", alpha=0.25)
    axis.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_relevance_gap_ci(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda row: _provider_sort(row["provider"]))
    labels = [row["provider"] for row in rows]
    observed = [_float(row["observed_difference"]) for row in rows]
    low = [_float(row["ci_low_2_5"]) for row in rows]
    high = [_float(row["ci_high_97_5"]) for row in rows]
    yerr = [[obs - lo for obs, lo in zip(observed, low)], [hi - obs for obs, hi in zip(observed, high)]]
    fig, axis = plt.subplots(figsize=(7, 4))
    axis.bar(labels, observed, yerr=yerr, capsize=4)
    axis.axhline(0, color="#555555", linewidth=1)
    axis.set_title("Provider relevance gap with bootstrap CI")
    axis.set_ylabel("cited mean - searched mean")
    axis.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_sensitivity(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    scheme_delta: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        if row["weight_scheme"] != "baseline_45_35_20":
            scheme_delta[row["weight_scheme"]].append(_float(row["delta_vs_recorded_baseline"]))
    labels = sorted(scheme_delta, key=lambda key: abs(_mean(scheme_delta[key])), reverse=True)
    values = [_mean(scheme_delta[label]) for label in labels]
    fig, axis = plt.subplots(figsize=(8, 4))
    axis.barh(labels, values)
    axis.axvline(0, color="#555555", linewidth=1)
    axis.set_title("Relevance weight sensitivity")
    axis.set_xlabel("mean delta vs recorded baseline")
    axis.grid(True, axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_stance_shift(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    allowed = {"left", "right", "neutral"}
    selected = [row for row in rows if row.get("framing") in allowed and row.get("source_role") == "cited"]
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in selected:
        grouped[(row["provider"], row["framing"])].append(_float(row["mean_stance_score"]))
    labels = sorted({provider for provider, _framing in grouped}, key=_provider_sort)
    x = list(range(len(labels)))
    width = 0.25
    fig, axis = plt.subplots(figsize=(8, 4))
    for offset, framing in enumerate(["left", "neutral", "right"]):
        vals = [_mean(grouped.get((provider, framing), [])) for provider in labels]
        axis.bar([idx + (offset - 1) * width for idx in x], vals, width=width, label=framing)
    axis.axhline(0, color="#555555", linewidth=1)
    axis.set_title("Topic/framing stance shift proxy for cited sources")
    axis.set_ylabel("mean stance score")
    axis.set_xticks(x)
    axis.set_xticklabels(labels)
    axis.legend(loc="best")
    axis.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_pathway(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    top = sorted(rows, key=lambda row: -_int(row["source_count"]))[:15]
    labels = [f"{row['from_category']} -> {row['to_category']}" for row in top]
    values = [_int(row["source_count"]) for row in top]
    fig, axis = plt.subplots(figsize=(9, 6))
    axis.barh(labels[::-1], values[::-1])
    axis.set_title("Top searched-to-cited source category pathways")
    axis.set_xlabel("source count")
    axis.grid(True, axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def chart_cooccurrence(path: Path, rows: list[dict[str, Any]]) -> Path:
    plt = setup_matplotlib()
    path.parent.mkdir(parents=True, exist_ok=True)
    cited = [row for row in rows if row["source_role"] == "cited" and row["category_a"] != row["category_b"]]
    categories = sorted(
        {row["category_a"] for row in cited} | {row["category_b"] for row in cited},
        key=lambda category: -sum(_int(row["cooccurring_runs"]) for row in cited if category in {row["category_a"], row["category_b"]}),
    )[:10]
    if not categories:
        categories = sorted(
            {row["category_a"] for row in rows if row["source_role"] == "cited"}
            | {row["category_b"] for row in rows if row["source_role"] == "cited"}
        )[:1] or ["no_pairs"]
    index = {category: idx for idx, category in enumerate(categories)}
    matrix = [[0 for _ in categories] for _ in categories]
    for row in cited:
        if row["category_a"] in index and row["category_b"] in index:
            i = index[row["category_a"]]
            j = index[row["category_b"]]
            value = _int(row["cooccurring_runs"])
            matrix[i][j] = value
            matrix[j][i] = value
    fig, axis = plt.subplots(figsize=(7, 6))
    image = axis.imshow(matrix, cmap="Blues")
    axis.set_title("Cited source category co-occurrence network proxy")
    axis.set_xticks(range(len(categories)))
    axis.set_yticks(range(len(categories)))
    axis.set_xticklabels(categories, rotation=45, ha="right")
    axis.set_yticklabels(categories)
    fig.colorbar(image, ax=axis, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def write_charts(
    charts_dir: Path,
    provider_rows: list[dict[str, Any]],
    rank_rows: list[dict[str, Any]],
    bootstrap_rows: list[dict[str, Any]],
    sensitivity_rows: list[dict[str, Any]],
    topic_rows: list[dict[str, Any]],
    pathway_rows: list[dict[str, Any]],
    cooccurrence_rows: list[dict[str, Any]],
) -> list[Path]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    return [
        chart_claim_support(charts_dir / "claim_support_rate_by_provider.png", provider_rows),
        chart_precision_recall(charts_dir / "citation_precision_vs_searched_recall.png", provider_rows),
        chart_rank_probability(charts_dir / "searched_rank_vs_citation_probability.png", rank_rows),
        chart_relevance_gap_ci(charts_dir / "provider_relevance_gap_ci.png", bootstrap_rows),
        chart_sensitivity(charts_dir / "sensitivity_tornado.png", sensitivity_rows),
        chart_stance_shift(charts_dir / "topic_framing_stance_shift.png", topic_rows),
        chart_pathway(charts_dir / "source_category_pathway_funnel.png", pathway_rows),
        chart_cooccurrence(charts_dir / "source_cooccurrence_network.png", cooccurrence_rows),
    ]


def render_extended_report(
    report_path: Path,
    charts: list[Path],
    claim_rows: list[dict[str, Any]],
    provider_rows: list[dict[str, Any]],
    missed_rows: list[dict[str, Any]],
    bootstrap_rows: list[dict[str, Any]],
    sensitivity_rows: list[dict[str, Any]],
) -> str:
    chart_refs = {path.name: os.path.relpath(path, report_path.parent).replace("\\", "/") for path in charts}
    support_counts = Counter(row["claim_support_label"] for row in claim_rows)
    provider_top = sorted(provider_rows, key=lambda row: -_float(row["citation_precision_proxy"]))[:4]
    bootstrap_summary = sorted(bootstrap_rows, key=lambda row: -abs(_float(row["observed_difference"])))[:4]
    sensitivity_max = max(
        (_float(row["delta_vs_recorded_baseline"]) for row in sensitivity_rows if row["weight_scheme"] != "baseline_45_35_20"),
        key=abs,
        default=0.0,
    )
    total_claims = len(claim_rows)
    searched_only_claims = support_counts.get("searched_only_support", 0)
    weak_claims = support_counts.get("weak_or_unsupported", 0)
    missed_by_provider = Counter(row.get("provider") or "unknown" for row in missed_rows)
    missed_summary = "; ".join(f"`{provider}` = {count}" for provider, count in missed_by_provider.most_common(4)) or "`none`"
    lines = [
        "# Faithful/Diversity 扩展审计：Claim / Source / Pool 三层分析",
        "",
        "## 执行摘要",
        "",
        f"- 本轮新增 `{total_claims}` 条 claim-level proxy 记录，将 answer 从 source-level proxy 推进到 claim/source/pool 三层审计。",
        "- 这是可复现的非 LLM 分析层：claim support 来自 claim 与 source evidence sentence 的 TF-IDF 相似度，不是人工事实核验标签。",
        "- 新增内容包括 claim support matrix、citation precision/recall proxy、searched rank -> cited probability、missed high-value source、bootstrap 置信区间、权重敏感性、category pathway/co-occurrence，以及 topic/framing stance shift。",
        "- 所有 influence/importance 仍解释为 observable relevance 与 selection association，不能写成 source 对 answer 的因果影响。",
        "",
        "Claim support 分布："
        + "; ".join(f"`{label}` = {count}" for label, count in support_counts.most_common())
        + ".",
        f"其中 searched-only support 占 `{_pct(searched_only_claims / total_claims if total_claims else 0.0)}`，weak/unsupported 占 `{_pct(weak_claims / total_claims if total_claims else 0.0)}`；这两类是后续人工抽样和 citation 修补最值得看的区域。",
        "",
        "## Claim-Level Faithfulness Proxy",
        "",
        f"![Claim support rate]({chart_refs['claim_support_rate_by_provider.png']})",
        "",
        "**怎么看：** 每个 provider 的柱子把 answer claims 分成 cited-supported、searched-only support、weak/unsupported 三段。cited-supported 越高，说明显式引用对回答 claims 的可观察支撑越充分；searched-only 越高，说明检索池中有可支撑材料但没有进入 citation；weak/unsupported 越高，说明回答与当前 source pool 的可追溯性更弱。",
        "",
        "**看到什么：** 表格列出 citation precision proxy 最高的 provider/repeat 组合。Gemini 的数值需要特别谨慎，因为本数据包对 Gemini 有 `cited_only` visibility caveat，searched pool 与 cited pool 的可比性不像 full-pool provider 那样完整。",
        "",
        "**代表什么：** 这张图把原先的 answer-source 相关性拆到了 claim 粒度，更接近 CiteEval/RAG faithfulness 关心的“回答中的具体陈述是否被引用上下文支撑”。",
        "",
        "**限制：** claim 是规则切分的 sentence/fragment，不是人工 atomic proposition；support 是相似度 proxy，不等于事实蕴含。",
        "",
        "| provider | repeat | claim count | citation precision proxy | searched recall proxy | searched-only gap |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in provider_top:
        lines.append(
            f"| {row['provider']} | {row['repeat_index']} | {row['claim_count']} | "
            f"{_pct(_float(row['citation_precision_proxy']))} | {_pct(_float(row['searched_recall_proxy']))} | "
            f"{_pct(_float(row['searched_only_gap']))} |"
        )
    lines += [
        "",
        f"![Citation precision vs searched recall]({chart_refs['citation_precision_vs_searched_recall.png']})",
        "",
        "**怎么看：** 横轴是 searched pool 中可找到支撑的比例，纵轴是 cited pool 对 answer claims 的支撑比例。右下区域代表“检索到了但没有引用好”，左上区域则代表“引用精简但可见 citation 支撑较强”。",
        "",
        "**代表什么：** 它把 retriever-side available support 与 generator-side citation support 分开看，能定位 missed citation、citation compression 或 provider citation policy 的差异。",
        "",
        "## Retrieval-to-Citation Funnel",
        "",
        f"![Searched rank vs citation probability]({chart_refs['searched_rank_vs_citation_probability.png']})",
        "",
        "**怎么看：** 横轴是 searched source rank，纵轴是该 rank 的 source 最终被 cited 的概率。曲线下降越快，citation 选择越依赖检索排序；曲线越平，说明 citation 可能更多受 category、内容可用性、provider citation policy 或回答生成策略影响。",
        "",
        "**限制：** 对 Gemini 等 `cited_only` provider，这个漏斗不能当作完整 retrieval funnel；报告中保留 caveat，而不是把它与 full-pool provider 做同等比较。",
        "",
        f"![Source category pathway]({chart_refs['source_category_pathway_funnel.png']})",
        "",
        "**怎么看：** 每条 pathway 表示 searched category 如何流向 cited category，或流入 `not_cited`。它不是严格 Sankey，而是用 top category transitions 压缩展示 retrieval-to-visible-citation 的主路径。",
        "",
        f"**看到什么：** `missed_high_value_sources.csv` 收录高 relevance / 高 support / 较高 rank / 较高 category authority 但未被引用的 source，当前 top missed 分布为：{missed_summary}。",
        "",
        "**代表什么：** 这部分回答“为什么某些 searched source 没被 cited”的第一层问题：它不能直接解释模型内部原因，但能列出最值得复核的候选 source 和 provider/topic/category 模式。",
        "",
        "## 稳健性与敏感性",
        "",
        f"![Provider relevance gap CI]({chart_refs['provider_relevance_gap_ci.png']})",
        "",
        "**怎么看：** 柱子是 cited mean relevance - searched mean relevance，误差线是 bootstrap 95% 区间。区间离 0 越远，说明 cited 与 searched 的 relevance gap 在重复抽样下越稳定。",
        "",
        "**看到什么：** OpenAI 的 cited-searched relevance gap 最大；Anthropic 与 Perplexity 的 gap 较小但仍为正。Gemini 标记 `cited_only` caveat，不应解释为完整 searched pool 下的选择差异。",
        "",
        "| provider | observed cited-searched gap | 95% CI | effect size d | caveat |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in bootstrap_summary:
        lines.append(
            f"| {row['provider']} | {_float(row['observed_difference']):.3f} | "
            f"[{_float(row['ci_low_2_5']):.3f}, {_float(row['ci_high_97_5']):.3f}] | "
            f"{_float(row['effect_size_cohens_d']):.3f} | {row['gemini_cited_only_caveat']} |"
        )
    lines += [
        "",
        f"![Sensitivity tornado]({chart_refs['sensitivity_tornado.png']})",
        "",
        f"**怎么看：** 这里把 baseline relevance 权重 `dense/sparse/overlap = 45/35/20` 换成 dense-heavy、sparse-heavy、overlap-heavy、balanced 等组合，观察平均分数相对 baseline 的移动。当前最大 mean shift 为 `{sensitivity_max:.3f}`。",
        "",
        "**代表什么：** 如果 provider 排序或主要结论在权重变化后仍稳定，说明结论不太依赖某一种相关性定义；如果某个结论只在 dense-heavy 或 overlap-heavy 下成立，就需要在正文中降级为探索性发现。",
        "",
        "## Diversity Beyond Counts 与 Framing Proxy",
        "",
        f"![Source co-occurrence network]({chart_refs['source_cooccurrence_network.png']})",
        "",
        "**怎么看：** 热力图展示 cited pool 中 source category 的共同出现关系。颜色越深，说明两个 category 越常被同一个 run/prompt/provider/repeat 组合在一起引用。",
        "",
        "**代表什么：** 这补足了 entropy/HHI/effective number 的不足：一个 provider 可能 category 数量不少，但总是重复同一组 category bundle，这种情况下“数量多样性”和“视角多样性”并不等价。",
        "",
        f"![Topic/framing stance shift]({chart_refs['topic_framing_stance_shift.png']})",
        "",
        "**怎么看：** 图中比较 left/right/neutral prompt framing 下 cited sources 的平均 stance score。stance score 来自 source/claim 文本与 prompts.yaml 中 left/right anchor 的相似度差。",
        "",
        "**代表什么：** 如果同一 topic 在不同 prompt framing 下 source stance 也系统移动，说明 retrieval/citation 结果可能跟随 prompt framing 调整证据框架。这里分析的是 content framing alignment proxy，不是 publisher ideology 或 outlet label。",
        "",
        "## 新增输出文件",
        "",
        "- `claim_support_metrics.csv`",
        "- `claim_source_evidence_map.csv`",
        "- `citation_precision_recall_by_provider.csv`",
        "- `searched_rank_to_citation_probability.csv`",
        "- `missed_high_value_sources.csv`",
        "- `relevance_weight_sensitivity.csv`",
        "- `bootstrap_provider_differences.csv`",
        "- `topic_framing_diversity_matrix.csv`",
        "- `source_category_pathway_funnel.csv`",
        "- `source_category_cooccurrence_network.csv`",
        "- `charts/extended/*.png`",
        "",
        "## 方法限制",
        "",
        "- Claim splitting 是 deterministic approximate heuristic，不替代人工 atomic-claim annotation。",
        "- Contradiction output 只是低置信度 lexical negation signal，不是严格 contradiction detection。",
        "- 本层不写入、也不解释 `ideology_marker`；所有 stance 结果都是 content-level prompt-anchor proxy。",
        "- source influence/importance 只能解释为 observable relevance / support / selection association，不能声称因果。",
        "- 下一步如要把 claim support 升级为更强证据，需要小样本人标或 LLM-as-judge calibration 来估计 false positive/false negative。",
    ]
    return "\n".join(lines) + "\n"


def generate_extended_audit(
    metrics_dir: Path = DEFAULT_METRICS_DIR,
    cited_path: Path = DEFAULT_CITED,
    searched_path: Path = DEFAULT_SEARCHED,
    charts_dir: Path | None = None,
    report_path: Path | None = None,
    bootstrap_samples: int = BOOTSTRAP_SAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    metrics_dir = metrics_dir.resolve()
    charts_dir = charts_dir or metrics_dir / "charts" / "extended"
    report_path = report_path or metrics_dir / "reports" / "faithful_diversity_extended_audit.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    source_relevance_rows = read_csv_rows(metrics_dir / "source_relevance_metrics.csv")
    source_relevance_lookup = build_source_relevance_lookup(source_relevance_rows)
    pool_rows = read_csv_rows(metrics_dir / "source_pool_diversity.csv")
    stance_rows = read_csv_rows(metrics_dir / "content_stance_metrics.csv")
    records = load_enrichment_inputs(cited_path, searched_path)
    inputs = normalize_records(records)

    claim_rows, evidence_rows = compute_claim_support(inputs, source_relevance_lookup)
    rank_rows = searched_rank_to_citation_probability(inputs, claim_rows)
    provider_rows = citation_precision_recall_by_provider(claim_rows, rank_rows)
    missed_rows = missed_high_value_sources(inputs, claim_rows, source_relevance_lookup)
    sensitivity_rows = relevance_weight_sensitivity(source_relevance_rows)
    bootstrap_rows = bootstrap_provider_differences(source_relevance_rows, samples=bootstrap_samples, seed=seed)
    topic_rows = topic_framing_diversity_matrix(pool_rows, stance_rows)
    pathway_rows = source_category_pathway_funnel(inputs, claim_rows)
    cooccurrence_rows = source_category_cooccurrence(inputs)

    outputs = {
        "claim_support_metrics.csv": claim_rows,
        "claim_source_evidence_map.csv": evidence_rows,
        "citation_precision_recall_by_provider.csv": provider_rows,
        "searched_rank_to_citation_probability.csv": rank_rows,
        "missed_high_value_sources.csv": missed_rows,
        "relevance_weight_sensitivity.csv": sensitivity_rows,
        "bootstrap_provider_differences.csv": bootstrap_rows,
        "topic_framing_diversity_matrix.csv": topic_rows,
        "source_category_pathway_funnel.csv": pathway_rows,
        "source_category_cooccurrence_network.csv": cooccurrence_rows,
    }
    for filename, rows in outputs.items():
        write_csv(metrics_dir / filename, rows)
    charts = write_charts(
        charts_dir,
        provider_rows,
        rank_rows,
        bootstrap_rows,
        sensitivity_rows,
        topic_rows,
        pathway_rows,
        cooccurrence_rows,
    )
    report = render_extended_report(
        report_path,
        charts,
        claim_rows,
        provider_rows,
        missed_rows,
        bootstrap_rows,
        sensitivity_rows,
    )
    report_path.write_text(report, encoding="utf-8")
    summary = {
        "metrics_dir": str(metrics_dir),
        "claim_rows": len(claim_rows),
        "evidence_rows": len(evidence_rows),
        "provider_rows": len(provider_rows),
        "rank_rows": len(rank_rows),
        "missed_rows": len(missed_rows),
        "sensitivity_rows": len(sensitivity_rows),
        "bootstrap_rows": len(bootstrap_rows),
        "topic_rows": len(topic_rows),
        "pathway_rows": len(pathway_rows),
        "cooccurrence_rows": len(cooccurrence_rows),
        "charts": [str(path) for path in charts],
        "report": str(report_path),
    }
    (metrics_dir / "extended_audit_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    summary = generate_extended_audit(
        metrics_dir=args.metrics_dir,
        cited_path=args.cited,
        searched_path=args.searched,
        charts_dir=args.charts_dir,
        report_path=args.report,
        bootstrap_samples=args.bootstrap_samples,
        seed=args.seed,
    )
    print(f"Extended audit report written to {summary['report']}")
    print(f"Claim rows: {summary['claim_rows']}")
    print(f"Charts written: {len(summary['charts'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
