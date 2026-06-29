from src.enrichment.license_signals import detect_license_signals
from src.enrichment.opt_out import detect_opt_out
from src.enrichment.overlap import overlap_analysis, verbatim_ratio
from src.enrichment.partner import detect_partner_status
from src.enrichment.paywall import detect_paywall
from src.enrichment.fetch import FetchResult
from src.enrichment.classify import classify_source
from src.enrichment.pipeline import enrich_url, iter_response_source_occurrences
from src.enrichment.jsonl import dumps_jsonl
from src.enrichment.qa import summarize_enrichment
from src.enrichment.text_basis import apply_analysis_text_basis, analysis_text_from_record
from src.enrichment.domain_summary import build_domain_summary
from src.enrichment.policy_template import build_policy_template_rows
from src.enrichment.source_policy_import import (
    merge_policy_entries,
    read_policy_template_csv,
    row_to_policy_entry,
)
from src.enrichment.review_queue import build_review_rows
from src.enrichment.robots import check_robots
from src.enrichment.attribution import analyze_attribution
from src.schema import Search_Result, StandardResponse
import json


def test_detect_license_signals_finds_creative_commons():
    html = '<a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC BY</a>'

    result = detect_license_signals(html)

    assert result["license_status"] == "open_license"
    assert result["cc_license"] is True


def test_verbatim_ratio_matches_answer_ngrams():
    answer = "one two three four five six seven eight nine"
    source = "zero one two three four five six seven eight nine ten"

    assert verbatim_ratio(answer, source, n=4) == 1.0


def test_detect_paywall_from_schema_and_text():
    html = """
    <script type="application/ld+json">
    {"@type":"NewsArticle","isAccessibleForFree":false}
    </script>
    <p>Subscribe to continue reading this article.</p>
    """

    result = detect_paywall(html)

    assert result["is_accessible_for_free"] is False
    assert result["paywall_status"] == "paywalled_or_metered"
    assert result["paywall_evidence"]["paywall"]


def test_detect_opt_out_from_meta_and_robots():
    html = '<meta name="robots" content="noai, noimageai">'
    robots = {
        "ai_bot_blocked": True,
        "robots_url": "https://example.com/robots.txt",
        "blocked_ai_agents": ["GPTBot"],
    }

    result = detect_opt_out(html, headers={"x-robots-tag": "noai"}, robots_data=robots)

    assert result["opt_out_status"] == "opt_out_signal"
    assert result["tdm_reservation"] == "noai_marker"
    assert len(result["opt_out_evidence"]) >= 2


def test_partner_status_uses_registry_before_heuristics():
    result = detect_partner_status(
        "https://news.example/article",
        policies={
            "domains": {
                "news.example": {
                    "partner_status": "known_partner",
                    "partner_provider": "openai",
                    "source": "https://news.example/notice",
                }
            }
        },
    )

    assert result["partner_status"] == "known_partner"
    assert result["partner_provider"] == "openai"
    assert result["partner_evidence"][0]["type"] == "registry"


def test_classify_source_does_not_write_ideology_marker():
    guardian = classify_source("https://www.theguardian.com/politics/article")
    reviewed_other = classify_source("https://rac.co.uk/advice")

    assert guardian["ideology_marker"] is None
    assert reviewed_other["category"] == "other"
    assert reviewed_other["category_confidence"] == "reviewed_other"
    assert reviewed_other["manual_review_required"] is False


def test_enrichment_source_iteration_skips_internal_sources():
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
            Search_Result(url="https://www.gov.uk/b"),
        ],
    )

    occurrences = list(iter_response_source_occurrences(response, source_role="both"))

    assert len(occurrences) == 2
    assert {occurrence.source_role for occurrence in occurrences} == {"searched", "cited"}
    assert all("vertexaisearch.cloud.google.com" not in occurrence.url for occurrence in occurrences)


def test_manual_source_policy_overrides_enrichment(monkeypatch):
    html = """
    <html>
      <head><title>Example</title></head>
      <body><article><p>Subscribe to continue reading this article.</p></article></body>
    </html>
    """

    def fake_fetch(url, timeout=15, use_cache=True):
        return FetchResult(
            url=url,
            normalized_url=url,
            resolved_url=url,
            fetched_at="2026-06-06T00:00:00+00:00",
            fetch_status="ok",
            http_status=200,
            content_type="text/html",
            html=html,
            response_headers={},
        )

    monkeypatch.setattr("src.enrichment.pipeline.fetch_url", fake_fetch)
    monkeypatch.setattr("src.enrichment.pipeline.check_robots", lambda url, **kwargs: {
        "robots_allowed": True,
        "robots_url": "https://policy.example/robots.txt",
        "ai_bot_blocked": False,
        "robots_fetch_status": "not_found",
        "blocked_ai_agents": [],
    })
    monkeypatch.setattr("src.enrichment.pipeline.source_policy_for_url", lambda url: {
        "domain": "policy.example",
        "matched_domain": "policy.example",
        "source": "https://policy.example/notice",
        "reviewed_at": "2026-06-06",
        "confidence": "manual_verified",
        "policy": {
            "license_status": "structured_license_signal",
            "license_url": "https://policy.example/license",
            "paywall_status": "free_access_signal",
            "is_accessible_for_free": True,
            "tdm_reservation": "no_signal",
            "partner_status": "known_partner",
            "partner_provider": "openai",
        },
    })

    record = enrich_url("https://policy.example/article", fetch=True)
    enrichment = record["source_enrichment"]
    metadata = enrichment["metadata_json"]

    assert enrichment["license_status"] == "structured_license_signal"
    assert enrichment["license_url"] == "https://policy.example/license"
    assert enrichment["paywall_status"] == "free_access_signal"
    assert enrichment["tdm_reservation"] == "no_signal"
    assert enrichment["partner_status"] == "known_partner"
    assert metadata["source_policy"]["type"] == "manual_policy_registry"
    assert metadata["source_policy"]["values"]["partner_provider"] == "openai"


def test_near_verbatim_overlap_detects_light_rewrite():
    answer = "The committee said the proposed reforms would materially weaken local accountability."
    source = "The committee said that the proposed reforms would materially weaken local accountability."

    result = overlap_analysis(answer, source)

    assert result["overlap_status"] in {"moderate_overlap", "high_overlap"}
    assert result["max_sentence_similarity"] >= 0.9


def test_attribution_detects_explicit_cite_tag():
    answer = '<cite url="https://example.com/story">Example reported the decision.</cite>'

    result = analyze_attribution(answer, "https://example.com/story")

    assert result["attribution_status"] == "explicit_cite_tag"
    assert result["attribution_score"] == 1.0


def test_enrich_url_without_fetch_returns_status_record():
    record = enrich_url(
        "https://www.theguardian.com/example",
        answer="theguardian.com reported this.",
        title_hint="Example",
        fetch=False,
    )

    assert record["source_document"]["fetch_status"] == "not_fetched"
    assert record["source_enrichment"]["domain"] == "theguardian.com"
    assert record["source_enrichment"]["category"] == "mainstream-news-uk"
    assert record["source_occurrence_enrichment"]["attribution_status"] == "domain_mentioned"
    assert record["source_occurrence_enrichment"]["analysis_text_basis"] == "title"
    assert record["source_occurrence_enrichment"]["content_available_for_analysis"] is False
    assert record["source_occurrence_enrichment"]["text_available_for_analysis"] is True


def test_enrich_url_uses_provider_snippet_as_analysis_text_when_fetch_fails():
    record = enrich_url(
        "https://example.com/article",
        answer="The answer discusses the proposed reforms.",
        title_hint="Example Article",
        source_snippet="The proposed reforms would materially weaken local accountability.",
        fetch=False,
    )

    occurrence = record["source_occurrence_enrichment"]
    metadata = occurrence["metadata_json"]
    assert occurrence["analysis_text_basis"] == "provider_snippet"
    assert occurrence["content_available_for_analysis"] is True
    assert metadata["analysis_text"] == "The proposed reforms would materially weaken local accountability."
    assert analysis_text_from_record(record) == metadata["analysis_text"]


def test_apply_analysis_text_basis_marks_title_only_as_low_quality_fallback():
    record = {
        "source_document": {
            "normalized_url": "https://example.com/a",
            "title": "Only a title",
            "main_text": "",
            "metadata_json": {},
        },
        "source_enrichment": {"domain": "example.com"},
        "source_occurrence_enrichment": {"metadata_json": {"source_snippet": ""}},
    }

    updated = apply_analysis_text_basis(record)
    occurrence = updated["source_occurrence_enrichment"]

    assert occurrence["analysis_text_basis"] == "title"
    assert occurrence["content_available_for_analysis"] is False
    assert occurrence["text_available_for_analysis"] is True


def test_enrich_url_uses_fetched_page_signals(monkeypatch):
    html = """
    <html>
      <head>
        <title>Example Article</title>
        <meta name="robots" content="noai">
        <script type="application/ld+json">
        {"@type":"NewsArticle","isAccessibleForFree":false,"license":"https://creativecommons.org/licenses/by/4.0/"}
        </script>
        <a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC BY</a>
      </head>
      <body>
        <article>
          <p>In partnership with Example Studio, the investigation found the proposed reforms would materially weaken local accountability.</p>
          <p>Subscribe to continue reading this article.</p>
        </article>
      </body>
    </html>
    """

    def fake_fetch(url, timeout=15, use_cache=True):
        return FetchResult(
            url=url,
            normalized_url=url,
            resolved_url=url,
            fetched_at="2026-06-06T00:00:00+00:00",
            fetch_status="ok",
            http_status=200,
            content_type="text/html",
            html=html,
            response_headers={"x-robots-tag": "noai"},
        )

    monkeypatch.setattr("src.enrichment.pipeline.fetch_url", fake_fetch)
    monkeypatch.setattr("src.enrichment.pipeline.check_robots", lambda url, **kwargs: {
        "robots_allowed": False,
        "robots_url": "https://example.com/robots.txt",
        "ai_bot_blocked": True,
        "robots_fetch_status": "ok",
        "blocked_ai_agents": ["GPTBot"],
    })

    answer = (
        '<cite url="https://example.com/article">'
        "The investigation found the proposed reforms would materially weaken local accountability."
        "</cite>"
    )
    record = enrich_url(
        "https://example.com/article",
        answer=answer,
        source_role="cited",
        rank=1,
        fetch=True,
    )

    enrichment = record["source_enrichment"]
    occurrence = record["source_occurrence_enrichment"]
    assert enrichment["license_status"] == "open_license"
    assert enrichment["paywall_status"] == "paywalled_or_metered"
    assert enrichment["tdm_reservation"] == "noai_marker"
    assert enrichment["partner_status"] == "partner_signal"
    assert enrichment["metadata_json"]["review"]["review_risk_level"] == "high"
    assert "ai_or_tdm_opt_out_signal" in enrichment["metadata_json"]["review"]["review_reason_flat"]
    assert occurrence["attribution_status"] == "explicit_cite_tag"
    assert occurrence["overlap_status"] in {"moderate_overlap", "high_overlap"}
    assert occurrence["manual_review_required"] is True


def test_enrich_url_strips_nul_bytes(monkeypatch):
    def fake_fetch(url, timeout=15, use_cache=True):
        return FetchResult(
            url=url,
            normalized_url=url,
            resolved_url=url,
            fetched_at="2026-06-06T00:00:00+00:00",
            fetch_status="ok",
            http_status=200,
            content_type="text/html",
            html="<html><title>A\x00B</title><article><p>Hello\x00 world.</p></article></html>",
            response_headers={},
        )

    monkeypatch.setattr("src.enrichment.pipeline.fetch_url", fake_fetch)
    monkeypatch.setattr("src.enrichment.pipeline.check_robots", lambda url, **kwargs: {
        "robots_allowed": True,
        "robots_url": "https://example.com/robots.txt",
        "ai_bot_blocked": False,
        "robots_fetch_status": "not_found",
        "blocked_ai_agents": [],
    })

    record = enrich_url("https://example.com/article", fetch=True)
    serialized = json.dumps(record)

    assert "\\u0000" not in serialized
    assert "\x00" not in serialized


def test_robots_cache_reuses_cached_result(tmp_path, monkeypatch):
    monkeypatch.setattr("src.enrichment.robots.ROBOTS_CACHE_DIR", tmp_path)

    calls = {"count": 0}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size=-1):
            calls["count"] += 1
            return b"User-agent: GPTBot\nDisallow: /\n"

    monkeypatch.setattr("src.enrichment.robots.urlopen", lambda req, timeout=10: FakeResponse())

    first = check_robots("https://example.com/story", use_cache=True)
    second = check_robots("https://example.com/other", use_cache=True)

    assert first["ai_bot_blocked"] is True
    assert second["ai_bot_blocked"] is True
    assert calls["count"] == 1


def test_enrichment_qa_summary_counts_statuses(tmp_path):
    path = tmp_path / "enrichment.jsonl"
    records = [
        {
            "provider": "openai",
            "prompt_id": "p1",
            "source_document": {
                "normalized_url": "https://example.com/a",
                "fetch_status": "ok",
                "http_status": 200,
                "title": "A",
                "main_text": "Fetched article text",
            },
            "source_enrichment": {
                "domain": "example.com",
                "license_status": "open_license",
                "paywall_status": "free_access_signal",
                "tdm_reservation": "no_signal",
                "partner_status": "no_signal",
                "manual_review_required": False,
                "metadata_json": {
                    "uncertainty_flags": [],
                    "review": {"review_risk_level": "none", "review_reason_flat": []},
                },
            },
            "source_occurrence_enrichment": {
                "attribution_status": "explicit_cite_tag",
                "overlap_status": "low_overlap",
                "verbatim_ratio": 0.1,
                "near_verbatim_ratio": 0.0,
                "metadata_json": {"analysis_text_basis": "fetched_main_text"},
            },
        },
        {
            "provider": "gemini",
            "prompt_id": "p2",
            "source_document": {
                "normalized_url": "https://blocked.example/b",
                "fetch_status": "http_error",
                "http_status": 403,
                "title": "B",
            },
            "source_enrichment": {
                "domain": "blocked.example",
                "license_status": "unknown",
                "paywall_status": "unknown",
                "tdm_reservation": "unknown",
                "partner_status": "unknown",
                "manual_review_required": True,
                "metadata_json": {
                    "uncertainty_flags": ["fetch_http_error", "license_unknown"],
                    "review": {
                        "review_risk_level": "high",
                        "review_reason_flat": ["fetch_http_error", "license_unknown"],
                    },
                },
            },
            "source_occurrence_enrichment": {
                "attribution_status": "generic_numeric_citation_only",
                "overlap_status": "no_detected_overlap",
                "verbatim_ratio": 0.0,
                "near_verbatim_ratio": 0.0,
                "metadata_json": {
                    "source_snippet": "Blocked article snippet",
                    "analysis_text_basis": "provider_snippet",
                    "analysis_text": "Blocked article snippet",
                    "content_available_for_analysis": True,
                    "text_available_for_analysis": True,
                },
            },
        },
    ]
    path.write_text("\n".join(json.dumps(record) for record in records), encoding="utf-8")

    summary = summarize_enrichment(path)

    assert summary["total_records"] == 2
    assert summary["rates"]["manual_review_rate"] == 0.5
    assert {"value": "http_error", "count": 1} in summary["distributions"]["fetch_status"]
    assert {"value": "license_unknown", "count": 1} in summary["distributions"]["uncertainty_flags"]
    assert {"value": "high", "count": 1} in summary["distributions"]["review_risk_level"]
    assert {"value": "fetch_http_error", "count": 1} in summary["distributions"]["review_reasons"]
    assert summary["rates"]["content_or_snippet_rate"] == 1.0
    assert summary["rates"]["text_available_rate"] == 1.0
    assert {"value": "provider_snippet", "count": 1} in summary["distributions"]["analysis_text_basis"]


def test_jsonl_dump_escapes_unicode_line_separators():
    text = dumps_jsonl({"text": "first\u2028second\u2029third"})

    assert "\u2028" not in text
    assert "\u2029" not in text
    assert "\\u2028" in text
    assert "\\u2029" in text


def test_review_queue_filters_high_risk_rows(tmp_path):
    path = tmp_path / "enrichment.jsonl"
    high = {
        "path": "run-a.json",
        "provider": "anthropic",
        "prompt_id": "p1",
        "enrichment_key": "run-a|cited|1|https://example.com/a",
        "source_document": {
            "normalized_url": "https://example.com/a",
            "fetch_status": "ok",
            "http_status": 200,
            "title": "A",
        },
        "source_enrichment": {
            "domain": "example.com",
            "category": "news",
            "license_status": "restricted_terms_signal",
            "license_url": None,
            "paywall_status": "unknown",
            "tdm_reservation": "robots_ai_block",
            "robots_allowed": False,
            "ai_bot_blocked": True,
            "partner_status": "no_signal",
            "metadata_json": {
                "review": {
                    "review_risk_level": "high",
                    "review_reason_flat": ["restricted_license_terms", "ai_or_tdm_opt_out_signal"],
                },
                "robots": {"blocked_ai_agents": ["GPTBot"]},
                "license": {
                    "restricted_terms": [{"context": "May not be reproduced without permission."}]
                },
            },
        },
        "source_occurrence_enrichment": {
            "source_role": "cited",
            "rank": 1,
            "source_visibility": "full_pool",
            "attribution_status": "explicit_cite_tag",
            "attribution_score": 1.0,
            "overlap_status": "no_detected_overlap",
            "verbatim_ratio": 0.0,
            "near_verbatim_ratio": 0.0,
            "max_sentence_similarity": 0.0,
        },
    }
    medium = {
        **high,
        "enrichment_key": "run-b|cited|2|https://example.com/b",
        "source_document": {**high["source_document"], "normalized_url": "https://example.com/b"},
        "source_enrichment": {
            **high["source_enrichment"],
            "metadata_json": {
                "review": {
                    "review_risk_level": "medium",
                    "review_reason_flat": ["paywalled_or_metered"],
                }
            },
        },
    }
    path.write_text(dumps_jsonl(high) + "\n" + dumps_jsonl(medium) + "\n", encoding="utf-8")

    rows = build_review_rows(path, risk_levels={"high"}, reason_contains=["tdm"])

    assert len(rows) == 1
    assert rows[0]["risk_level"] == "high"
    assert rows[0]["blocked_ai_agents"] == "GPTBot"
    assert "restricted_license_terms" in rows[0]["review_reasons"]


def test_domain_summary_aggregates_indicators(tmp_path):
    path = tmp_path / "enrichment.jsonl"
    rows = []
    for idx, risk in enumerate(["high", "high", "medium", "low"], start=1):
        rows.append({
            "provider": "openai" if idx < 4 else "anthropic",
            "prompt_id": f"p{idx}",
            "source_document": {
                "normalized_url": f"https://example.com/{idx}",
                "fetch_status": "ok",
                "http_status": 200,
                "title": f"Article {idx}",
            },
            "source_enrichment": {
                "domain": "example.com",
                "category": "mainstream-news",
                "license_status": "unknown" if idx < 3 else "copyright_notice_no_open_license",
                "paywall_status": "paywalled_or_metered" if idx == 1 else "unknown",
                "tdm_reservation": "robots_ai_block" if idx < 3 else "no_signal",
                "partner_status": "no_signal",
                "metadata_json": {
                    "review": {
                        "review_risk_level": risk,
                        "review_reason_flat": ["ai_or_tdm_opt_out_signal"] if idx < 3 else [],
                    }
                },
            },
            "source_occurrence_enrichment": {
                "attribution_status": "not_visible_in_answer_text" if idx == 3 else "explicit_cite_tag",
                "overlap_status": "moderate_overlap" if idx == 2 else "no_detected_overlap",
            },
        })
    path.write_text("\n".join(dumps_jsonl(row) for row in rows), encoding="utf-8")

    summary = build_domain_summary(path)

    assert len(summary) == 1
    row = summary[0]
    assert row["domain"] == "example.com"
    assert row["occurrences"] == 4
    assert row["unique_urls"] == 4
    assert row["opt_out_rate"] == 0.5
    assert row["high_risk_rate"] == 0.5
    assert row["overlap_review_rate"] == 0.25
    assert row["review_priority"] == "high"


def test_policy_template_exports_review_columns(tmp_path):
    path = tmp_path / "enrichment.jsonl"
    record = {
        "provider": "openai",
        "prompt_id": "p1",
        "source_document": {
            "normalized_url": "https://example.com/a",
            "fetch_status": "ok",
            "http_status": 200,
            "title": "A",
        },
        "source_enrichment": {
            "domain": "example.com",
            "category": "mainstream-news",
            "license_status": "unknown",
            "paywall_status": "unknown",
            "tdm_reservation": "robots_ai_block",
            "partner_status": "unknown",
            "metadata_json": {
                "review": {
                    "review_risk_level": "high",
                    "review_reason_flat": ["ai_or_tdm_opt_out_signal", "license_unknown"],
                }
            },
        },
        "source_occurrence_enrichment": {
            "attribution_status": "not_visible_in_answer_text",
            "overlap_status": "no_detected_overlap",
        },
    }
    path.write_text(
        dumps_jsonl(record) + "\n" + dumps_jsonl(record) + "\n" + dumps_jsonl(record) + "\n",
        encoding="utf-8",
    )

    rows = build_policy_template_rows(path, min_occurrences=3)

    assert len(rows) == 1
    assert rows[0]["domain"] == "example.com"
    assert rows[0]["review_priority"] == "high"
    assert "ai_or_tdm_opt_out_signal" in rows[0]["top_review_reasons"]
    assert rows[0]["license_status"] == ""


def test_source_policy_import_skips_blank_policy_rows():
    row = {
        "domain": "example.com",
        "evidence_url": "https://example.com/policy",
        "license_status": "",
        "paywall_status": "",
    }

    assert row_to_policy_entry(row) is None


def test_source_policy_import_requires_evidence_url_for_policy_values():
    row = {
        "domain": "example.com",
        "evidence_url": "",
        "license_status": "open_license",
    }

    try:
        row_to_policy_entry(row)
    except ValueError as exc:
        assert "no evidence_url" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


def test_source_policy_import_csv_and_merge(tmp_path):
    csv_path = tmp_path / "policy.csv"
    csv_path.write_text(
        "domain,evidence_url,reviewed_at,reviewer,confidence,notes,license_status,is_accessible_for_free,tdm_reservation,partner_status\n"
        "example.com,https://example.com/policy,2026-06-06,tz,manual_verified,Checked,open_license,true,no_signal,known_partner\n",
        encoding="utf-8",
    )

    entries = read_policy_template_csv(csv_path)
    merged = merge_policy_entries(
        {"domains": {"example.com": {"policy": {"paywall_status": "unknown"}}}},
        entries,
    )
    policy = merged["domains"]["example.com"]["policy"]

    assert len(entries) == 1
    assert policy["paywall_status"] == "unknown"
    assert policy["license_status"] == "open_license"
    assert policy["is_accessible_for_free"] is True
    assert policy["tdm_reservation"] == "no_signal"
    assert policy["partner_status"] == "known_partner"
    assert merged["domains"]["example.com"]["source"] == "https://example.com/policy"
