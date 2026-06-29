from scripts.archive.generate_0608_reports import (
    add_table,
    interpret_review_reasons,
    unknown_queue_filename,
)
from scripts.archive.reclassify_enrichment_sources import reclassify_record, refresh_review


def test_refresh_review_only_removes_category_uncertainty():
    review = {
        "review_reasons": {
            "high": [],
            "medium": ["paywalled_or_metered"],
            "low": ["domain_category_uncertain", "license_unknown"],
        }
    }

    updated = refresh_review(review, category_uncertain=False)

    assert updated["review_risk_level"] == "medium"
    assert updated["manual_review_required"] is True
    assert updated["review_reasons"]["low"] == ["license_unknown"]
    assert "domain_category_uncertain" not in updated["review_reason_flat"]


def test_reclassify_record_uses_reviewed_other_without_ideology():
    record = {
        "provider": "openai",
        "prompt_id": "example",
        "source_document": {"normalized_url": "https://rac.co.uk/advice"},
        "source_enrichment": {
            "domain": "rac.co.uk",
            "category": "other",
            "ideology_marker": "right",
            "metadata_json": {
                "review": {
                    "review_reasons": {
                        "high": [],
                        "medium": [],
                        "low": ["domain_category_uncertain"],
                    }
                }
            },
        },
        "source_occurrence_enrichment": {"metadata_json": {}},
    }

    updated = reclassify_record(record, classified_at="2026-06-08T00:00:00+00:00")

    assert updated is not None
    source = updated["source_enrichment"]
    review = source["metadata_json"]["review"]
    assert source["category"] == "other"
    assert source["category_confidence"] == "reviewed_other"
    assert source["ideology_marker"] is None
    assert source["manual_review_required"] is False
    assert review["review_risk_level"] == "none"


def test_add_table_always_writes_explanation():
    lines = []

    add_table(
        lines,
        "Example",
        ["name", "count"],
        [["a", 1]],
        "Read it.",
        "This is the interpretation.",
    )

    rendered = "\n".join(lines)
    assert "| name | count |" in rendered
    assert "**如何阅读。** Read it." in rendered
    assert "**数据解读。** This is the interpretation." in rendered


def test_unknown_queue_filename_is_stable_for_combined_scope():
    assert unknown_queue_filename("combined") == "unknown_domains_combined.csv"


def test_review_reason_interpretation_explains_unknown_caveat():
    rendered = interpret_review_reasons([["paywall_unknown", 1, 2, 3]])

    assert "没有足够信号判断是否 paywall" in rendered
    assert "不是最终法律判断" in rendered
