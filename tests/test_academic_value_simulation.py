from pathlib import Path

import pytest

from scripts.generate_academic_value_simulation import (
    ChartRef,
    analysis_section,
    build_manifest,
)


def test_analysis_section_requires_200_chars():
    with pytest.raises(ValueError):
        analysis_section("Too short", "../charts/a.png", "太短。")

    text = analysis_section("Enough", "../charts/a.png", "这是专家分析。" * 80)

    assert "![Enough](../charts/a.png)" in text
    assert "专家分析" in text


def test_manifest_marks_unknown_domain_csv_as_review_input(tmp_path):
    out = tmp_path / "package"
    out.mkdir()
    (out / "unknown_domains_for_review.csv").write_text("domain,total_occurrences\nexample.com,2\n", encoding="utf-8")
    (out / "unknown_domains_openai.csv").write_text("domain,total_occurrences\nexample.org,1\n", encoding="utf-8")
    chart_path = out / "charts" / "source_category" / "top_categories_searched.png"
    chart_path.parent.mkdir(parents=True)
    chart_path.write_bytes(b"png")
    data_path = out / "data" / "source_category" / "source_category_counts.csv"
    data_path.parent.mkdir(parents=True)
    data_path.write_text("source_role,category,count,share\nsearched,government,1,1\n", encoding="utf-8")

    manifest = build_manifest(
        out,
        [ChartRef("source.test", "Test", "charts/source_category/top_categories_searched.png", None, "source_category")],
        [],
        [],
        {"planned_cells": 1200},
        Path("outputs/faithful_diversity_9_6_2026_report_gpu"),
    )

    review_paths = {item["relative_path"] for item in manifest["review_inputs"]}
    assert "unknown_domains_for_review.csv" in review_paths
    assert "unknown_domains_openai.csv" in review_paths
    assert manifest["source_data"]["embedding_recomputed"] is False
    assert manifest["batch_scope"][0]["logical_repeats"] == [1, 2, 3]
