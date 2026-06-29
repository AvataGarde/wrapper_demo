from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.dashboard_lib.package_loader import (
    artifact_exists,
    discover_packages,
    load_package,
    package_manifest_signature,
    safe_artifact_path,
)


def write_manifest(root: Path, *, batch_scope, label: str = "test package") -> None:
    root.mkdir(parents=True)
    (root / "reports").mkdir()
    (root / "charts" / "source_category").mkdir(parents=True)
    (root / "data" / "source_category").mkdir(parents=True)
    (root / "reports" / "source_category_analysis.md").write_text("# Source\n", encoding="utf-8")
    (root / "charts" / "source_category" / "top_categories_searched.png").write_bytes(b"png")
    (root / "data" / "source_category" / "source_category_counts.csv").write_text(
        "source_role,category,count,share\nsearched,government,1,1\n",
        encoding="utf-8",
    )
    (root / "unknown_domains_for_review.csv").write_text("domain,total_occurrences\nexample.com,1\n", encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "generated_at": "2026-06-27T10:00:00+00:00",
        "source_data": {"label": label, "embedding_model": "all-MiniLM-L6-v2"},
        "pipeline_summary": {
            "planned_cells": 1200,
            "status_counts": {"ok": 10, "partial": 2},
            "unknown_domains": 1,
            "source_occurrences": 20,
        },
        "batch_scope": batch_scope,
        "reports": ["reports/source_category_analysis.md"],
        "charts": [
            {
                "id": "source.test",
                "title": "Source test",
                "section": "source_category",
                "relative_path": "charts/source_category/top_categories_searched.png",
            }
        ],
        "data_files": ["data/source_category/source_category_counts.csv"],
        "review_inputs": [{"label": "unknown", "relative_path": "unknown_domains_for_review.csv"}],
        "counts": {"reports": 1, "charts": 1, "data_files": 1, "review_inputs": 1},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_discover_packages_and_load_artifacts(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_a",
        batch_scope=[{"batch_name": "batch-a", "repeat_start": 1, "logical_repeats": [1, 2]}],
        label="A",
    )
    write_manifest(
        tmp_path / "academic_value_simulation_b",
        batch_scope={"batch_name": "batch-b", "repeat_start": 1, "logical_repeats": [1, 2, 3, 4]},
        label="B",
    )

    packages = discover_packages(tmp_path)

    assert [package.label for package in packages] == ["A", "B"]
    assert "collected" in packages[0].display_label
    assert artifact_exists(packages[0], "reports/source_category_analysis.md")
    assert safe_artifact_path(packages[0], "unknown_domains_for_review.csv").exists()


def test_package_manifest_signature_changes_when_packages_change(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_a",
        batch_scope=[{"batch_name": "batch-a", "repeat_start": 1, "logical_repeats": [1]}],
        label="A",
    )
    first_signature = package_manifest_signature(tmp_path)

    write_manifest(
        tmp_path / "academic_value_simulation_b",
        batch_scope=[{"batch_name": "batch-b", "repeat_start": 1, "logical_repeats": [1]}],
        label="B",
    )
    second_signature = package_manifest_signature(tmp_path)

    assert first_signature != second_signature
    assert len(second_signature) == 2
    assert all(item[0].endswith("manifest.json") for item in second_signature)


def test_batch_scope_accepts_dict_and_missing_enrichment_prefix(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_single",
        batch_scope={"batch_name": "phase3-2026-06-15", "repeat_start": 1, "logical_repeats": [1, 2, 3, 4]},
    )

    package = load_package(tmp_path / "academic_value_simulation_single")

    assert len(package.batch_scope) == 1
    assert package.batch_scope[0].batch_name == "phase3-2026-06-15"
    assert package.batch_scope[0].enrichment_prefix == "phase3-2026-06-15"
    assert package.batch_scope[0].logical_repeats == (1, 2, 3, 4)


def test_safe_artifact_path_rejects_escape(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_safe",
        batch_scope=[{"batch_name": "batch-a", "repeat_start": 1, "logical_repeats": [1]}],
    )
    package = load_package(tmp_path / "academic_value_simulation_safe")

    with pytest.raises(ValueError):
        safe_artifact_path(package, "../outside.csv")


def test_known_week_metadata_labels(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-08_2026-06-09",
        batch_scope=[{"batch_name": "batch-a", "repeat_start": 1, "logical_repeats": [1]}],
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-08_2026-06-09")

    assert package.period_label == "2026-06-07 to 2026-06-13"
    assert package.week.collection_label == "2026-06-08/09 batches"

    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-15",
        batch_scope=[{"batch_name": "batch-b", "repeat_start": 1, "logical_repeats": [1]}],
    )
    package_0615 = load_package(tmp_path / "academic_value_simulation_2026-06-15")

    assert package_0615.period_label == "2026-06-14 to 2026-06-20"
    assert package_0615.week.collection_label == "2026-06-15 batch"

    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-24",
        batch_scope=[{"batch_name": "batch-c", "repeat_start": 1, "logical_repeats": [1]}],
    )
    package_0624 = load_package(tmp_path / "academic_value_simulation_2026-06-24")

    assert package_0624.period_label == "2026-06-21 to 2026-06-27"
    assert package_0624.week.collection_label == "2026-06-24/25 package"


def test_unknown_package_date_uses_sunday_to_saturday_calendar_week(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-28",
        batch_scope=[{"batch_name": "batch-a", "repeat_start": 1, "logical_repeats": [1]}],
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-28")

    assert package.period_label == "2026-06-28 to 2026-07-04"
    assert package.week.run_anchor == "2026-06-28"
