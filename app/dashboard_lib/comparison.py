from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pandas as pd

from app.dashboard_lib.package_loader import DashboardPackage, load_csv_artifact
from app.dashboard_lib.week_metadata import sort_key_for_package


def sorted_packages(packages: Iterable[DashboardPackage]) -> list[DashboardPackage]:
    return sorted(packages, key=sort_key_for_package)


def package_label_columns(package: DashboardPackage) -> dict[str, Any]:
    return {
        "package": package.name,
        "week": package.week.period_label,
        "week_start": package.week.period_start.isoformat(),
        "week_end": package.week.period_end.isoformat(),
        "collection": package.week.collection_label,
        "display_label": package.display_label,
    }


def load_weekly_csv(
    packages: Iterable[DashboardPackage],
    relative_path: str,
    *,
    nrows: int | None = None,
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for package in sorted_packages(packages):
        try:
            df = load_csv_artifact(package, relative_path, nrows=nrows)
        except Exception:
            df = pd.DataFrame()
        if df.empty:
            continue
        for column, value in package_label_columns(package).items():
            df[column] = value
        frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def source_category_long(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    return load_weekly_csv(packages, "data/source_category/source_category_counts.csv")


def source_domain_long(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    return load_weekly_csv(packages, "data/source_category/source_domain_counts_excluding_other.csv")


def provider_preferences_long(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    return load_weekly_csv(packages, "data/source_category/provider_source_preferences.csv")


def source_occurrences_long(packages: Iterable[DashboardPackage], *, nrows: int | None = None) -> pd.DataFrame:
    return load_weekly_csv(packages, "data/source_category/source_occurrences_all.csv", nrows=nrows)


def diversity_long(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    return load_weekly_csv(packages, "data/faithful_diversity/provider_repeat_diversity_summary.csv")


def relevance_long(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    return load_weekly_csv(packages, "data/faithful_diversity/provider_repeat_relevance_summary.csv")


def top_categories_by_week(packages: Iterable[DashboardPackage], *, n: int = 10) -> pd.DataFrame:
    df = source_category_long(packages)
    if df.empty:
        return df
    df["count"] = pd.to_numeric(df["count"], errors="coerce").fillna(0)
    return (
        df.sort_values(["week_start", "source_role", "count", "category"], ascending=[True, True, False, True], kind="mergesort")
        .groupby(["week", "source_role"], as_index=False, group_keys=False)
        .head(n)
    )


def top_domains_by_week(packages: Iterable[DashboardPackage], *, n: int = 10) -> pd.DataFrame:
    df = source_domain_long(packages)
    if df.empty:
        return df
    df["count"] = pd.to_numeric(df["count"], errors="coerce").fillna(0)
    return (
        df.sort_values(["week_start", "source_role", "count", "domain", "category"], ascending=[True, True, False, True, True], kind="mergesort")
        .groupby(["week", "source_role"], as_index=False, group_keys=False)
        .head(n)
    )


def provider_category_change(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    df = provider_preferences_long(packages)
    if df.empty or "type" not in df.columns:
        return df
    df = df[df["type"].isin(["category", "domain_excluding_other_category"])].copy()
    if df.empty:
        return df
    df["count"] = pd.to_numeric(df["count"], errors="coerce").fillna(0)
    return df.sort_values(
        ["week_start", "source_role", "provider", "type", "count", "value"],
        ascending=[True, True, True, True, False, True],
        kind="mergesort",
    )


def domain_churn(packages: Iterable[DashboardPackage], *, sample_size: int = 8) -> pd.DataFrame:
    ordered = sorted_packages(packages)
    rows: list[dict[str, Any]] = []
    for previous, current in zip(ordered, ordered[1:]):
        previous_domains = _domain_set(previous)
        current_domains = _domain_set(current)
        new_domains = sorted(current_domains - previous_domains)
        dropped_domains = sorted(previous_domains - current_domains)
        rows.append(
            {
                "transition": f"{previous.week.period_label} -> {current.week.period_label}",
                "previous_week": previous.week.period_label,
                "current_week": current.week.period_label,
                "previous_domains": len(previous_domains),
                "current_domains": len(current_domains),
                "new_domains": len(new_domains),
                "dropped_domains": len(dropped_domains),
                "sample_new_domains": ", ".join(new_domains[:sample_size]),
                "sample_dropped_domains": ", ".join(dropped_domains[:sample_size]),
            }
        )
    return pd.DataFrame(rows)


def _domain_set(package: DashboardPackage) -> set[str]:
    domains = load_csv_artifact(package, "data/source_category/source_domain_counts_excluding_other.csv")
    if domains.empty or "domain" not in domains.columns:
        occurrences = load_csv_artifact(package, "data/source_category/source_occurrences_all.csv", nrows=None)
        if occurrences.empty or "domain" not in occurrences.columns:
            return set()
        return {str(value) for value in occurrences["domain"].dropna().unique() if str(value)}
    return {str(value) for value in domains["domain"].dropna().unique() if str(value)}


def diversity_trend(packages: Iterable[DashboardPackage]) -> pd.DataFrame:
    df = diversity_long(packages)
    if df.empty:
        return df
    metrics = [
        "mean_semantic_diversity_score",
        "mean_redundancy_score",
        "mean_effective_domains",
    ]
    for metric in metrics:
        if metric in df.columns:
            df[metric] = pd.to_numeric(df[metric], errors="coerce")
    group_cols = ["week", "week_start", "provider", "source_role"]
    available = [metric for metric in metrics if metric in df.columns]
    if not available:
        return df
    return df.groupby(group_cols, dropna=False)[available].mean().reset_index()
