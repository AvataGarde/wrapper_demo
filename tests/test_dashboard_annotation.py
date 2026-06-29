from __future__ import annotations

from datetime import datetime

import pandas as pd
import yaml

from app.dashboard_lib.annotation import (
    apply_domain_updates,
    build_enrichment_review_evidence_table,
    validate_annotation_dataframe,
)


def test_annotation_validation_and_apply(tmp_path):
    registry = tmp_path / "domains.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "categories": {"academic": {"description": "Academic"}},
                "suffix_rules": [],
                "internal_sources": {},
                "domains": {},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    upload = pd.DataFrame(
        [
            {
                "domain": "www.example.edu",
                "collaborator_category": "academic",
                "collaborator_publisher": "Example University",
                "collaborator_notes": "Reviewed",
            }
        ]
    )

    validation = validate_annotation_dataframe(upload)
    backup = apply_domain_updates(
        validation.proposed_changes,
        registry_path=registry,
        timestamp=datetime(2026, 6, 27, 12, 0, 0),
    )

    updated = yaml.safe_load(registry.read_text(encoding="utf-8"))
    assert validation.valid is True
    assert validation.actionable_rows == 1
    assert backup.exists()
    assert updated["domains"]["example.edu"]["category"] == "academic"
    assert updated["domains"]["example.edu"]["publisher"] == "Example University"
    assert updated["domains"]["example.edu"]["confidence"] == "collaborator_reviewed"


def test_annotation_validation_requires_domain_and_action_columns():
    validation = validate_annotation_dataframe(pd.DataFrame([{"url": "https://example.org"}]))

    assert validation.valid is False
    assert any("domain" in error for error in validation.errors)
    assert any("action column" in error for error in validation.errors)


def test_enrichment_review_evidence_matches_provider_domain_category():
    review_queue = pd.DataFrame(
        [
            {
                "review_risk_level": "high",
                "provider": "openai",
                "category": "mainstream-news-uk",
                "domain": "example-news.co.uk",
                "occurrences": 12,
            }
        ]
    )
    occurrence_rows = pd.DataFrame(
        [
            {
                "provider": "openai",
                "category": "mainstream-news-uk",
                "domain": "example-news.co.uk",
                "source_role": "searched",
                "rank": 2,
                "repeat_index": 1,
                "prompt_id": "prompt-a",
                "normalized_url": "https://example-news.co.uk/a",
                "title": "Example story",
                "snippet": "A representative page snippet.",
            },
            {
                "provider": "gemini",
                "category": "mainstream-news-uk",
                "domain": "example-news.co.uk",
                "source_role": "cited",
                "rank": 1,
                "repeat_index": 1,
                "prompt_id": "prompt-b",
                "normalized_url": "https://example-news.co.uk/b",
                "title": "Wrong provider",
                "snippet": "Should not be selected for exact provider match.",
            },
        ]
    )

    evidence = build_enrichment_review_evidence_table(review_queue, occurrence_rows)

    assert evidence.loc[0, "evidence_status"] == "sample_url_available"
    assert evidence.loc[0, "suggested_georgia_review_status"] == "review_with_sample_url"
    assert evidence.loc[0, "match_level"] == "provider_domain_category"
    assert evidence.loc[0, "sample_urls"] == "https://example-news.co.uk/a"
    assert "representative page" in evidence.loc[0, "sample_evidence_excerpt"]


def test_enrichment_review_evidence_marks_missing_url_sample():
    review_queue = pd.DataFrame(
        [
            {
                "review_risk_level": "medium",
                "provider": "perplexity",
                "category": "social-media",
                "domain": "missing.example",
                "occurrences": 5,
            }
        ]
    )
    occurrence_rows = pd.DataFrame(
        [
            {
                "provider": "perplexity",
                "category": "social-media",
                "domain": "other.example",
                "normalized_url": "https://other.example/page",
            }
        ]
    )

    evidence = build_enrichment_review_evidence_table(review_queue, occurrence_rows)

    assert evidence.loc[0, "evidence_status"] == "no_matching_url"
    assert evidence.loc[0, "suggested_georgia_review_status"] == "needs_url_sample"
    assert evidence.loc[0, "sample_count"] == 0
    assert evidence.loc[0, "sample_urls"] == ""
