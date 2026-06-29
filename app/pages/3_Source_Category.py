from __future__ import annotations

import plotly.express as px
import pandas as pd

from app.dashboard_lib.comparison import (
    domain_churn,
    provider_category_change,
    source_category_long,
    top_categories_by_week,
    top_domains_by_week,
)
from app.dashboard_lib.ui import (
    bounded_dataframe,
    caveats,
    chart_explainer_columns,
    chart_refs,
    configure_page,
    csv_preview,
    multi_package_selector,
    package_selector,
    render_context_panel,
    render_png_gallery,
    render_page_description,
    render_page_reference,
    render_plotly_chart,
    role_filter,
    section_note,
    week_header,
)


configure_page("Source Category")

import streamlit as st

UNKNOWN_DOMAIN_QUEUE_LIMIT = 50


def stable_count_sort(df, tie_columns):
    df = df.copy()
    df["count"] = pd.to_numeric(df["count"], errors="coerce").fillna(0)
    sort_columns = ["count", *[column for column in tie_columns if column in df.columns]]
    ascending = [False] + [True] * (len(sort_columns) - 1)
    return df.sort_values(sort_columns, ascending=ascending, kind="mergesort")


def top_unknown_domains(df: pd.DataFrame, limit: int = UNKNOWN_DOMAIN_QUEUE_LIMIT) -> pd.DataFrame:
    if df.empty:
        return df
    sort_column = "total_occurrences" if "total_occurrences" in df.columns else None
    if not sort_column:
        return df.head(limit)
    view = df.copy()
    view[sort_column] = pd.to_numeric(view[sort_column], errors="coerce").fillna(0)
    tie_columns = [column for column in ("domain", "top_provider", "top_pool") if column in view.columns]
    return view.sort_values([sort_column, *tie_columns], ascending=[False, *([True] * len(tie_columns))], kind="mergesort").head(limit)


st.title("Source / Category Dashboard")
package, packages = package_selector()
week_header(package)
render_page_description("source_category")
caveats()

category = csv_preview(package, "data/source_category/source_category_counts.csv")
domains = csv_preview(package, "data/source_category/source_domain_counts_excluding_other.csv")
preferences = csv_preview(package, "data/source_category/provider_source_preferences.csv")
unknowns = csv_preview(package, "unknown_domains_for_review.csv", nrows=1000)
top_unknowns = top_unknown_domains(unknowns)

single_week, multi_week, artifacts = st.tabs(["Selected Week", "Multi-Week Comparison", "Generated Artifacts"])

with single_week:
    st.subheader("Interactive Category View")
    filtered_category = role_filter(category)
    if not filtered_category.empty:
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(
                stable_count_sort(filtered_category, ["source_role", "category"]).head(30),
                x="category",
                y="count",
                color="source_role",
                barmode="group",
                labels={"count": "Source occurrences", "category": "Source category"},
            )
            fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            render_context_panel(
                "Category mix",
                summary="Counts are generated from enriched source occurrences after internal provider infrastructure is filtered out.",
                fields=("source_role", "category", "count", "share"),
                source="data/source_category/source_category_counts.csv",
                notes=("Searched means retrieved/exposed; cited means explicitly referenced in the answer.",),
            )
    with st.expander("Category rows", expanded=False):
        bounded_dataframe(filtered_category, max_rows=200)

    st.subheader("Top Domains Excluding Other")
    filtered_domains = role_filter(domains)
    if not filtered_domains.empty:
        top_domains = stable_count_sort(filtered_domains, ["source_role", "domain", "category"]).head(40)
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(
                top_domains,
                x="domain",
                y="count",
                color="source_role",
                hover_data=["category"],
                labels={"count": "Source occurrences", "domain": "Domain"},
            )
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            render_context_panel(
                "Domain ranking",
                summary="This ranks known-category domains. Unknown or other-category domains are handled in the review queue.",
                fields=("domain", "category", "count", "share_excluding_other_category"),
                source="data/source_category/source_domain_counts_excluding_other.csv",
            )
    with st.expander("Domain rows", expanded=False):
        bounded_dataframe(filtered_domains, max_rows=300)

    st.subheader("Provider Preferences")
    if not preferences.empty:
        pref_type = st.selectbox(
            "Preference type",
            ["category", "domain_excluding_other_category"],
            format_func=lambda value: "Category" if value == "category" else "Domain excluding other category",
        )
        pref = preferences[preferences["type"] == pref_type] if "type" in preferences.columns else preferences
        providers = sorted(pref["provider"].dropna().unique()) if "provider" in pref.columns else []
        selected = st.multiselect("Provider preference filter", providers, default=providers)
        if selected:
            pref = pref[pref["provider"].isin(selected)]
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(
                stable_count_sort(pref, ["provider", "source_role", "type", "value"]).head(40),
                x="value",
                y="count",
                color="provider",
                barmode="group",
                labels={"value": "Category or domain", "count": "Source occurrences"},
            )
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            render_context_panel(
                "Provider preference",
                summary="This view compares what each provider exposed or cited most often inside the selected package.",
                fields=("provider", "source_role", "type", "value", "count", "share"),
                source="data/source_category/provider_source_preferences.csv",
            )
        with st.expander("Provider preference rows", expanded=False):
            bounded_dataframe(pref, max_rows=300)

    st.subheader("Unknown Domain Queue")
    st.caption(f"Showing the top {UNKNOWN_DOMAIN_QUEUE_LIMIT} unresolved domains by total occurrences. Use Manual Review for the full combined queue.")
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(top_unknowns, max_rows=UNKNOWN_DOMAIN_QUEUE_LIMIT)
    with info_col:
        render_context_panel(
            "Manual review queue",
            summary=f"This page shows only the top {UNKNOWN_DOMAIN_QUEUE_LIMIT} unresolved domains so the source/category page stays scannable. The full combined queue remains in Manual Review.",
            fields=("domain", "total_occurrences", "searched_occurrences", "cited_occurrences", "top_provider", "top_pool", "suggested_category"),
            source="unknown_domains_for_review.csv",
        )

with multi_week:
    selected_packages = multi_package_selector(packages)
    if len(selected_packages) < 2:
        st.info("Select at least two packages to compare weekly source movement.")
    else:
        section_note("multiweek_source")
        cat = source_category_long(selected_packages)
        if not cat.empty:
            roles = sorted(cat["source_role"].dropna().unique())
            selected_role = st.selectbox("Source role for category comparison", roles, key="multi-cat-role")
            cat_view = cat[cat["source_role"] == selected_role]
            cat_view = stable_count_sort(cat_view, ["week_start", "week", "category"]).groupby("week", group_keys=False).head(10)
            chart_col, info_col = chart_explainer_columns()
            with chart_col:
                fig = px.bar(
                    cat_view,
                    x="category",
                    y="count",
                    color="week",
                    barmode="group",
                    labels={"count": "Source occurrences", "category": "Source category"},
                )
                fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
                render_plotly_chart(fig)
            with info_col:
                render_context_panel(
                    "Cross-week category mix",
                    summary="Selected packages are normalized into one long table before plotting.",
                    fields=("week", "source_role", "category", "count", "share"),
                    source="data/source_category/source_category_counts.csv",
                )
            with st.expander("Top category rows by week", expanded=False):
                bounded_dataframe(top_categories_by_week(selected_packages, n=10), max_rows=200)

        st.subheader("Provider Category And Domain Differences")
        pref = provider_category_change(selected_packages)
        if not pref.empty:
            comparison_type = st.selectbox(
                "Comparison type",
                ["category", "domain_excluding_other_category"],
                format_func=lambda value: "Provider by category" if value == "category" else "Provider by domain",
            )
            pref_view = pref[pref["type"] == comparison_type].copy()
            roles = sorted(pref_view["source_role"].dropna().unique())
            role = st.selectbox("Source role for provider comparison", roles, key="provider-pref-role")
            pref_view = pref_view[pref_view["source_role"] == role]
            pref_view = stable_count_sort(pref_view, ["week_start", "week", "provider", "type", "value"]).groupby(["week", "provider"], group_keys=False).head(8)
            chart_col, info_col = chart_explainer_columns()
            with chart_col:
                fig = px.bar(
                    pref_view,
                    x="value",
                    y="count",
                    color="week",
                    facet_col="provider",
                    facet_col_wrap=2,
                    barmode="group",
                    labels={"value": "Category or domain", "count": "Source occurrences"},
                )
                fig.update_layout(height=620, margin=dict(l=10, r=10, t=35, b=10))
                render_plotly_chart(fig)
            with info_col:
                render_context_panel(
                    "Provider differences",
                    summary="Facets keep providers comparable without mixing their source-volume profiles into one bar.",
                    fields=("provider", "week", "type", "value", "count", "share"),
                    source="data/source_category/provider_source_preferences.csv",
                )
            with st.expander("Provider comparison rows", expanded=False):
                bounded_dataframe(pref_view, max_rows=300)

        st.subheader("New And Dropped Domains")
        table_col, info_col = chart_explainer_columns()
        with table_col:
            bounded_dataframe(domain_churn(selected_packages), max_rows=20)
        with info_col:
            render_context_panel(
                "Domain churn",
                summary="Adjacent selected packages are compared as sets of known-category domains.",
                fields=("transition", "new_domains", "dropped_domains", "sample_new_domains", "sample_dropped_domains"),
                formulas=("new_domains", "dropped_domains"),
                source="data/source_category/source_domain_counts_excluding_other.csv",
            )

        st.subheader("Top Domains By Week")
        table_col, info_col = chart_explainer_columns()
        with table_col:
            bounded_dataframe(top_domains_by_week(selected_packages, n=10), max_rows=200)
        with info_col:
            render_context_panel(
                "Domain leaderboard",
                summary="This table is the domain-level companion to the category chart.",
                fields=("week", "source_role", "domain", "category", "count"),
                source="data/source_category/source_domain_counts_excluding_other.csv",
            )

with artifacts:
    st.subheader("Generated Source/Category Charts")
    section_note("source_category")
    render_png_gallery(package, chart_refs(package, "source_category"), columns=2)

render_page_reference("source_category")

