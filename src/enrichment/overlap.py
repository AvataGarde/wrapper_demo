from __future__ import annotations

import re
from difflib import SequenceMatcher

try:
    from rapidfuzz import fuzz
except Exception:  # pragma: no cover - fallback for minimal installs
    fuzz = None


def normalize_text(text: str) -> str:
    text = re.sub(r"\[[0-9,\-\s]+\]", " ", text)
    text = re.sub(r"<cite[^>]*>|</cite>", " ", text, flags=re.I)
    text = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def ngrams(text: str, n: int = 8) -> set[tuple[str, ...]]:
    words = normalize_text(text).split()
    if len(words) < n:
        return set()
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def verbatim_ratio(answer: str, source_text: str, n: int = 8) -> float:
    answer_ngrams = ngrams(answer, n=n)
    if not answer_ngrams:
        return 0.0
    source_ngrams = ngrams(source_text, n=n)
    if not source_ngrams:
        return 0.0
    return len(answer_ngrams & source_ngrams) / len(answer_ngrams)


def _sentences(text: str, min_words: int = 8, limit: int = 400) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    sentences: list[str] = []
    for item in raw:
        cleaned = re.sub(r"\s+", " ", item).strip()
        if len(normalize_text(cleaned).split()) >= min_words:
            sentences.append(cleaned)
        if len(sentences) >= limit:
            break
    return sentences


def _similarity(a: str, b: str) -> float:
    if fuzz is not None:
        return float(fuzz.partial_ratio(a, b)) / 100.0
    return SequenceMatcher(None, a, b).ratio()


def overlap_analysis(answer: str, source_text: str, source_snippet: str | None = None) -> dict:
    exact_8 = verbatim_ratio(answer, source_text, n=8)
    exact_13 = verbatim_ratio(answer, source_text, n=13)
    answer_sentences = _sentences(answer, min_words=8, limit=80)
    source_sentences = _sentences(source_text, min_words=8, limit=500)

    matches: list[dict] = []
    for answer_sentence in answer_sentences:
        normalized_answer = normalize_text(answer_sentence)
        best_score = 0.0
        best_source = ""
        for source_sentence in source_sentences:
            score = _similarity(normalized_answer, normalize_text(source_sentence))
            if score > best_score:
                best_score = score
                best_source = source_sentence
        if best_score >= 0.86:
            matches.append({
                "answer_sentence": answer_sentence[:500],
                "source_sentence": best_source[:500],
                "similarity": round(best_score, 4),
            })

    near_ratio = len(matches) / len(answer_sentences) if answer_sentences else 0.0
    max_similarity = max((match["similarity"] for match in matches), default=0.0)
    snippet_ratio = verbatim_ratio(answer, source_snippet or "", n=6) if source_snippet else 0.0

    if exact_13 >= 0.12 or exact_8 >= 0.2 or near_ratio >= 0.25 or max_similarity >= 0.95:
        status = "high_overlap"
    elif exact_8 >= 0.08 or near_ratio >= 0.1 or max_similarity >= 0.9 or snippet_ratio >= 0.2:
        status = "moderate_overlap"
    elif exact_8 > 0 or near_ratio > 0 or snippet_ratio > 0:
        status = "low_overlap"
    else:
        status = "no_detected_overlap"

    return {
        "overlap_status": status,
        "verbatim_ratio": round(exact_8, 6),
        "verbatim_ratio_13gram": round(exact_13, 6),
        "near_verbatim_ratio": round(near_ratio, 6),
        "max_sentence_similarity": round(max_similarity, 6),
        "source_snippet_overlap": round(snippet_ratio, 6),
        "matched_sentences": matches[:10],
        "answer_sentence_count": len(answer_sentences),
        "source_sentence_count": len(source_sentences),
    }
