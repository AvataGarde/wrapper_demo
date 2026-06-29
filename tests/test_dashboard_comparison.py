from __future__ import annotations

import json
from pathlib import Path

from app.dashboard_lib.comparison import (
    diversity_trend,
    domain_churn,
    provider_category_change,
    top_categories_by_week,
    top_domains_by_week,
)
from app.dashboard_lib.package_loader import load_package


def write_package(root: Path, *, category: str, domain: str, provider_domain: str) -> None:
    root.mkdir(parents=True)
    (root / "data" / "source_category").mkdir(parents=True)
    (root / "data" / "faithful_diversity").mkdir(parents=True)
    (root / "data" / "source_category" / "source_category_counts.csv").write_text(
        f"source_role,category,count,share\nsearched,{category},10,1\ncited,{category},4,1\n",
        encoding="utf-8",
    )
    (root / "data" / "source_category" / "source_domain_counts_excluding_other.csv").write_text(
        f"source_role,domain,category,count,share_excluding_other_category\nsearched,{domain},{category},10,1\n",
        encoding="utf-8",
    )
    (root / "data" / "source_category" / "provider_source_preferences.csv").write_text(
        "source_role,provider,type,value,count,share\n"
        f"searched,openai,category,{category},7,0.7\n"
        f"searched,openai,domain_excluding_other_category,{provider_domain},5,0.5\n",
        encoding="utf-8",
    )
    (root / "data" / "faithful_diversity" / "provider_repeat_diversity_summary.csv").write_text(
        "repeat_index,provider,source_role,runs,mean_semantic_diversity_score,mean_redundancy_score,mean_effective_domains\n"
        "1,openai,searched,1,0.7,0.3,5\n",
        encoding="utf-8",
    )
    manifest = {
        "schema_version": 1,
        "generated_at": "2026-06-27T10:00:00+00:00",
        "source_data": {"label": root.name},
        "pipeline_summary": {"planned_cells": 1, "status_counts": {"ok": 1}},
        "batch_scope": {"batch_name": "batch", "repeat_start": 1, "logical_repeats": [1]},
        "reports": [],
        "charts": [],
        "data_files": [],
        "review_inputs": [],
        "counts": {"reports": 0, "charts": 0, "data_files": 0, "review_inputs": 0},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_multi_week_category_provider_domain_and_diversity(tmp_path):
    write_package(
        tmp_path / "academic_value_simulation_2026-06-15",
        category="government",
        domain="gov.uk",
        provider_domain="gov.uk",
    )
    write_package(
        tmp_path / "academic_value_simulation_2026-06-24",
        category="academic",
        domain="example.edu",
        provider_domain="example.edu",
    )
    packages = [
        load_package(tmp_path / "academic_value_simulation_2026-06-15"),
        load_package(tmp_path / "academic_value_simulation_2026-06-24"),
    ]

    categories = top_categories_by_week(packages)
    provider = provider_category_change(packages)
    churn = domain_churn(packages)
    diversity = diversity_trend(packages)

    assert set(categories["category"]) == {"government", "academic"}
    assert set(provider["value"]) >= {"government", "academic", "gov.uk", "example.edu"}
    assert churn.loc[0, "new_domains"] == 1
    assert churn.loc[0, "dropped_domains"] == 1
    assert diversity.loc[0, "mean_semantic_diversity_score"] == 0.7


def test_top_domains_by_week_uses_stable_tie_breakers(tmp_path):
    root = tmp_path / "academic_value_simulation_2026-06-24"
    write_package(root, category="news", domain="zeta.example", provider_domain="zeta.example")
    (root / "data" / "source_category" / "source_domain_counts_excluding_other.csv").write_text(
        "source_role,domain,category,count,share_excluding_other_category\n"
        "searched,zeta.example,news,10,0.5\n"
        "searched,alpha.example,news,10,0.5\n",
        encoding="utf-8",
    )
    package = load_package(root)

    domains = top_domains_by_week([package], n=2)

    assert list(domains["domain"]) == ["alpha.example", "zeta.example"]
