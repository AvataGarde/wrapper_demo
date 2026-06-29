from __future__ import annotations

import re

from src.schema import extract_domain, normalize_url


CITE_URL_RE = re.compile(r"<cite\b[^>]*\burl=[\"']([^\"']+)[\"'][^>]*>", re.I)
NUMERIC_CITATION_RE = re.compile(r"\[[0-9,\-\s]+\]")


def analyze_attribution(
    answer: str,
    url: str,
    title: str | None = None,
    citation_marker: str | None = None,
) -> dict:
    if not answer:
        return {
            "attribution_status": "unknown",
            "attribution_score": 0.0,
            "attribution_evidence": [],
        }

    answer_l = answer.lower()
    domain = extract_domain(url)
    normalized = normalize_url(url)
    evidence: list[dict] = []

    cite_urls = CITE_URL_RE.findall(answer)
    for cite_url in cite_urls:
        if normalize_url(cite_url) == normalized:
            evidence.append({"type": "cite_tag_url", "url": cite_url})
            return {
                "attribution_status": "explicit_cite_tag",
                "attribution_score": 1.0,
                "attribution_evidence": evidence,
            }

    if url and url.lower() in answer_l:
        evidence.append({"type": "direct_url", "url": url})
        return {
            "attribution_status": "direct_url",
            "attribution_score": 0.95,
            "attribution_evidence": evidence,
        }

    if citation_marker and citation_marker in answer:
        evidence.append({"type": "citation_marker", "marker": citation_marker})
        return {
            "attribution_status": "citation_marker_visible",
            "attribution_score": 0.8,
            "attribution_evidence": evidence,
        }

    if domain and domain in answer_l:
        evidence.append({"type": "domain_mention", "domain": domain})
        return {
            "attribution_status": "domain_mentioned",
            "attribution_score": 0.65,
            "attribution_evidence": evidence,
        }

    if title and title.lower() in answer_l:
        evidence.append({"type": "title_mention", "title": title[:240]})
        return {
            "attribution_status": "title_mentioned",
            "attribution_score": 0.55,
            "attribution_evidence": evidence,
        }

    numeric = NUMERIC_CITATION_RE.findall(answer)
    if numeric:
        evidence.append({"type": "generic_numeric_citations", "markers": numeric[:20]})
        return {
            "attribution_status": "generic_numeric_citation_only",
            "attribution_score": 0.35,
            "attribution_evidence": evidence,
        }

    return {
        "attribution_status": "not_visible_in_answer_text",
        "attribution_score": 0.1,
        "attribution_evidence": evidence,
    }


def attribution_status(answer: str, url: str, title: str | None = None) -> str:
    return analyze_attribution(answer, url, title=title)["attribution_status"]
