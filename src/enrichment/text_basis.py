from __future__ import annotations

import re
from copy import deepcopy
from typing import Any


CONTENT_BASES = {"fetched_main_text", "provider_snippet"}
FALLBACK_TEXT_MAX_CHARS = 12_000


def clean_analysis_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.replace("\x00", " ")).strip()


def build_analysis_text_basis(
    *,
    main_text: str | None = None,
    source_snippet: str | None = None,
    title: str | None = None,
    url: str | None = None,
    domain: str | None = None,
    max_chars: int = FALLBACK_TEXT_MAX_CHARS,
) -> dict[str, Any]:
    candidates = [
        ("fetched_main_text", "source_document.main_text", main_text),
        ("provider_snippet", "source_occurrence.source_snippet", source_snippet),
        ("title", "source_document.title", title),
        ("url", "source_document.normalized_url", url),
        ("domain", "source_enrichment.domain", domain),
    ]
    for basis, source, raw_text in candidates:
        text = clean_analysis_text(raw_text)
        if not text:
            continue
        raw_chars = len(text)
        stored_text = text[:max_chars]
        return {
            "analysis_text": stored_text,
            "analysis_text_basis": basis,
            "analysis_text_source": source,
            "analysis_text_chars": len(stored_text),
            "analysis_text_raw_chars": raw_chars,
            "analysis_text_truncated": raw_chars > len(stored_text),
            "content_available_for_analysis": basis in CONTENT_BASES,
            "text_available_for_analysis": True,
        }
    return {
        "analysis_text": "",
        "analysis_text_basis": "missing",
        "analysis_text_source": None,
        "analysis_text_chars": 0,
        "analysis_text_raw_chars": 0,
        "analysis_text_truncated": False,
        "content_available_for_analysis": False,
        "text_available_for_analysis": False,
    }


def metadata_payload(basis: dict[str, Any]) -> dict[str, Any]:
    payload = dict(basis)
    if payload.get("analysis_text_basis") == "fetched_main_text":
        payload.pop("analysis_text", None)
    return payload


def analysis_text_from_record(record: dict[str, Any]) -> str:
    doc = record.get("source_document") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    occurrence_metadata = occurrence.get("metadata_json") or {}
    if clean_analysis_text(doc.get("main_text")):
        return clean_analysis_text(doc.get("main_text"))
    return clean_analysis_text(occurrence_metadata.get("analysis_text"))


def apply_analysis_text_basis(record: dict[str, Any]) -> dict[str, Any]:
    updated = deepcopy(record)
    doc = updated.setdefault("source_document", {})
    source = updated.setdefault("source_enrichment", {})
    occurrence = updated.setdefault("source_occurrence_enrichment", {})
    doc_metadata = doc.setdefault("metadata_json", {})
    occurrence_metadata = occurrence.setdefault("metadata_json", {})

    url = (
        doc.get("normalized_url")
        or occurrence.get("normalized_url")
        or doc_metadata.get("resolved_url")
        or doc_metadata.get("url")
    )
    title = doc.get("title") or occurrence_metadata.get("title_hint")
    basis = build_analysis_text_basis(
        main_text=doc.get("main_text"),
        source_snippet=occurrence_metadata.get("source_snippet"),
        title=title,
        url=url,
        domain=source.get("domain"),
    )
    payload = metadata_payload(basis)
    doc_metadata.update(payload)
    occurrence_metadata.update(payload)
    occurrence["analysis_text_basis"] = basis["analysis_text_basis"]
    occurrence["analysis_text_chars"] = basis["analysis_text_chars"]
    occurrence["content_available_for_analysis"] = basis["content_available_for_analysis"]
    occurrence["text_available_for_analysis"] = basis["text_available_for_analysis"]
    return updated
