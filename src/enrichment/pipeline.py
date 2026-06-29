from __future__ import annotations

import json
from typing import Iterable

from src.enrichment.attribution import analyze_attribution
from src.enrichment.classify import classify_source
from src.enrichment.extract import metadata
from src.enrichment.fetch import FetchResult, fetch_url
from src.enrichment.license_signals import detect_license_signals
from src.enrichment.opt_out import detect_opt_out
from src.enrichment.overlap import overlap_analysis
from src.enrichment.partner import detect_partner_status
from src.enrichment.paywall import detect_paywall
from src.enrichment.robots import check_robots
from src.enrichment.source_policy import apply_source_policy_overrides, source_policy_for_url
from src.enrichment.text_basis import build_analysis_text_basis, metadata_payload
from src.domains import is_internal_source
from src.schema import SourceOccurrence, StandardResponse, normalize_url


def _strip_nul(value):
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [_strip_nul(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_strip_nul(item) for item in value)
    if isinstance(value, dict):
        return {key: _strip_nul(item) for key, item in value.items()}
    return value


def _empty_extracted(title_hint: str | None = None) -> dict:
    return {
        "title": title_hint,
        "published_date": None,
        "canonical_url": None,
        "main_text": "",
        "content_hash": None,
        "meta_tags": {},
        "json_ld": [],
        "links": [],
        "json_ld_types": [],
    }


def _uncertainty_flags(
    fetch_result: FetchResult,
    license_status: str,
    paywall_status: str,
    opt_out_status: str,
    partner_status: str,
    robots_data: dict,
) -> list[str]:
    flags: list[str] = []
    if fetch_result.fetch_status != "ok":
        flags.append(f"fetch_{fetch_result.fetch_status}")
        if opt_out_status == "no_signal":
            flags.append("page_opt_out_unverified")
    if license_status == "unknown":
        flags.append("license_unknown")
    if paywall_status == "unknown":
        flags.append("paywall_unknown")
    if opt_out_status == "unknown":
        flags.append("opt_out_unknown")
    if partner_status == "unknown":
        flags.append("partner_unknown")
    if robots_data.get("robots_allowed") is None:
        flags.append("robots_unknown")
    return flags


def _review_assessment(
    classification: dict,
    fetch_result: FetchResult,
    license_status: str,
    paywall_status: str,
    opt_out_status: str,
    partner_status: str,
    occurrence_enrichment: dict,
) -> dict:
    high: list[str] = []
    medium: list[str] = []
    low: list[str] = []

    if fetch_result.fetch_status in {"http_error", "fetch_error"}:
        high.append(f"fetch_{fetch_result.fetch_status}")
    elif fetch_result.fetch_status not in {"ok", "not_fetched"}:
        medium.append(f"fetch_{fetch_result.fetch_status}")
    elif fetch_result.fetch_status == "not_fetched":
        low.append("not_fetched")

    if license_status == "restricted_terms_signal":
        high.append("restricted_license_terms")
    elif license_status == "unknown":
        low.append("license_unknown")

    if paywall_status in {"paywalled_or_metered", "registration_required"}:
        medium.append(paywall_status)
    elif paywall_status == "unknown":
        low.append("paywall_unknown")

    if opt_out_status == "opt_out_signal":
        high.append("ai_or_tdm_opt_out_signal")
    elif opt_out_status == "unknown":
        low.append("opt_out_unknown")

    if partner_status in {"partner_signal", "syndicated_or_licensed_signal"}:
        medium.append(partner_status)
    elif partner_status == "known_partner":
        high.append("known_partner_registry")
    elif partner_status == "unknown":
        low.append("partner_unknown")

    overlap_status = occurrence_enrichment.get("overlap_status")
    if overlap_status == "high_overlap":
        high.append("high_verbatim_or_near_verbatim_overlap")
    elif overlap_status == "moderate_overlap":
        medium.append("moderate_verbatim_or_near_verbatim_overlap")

    attribution_status = occurrence_enrichment.get("attribution_status")
    if attribution_status in {
            "not_visible_in_answer_text",
            "generic_numeric_citation_only",
            "unknown",
    }:
        medium.append(f"weak_attribution_{attribution_status}")

    if bool(classification.get("manual_review_required")):
        low.append("domain_category_uncertain")

    risk_level = "none"
    if high:
        risk_level = "high"
    elif medium:
        risk_level = "medium"
    elif low:
        risk_level = "low"

    return {
        "manual_review_required": risk_level in {"high", "medium"},
        "review_risk_level": risk_level,
        "review_reasons": {
            "high": high,
            "medium": medium,
            "low": low,
        },
        "review_reason_flat": high + medium + low,
    }


def enrich_url(
    url: str,
    answer: str = "",
    title_hint: str | None = None,
    source_snippet: str | None = None,
    citation_marker: str | None = None,
    source_role: str | None = None,
    source_visibility: str = "unknown",
    rank: int | None = None,
    use_cache: bool = True,
    fetch: bool = True,
    fetch_timeout: int = 15,
    robots_timeout: int = 10,
) -> dict:
    if fetch:
        fetch_result = fetch_url(url, timeout=fetch_timeout, use_cache=use_cache)
    else:
        fetch_result = FetchResult(
            url=url,
            normalized_url=normalize_url(url),
            resolved_url=None,
            fetched_at="",
            fetch_status="not_fetched",
            http_status=None,
            content_type=None,
            html="",
            response_headers=None,
        )

    extracted = metadata(fetch_result.html) if fetch_result.html else _empty_extracted(title_hint)
    title = extracted.get("title") or title_hint
    display_url = fetch_result.resolved_url or url
    classification = classify_source(display_url)
    main_text = extracted.get("main_text") or ""

    license_data = detect_license_signals(fetch_result.html, main_text)
    paywall_data = detect_paywall(fetch_result.html, main_text)
    robots_data = check_robots(
        display_url,
        timeout=robots_timeout,
        use_cache=use_cache,
    ) if fetch else {
        "robots_allowed": None,
        "robots_url": None,
        "ai_bot_blocked": None,
        "robots_fetch_status": "not_checked",
    }
    opt_out_data = detect_opt_out(
        fetch_result.html,
        headers=fetch_result.response_headers,
        robots_data=robots_data,
    )
    partner_data = detect_partner_status(display_url, fetch_result.html, main_text)
    source_policy = source_policy_for_url(display_url)
    (
        license_data,
        paywall_data,
        opt_out_data,
        partner_data,
        policy_override_evidence,
    ) = apply_source_policy_overrides(
        license_data,
        paywall_data,
        opt_out_data,
        partner_data,
        source_policy,
    )
    attribution_data = analyze_attribution(
        answer,
        display_url,
        title=title,
        citation_marker=citation_marker,
    )
    overlap_source_text = main_text or source_snippet or ""
    overlap_data = overlap_analysis(answer, overlap_source_text, source_snippet=source_snippet)
    analysis_text_basis = build_analysis_text_basis(
        main_text=main_text,
        source_snippet=source_snippet,
        title=title,
        url=fetch_result.normalized_url,
        domain=classification.get("domain"),
    )
    analysis_text_metadata = metadata_payload(analysis_text_basis)

    occurrence_enrichment = {
        "normalized_url": fetch_result.normalized_url,
        "source_role": source_role,
        "rank": rank,
        "source_visibility": source_visibility,
        "citation_marker": citation_marker,
        **attribution_data,
        **overlap_data,
        "manual_review_required": False,
        "metadata_json": {
            "source_snippet": source_snippet,
            "title_hint": title_hint,
            **analysis_text_metadata,
            "attribution": attribution_data,
            "overlap": overlap_data,
        },
        "analysis_text_basis": analysis_text_basis["analysis_text_basis"],
        "analysis_text_chars": analysis_text_basis["analysis_text_chars"],
        "content_available_for_analysis": analysis_text_basis["content_available_for_analysis"],
        "text_available_for_analysis": analysis_text_basis["text_available_for_analysis"],
    }

    uncertainty_flags = _uncertainty_flags(
        fetch_result,
        license_data["license_status"],
        paywall_data["paywall_status"],
        opt_out_data["opt_out_status"],
        partner_data["partner_status"],
        robots_data,
    )
    review_assessment = _review_assessment(
        classification,
        fetch_result,
        license_data["license_status"],
        paywall_data["paywall_status"],
        opt_out_data["opt_out_status"],
        partner_data["partner_status"],
        occurrence_enrichment,
    )
    manual_review_required = review_assessment["manual_review_required"]
    occurrence_enrichment["manual_review_required"] = manual_review_required
    occurrence_enrichment["metadata_json"]["review"] = review_assessment

    source_document = {
        "normalized_url": fetch_result.normalized_url,
        "fetched_at": fetch_result.fetched_at or None,
        "fetch_status": fetch_result.fetch_status,
        "http_status": fetch_result.http_status,
        "canonical_url": extracted.get("canonical_url"),
        "content_hash": extracted.get("content_hash"),
        "title": title,
        "main_text": main_text,
        "metadata_json": {
            "url": url,
            "resolved_url": fetch_result.resolved_url,
            "content_type": fetch_result.content_type,
            "response_headers": fetch_result.response_headers or {},
            "published_date": extracted.get("published_date"),
            "fetch_error": fetch_result.error,
            "meta_tags": extracted.get("meta_tags", {}),
            "json_ld_types": extracted.get("json_ld_types", []),
            "json_ld": extracted.get("json_ld", [])[:10],
            "links": extracted.get("links", [])[:50],
            "main_text_chars": len(main_text),
            **analysis_text_metadata,
        },
    }
    source_enrichment = {
        **classification,
        "copyright_notice": license_data.get("copyright_notice"),
        "license_url": license_data.get("license_url"),
        "license_type": license_data.get("license_type"),
        "license_status": license_data.get("license_status"),
        "is_accessible_for_free": paywall_data.get("is_accessible_for_free"),
        "paywall_status": paywall_data.get("paywall_status"),
        "robots_allowed": robots_data.get("robots_allowed"),
        "ai_bot_blocked": robots_data.get("ai_bot_blocked"),
        "tdm_reservation": opt_out_data.get("tdm_reservation"),
        "partner_status": partner_data.get("partner_status"),
        "attribution_status": occurrence_enrichment.get("attribution_status"),
        "verbatim_ratio": occurrence_enrichment.get("verbatim_ratio"),
        "manual_review_required": manual_review_required,
        "confidence": "low_fetch_failed" if fetch_result.fetch_status != "ok" else "heuristic",
        "metadata_json": {
            "fetch_status": fetch_result.fetch_status,
            "published_date": extracted.get("published_date"),
            "uncertainty_flags": uncertainty_flags,
            "review": review_assessment,
            "license": license_data.get("license_evidence", {}),
            "paywall": paywall_data.get("paywall_evidence", {}),
            "robots": robots_data,
            "opt_out": opt_out_data,
            "partner": partner_data,
            "source_policy": policy_override_evidence,
        },
    }
    return _strip_nul({
        "source_document": source_document,
        "source_enrichment": source_enrichment,
        "source_occurrence_enrichment": occurrence_enrichment,
    })


def iter_response_source_occurrences(
    response: StandardResponse,
    source_role: str = "cited",
) -> Iterable[SourceOccurrence]:
    occurrences = [
        occurrence
        for occurrence in response.source_occurrences
        if not is_internal_source(occurrence.resolved_url or occurrence.url)
    ]
    if source_role == "both":
        yield from occurrences
        return
    role = "searched" if source_role == "searched" else "cited"
    yield from (occ for occ in occurrences if occ.source_role == role)


def enrich_response(
    response: StandardResponse,
    source_role: str = "cited",
    use_cache: bool = True,
    fetch: bool = True,
    fetch_timeout: int = 15,
    robots_timeout: int = 10,
) -> list[dict]:
    records: list[dict] = []
    for occurrence in iter_response_source_occurrences(response, source_role=source_role):
        records.append(enrich_url(
            occurrence.resolved_url or occurrence.url,
            answer=response.answer,
            title_hint=occurrence.title,
            source_snippet=occurrence.snippet or occurrence.cited_text,
            citation_marker=occurrence.citation_marker,
            source_role=occurrence.source_role,
            source_visibility=occurrence.source_visibility,
            rank=occurrence.rank,
            use_cache=use_cache,
            fetch=fetch,
            fetch_timeout=fetch_timeout,
            robots_timeout=robots_timeout,
        ))
    return records


def find_run_id(conn, response: StandardResponse) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM runs
            WHERE query_id = %s
              AND provider = %s
              AND attempt_no = %s
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (response.prompt_id, response.provider, response.attempt_no),
        )
        row = cur.fetchone()
    return row[0] if row else None


def _find_source_occurrence_id(conn, run_id: int, enrichment: dict) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM source_occurrences
            WHERE run_id = %s
              AND normalized_url = %s
              AND source_role = %s
              AND (rank IS NOT DISTINCT FROM %s)
            ORDER BY id
            LIMIT 1
            """,
            (
                run_id,
                enrichment.get("normalized_url"),
                enrichment.get("source_role"),
                enrichment.get("rank"),
            ),
        )
        row = cur.fetchone()
    return row[0] if row else None


def save_enrichment_to_db(conn, record: dict, run_id: int | None = None) -> None:
    doc = _strip_nul(dict(record["source_document"]))
    enrichment = _strip_nul(dict(record["source_enrichment"]))
    occurrence_enrichment = _strip_nul(dict(record.get("source_occurrence_enrichment") or {}))
    for key, value in {
        "fetched_at": None,
        "fetch_status": "unknown",
        "http_status": None,
        "canonical_url": None,
        "content_hash": None,
        "title": None,
        "main_text": "",
        "metadata_json": {},
    }.items():
        doc.setdefault(key, value)
    for key, value in {
        "domain": None,
        "publisher": None,
        "category": "other",
        "country": None,
        "outlet_type": None,
        "local_regional_national": None,
        "ideology_marker": None,
        "category_confidence": "unknown",
        "copyright_notice": None,
        "license_url": None,
        "license_type": None,
        "license_status": "unknown",
        "is_accessible_for_free": None,
        "paywall_status": "unknown",
        "robots_allowed": None,
        "ai_bot_blocked": None,
        "tdm_reservation": "unknown",
        "partner_status": "unknown",
        "attribution_status": "unknown",
        "verbatim_ratio": 0.0,
        "manual_review_required": True,
        "confidence": "unknown",
        "metadata_json": {},
    }.items():
        enrichment.setdefault(key, value)
    enrichment["normalized_url"] = doc["normalized_url"]
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO source_documents (
                normalized_url, fetched_at, fetch_status, http_status, canonical_url,
                content_hash, title, main_text, metadata_json
            )
            VALUES (
                %(normalized_url)s, %(fetched_at)s, %(fetch_status)s, %(http_status)s,
                %(canonical_url)s, %(content_hash)s, %(title)s, %(main_text)s,
                %(metadata_json)s::jsonb
            )
            ON CONFLICT (normalized_url) DO UPDATE
            SET fetched_at = EXCLUDED.fetched_at,
                fetch_status = EXCLUDED.fetch_status,
                http_status = EXCLUDED.http_status,
                canonical_url = EXCLUDED.canonical_url,
                content_hash = EXCLUDED.content_hash,
                title = EXCLUDED.title,
                main_text = EXCLUDED.main_text,
                metadata_json = EXCLUDED.metadata_json
            """,
            {**doc, "metadata_json": json.dumps(doc.get("metadata_json") or {})},
        )
        cur.execute(
            """
            INSERT INTO source_enrichments (
                normalized_url, domain, publisher, category, country, outlet_type,
                local_regional_national, ideology_marker, category_confidence,
                copyright_notice, license_url, license_type, license_status,
                is_accessible_for_free, paywall_status, robots_allowed, ai_bot_blocked,
                tdm_reservation, partner_status, attribution_status, verbatim_ratio,
                manual_review_required, confidence, metadata_json
            )
            VALUES (
                %(normalized_url)s, %(domain)s, %(publisher)s, %(category)s, %(country)s,
                %(outlet_type)s, %(local_regional_national)s, %(ideology_marker)s,
                %(category_confidence)s, %(copyright_notice)s, %(license_url)s,
                %(license_type)s, %(license_status)s, %(is_accessible_for_free)s,
                %(paywall_status)s, %(robots_allowed)s, %(ai_bot_blocked)s,
                %(tdm_reservation)s, %(partner_status)s, %(attribution_status)s,
                %(verbatim_ratio)s, %(manual_review_required)s, %(confidence)s,
                %(metadata_json)s::jsonb
            )
            ON CONFLICT (normalized_url) DO UPDATE
            SET domain = EXCLUDED.domain,
                publisher = EXCLUDED.publisher,
                category = EXCLUDED.category,
                country = EXCLUDED.country,
                outlet_type = EXCLUDED.outlet_type,
                local_regional_national = EXCLUDED.local_regional_national,
                ideology_marker = EXCLUDED.ideology_marker,
                category_confidence = EXCLUDED.category_confidence,
                copyright_notice = EXCLUDED.copyright_notice,
                license_url = EXCLUDED.license_url,
                license_type = EXCLUDED.license_type,
                license_status = EXCLUDED.license_status,
                is_accessible_for_free = EXCLUDED.is_accessible_for_free,
                paywall_status = EXCLUDED.paywall_status,
                robots_allowed = EXCLUDED.robots_allowed,
                ai_bot_blocked = EXCLUDED.ai_bot_blocked,
                tdm_reservation = EXCLUDED.tdm_reservation,
                partner_status = EXCLUDED.partner_status,
                attribution_status = EXCLUDED.attribution_status,
                verbatim_ratio = EXCLUDED.verbatim_ratio,
                manual_review_required = EXCLUDED.manual_review_required,
                confidence = EXCLUDED.confidence,
                metadata_json = EXCLUDED.metadata_json
            """,
            {**enrichment, "metadata_json": json.dumps(enrichment.get("metadata_json") or {})},
        )

        if run_id is not None and occurrence_enrichment:
            source_occurrence_id = _find_source_occurrence_id(conn, run_id, occurrence_enrichment)
            payload = {
                **occurrence_enrichment,
                "source_occurrence_id": source_occurrence_id,
                "run_id": run_id,
                "metadata_json": json.dumps(occurrence_enrichment.get("metadata_json") or {}),
            }
            cur.execute(
                """
                INSERT INTO source_occurrence_enrichments (
                    source_occurrence_id, run_id, normalized_url, source_role, rank,
                    attribution_status, attribution_score, overlap_status, verbatim_ratio,
                    near_verbatim_ratio, max_sentence_similarity, manual_review_required,
                    metadata_json
                )
                VALUES (
                    %(source_occurrence_id)s, %(run_id)s, %(normalized_url)s,
                    %(source_role)s, %(rank)s, %(attribution_status)s,
                    %(attribution_score)s, %(overlap_status)s, %(verbatim_ratio)s,
                    %(near_verbatim_ratio)s, %(max_sentence_similarity)s,
                    %(manual_review_required)s, %(metadata_json)s::jsonb
                )
                ON CONFLICT (run_id, normalized_url, source_role, rank) DO UPDATE
                SET source_occurrence_id = EXCLUDED.source_occurrence_id,
                    attribution_status = EXCLUDED.attribution_status,
                    attribution_score = EXCLUDED.attribution_score,
                    overlap_status = EXCLUDED.overlap_status,
                    verbatim_ratio = EXCLUDED.verbatim_ratio,
                    near_verbatim_ratio = EXCLUDED.near_verbatim_ratio,
                    max_sentence_similarity = EXCLUDED.max_sentence_similarity,
                    manual_review_required = EXCLUDED.manual_review_required,
                    metadata_json = EXCLUDED.metadata_json
                """,
                payload,
            )
