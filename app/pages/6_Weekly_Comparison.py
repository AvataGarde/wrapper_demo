from __future__ import annotations

import pandas as pd
import plotly.express as px

from app.dashboard_lib.comparison import (
    diversity_trend,
    domain_churn,
    provider_category_change,
    top_categories_by_week,
    top_domains_by_week,
)
from app.dashboard_lib.metric_dictionary import metric_definition
from app.dashboard_lib.package_loader import package_summary_rows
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
    section_note,
    week_header,
)


configure_page("Weekly Comparison")

import streamlit as st

st.title("Weekly Comparison / Longitudinal Monitoring")
package, packages = package_selector()
week_header(package)
render_page_description("weekly_comparison")
caveats()

selected_packages = multi_package_selector(packages)

if len(selected_packages) < 2:
    st.info("Select at least two packages to compare weekly movement.")
else:
    summary = pd.DataFrame(package_summary_rows(selected_packages))
    st.subheader("Package-Level Movement")
    metrics = ["ok", "partial", "failed", "unknown_domains", "source_occurrences"]
    metric = st.selectbox("Timeline metric", metrics, index=metrics.index("unknown_domains"))
    chart_col, info_col = chart_explainer_columns()
    with chart_col:
        fig = px.line(summary, x="week", y=metric, markers=True, labels={metric: metric.replace("_", " ").title()})
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10))
        render_plotly_chart(fig)
    with info_col:
        render_context_panel(
            "Package movement",
            summary="Use this as the dashboard-wide weekly status strip before reading provider/category details.",
            fields=("week", metric, "ok", "partial", "failed"),
            formulas=(metric,),
            source="manifest.json",
            notes=("Package-level movement can hide provider-specific source shifts.",),
        )
    with st.expander("Package summary rows", expanded=False):
        bounded_dataframe(summary, max_rows=20)

    st.subheader("Top Categories Across Selected Weeks")
    categories = top_categories_by_week(selected_packages, n=8)
    if not categories.empty:
        role = st.selectbox("Source role for top categories", sorted(categories["source_role"].dropna().unique()))
        view = categories[categories["source_role"] == role]
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(
                view,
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
                "Category comparison",
                summary="Bars show the most frequent source-actor categories in each selected week for the selected source role.",
                fields=("source_role", "category", "count", "share"),
                source="data/source_category/source_category_counts.csv",
                notes=("Category is a source-actor label from domains.yaml, not an ideology label.",),
            )
    with st.expander("Top category rows", expanded=False):
        bounded_dataframe(categories, max_rows=200)

    st.subheader("Top Domains Across Selected Weeks")
    domains = top_domains_by_week(selected_packages, n=8)
    if not domains.empty:
        role = st.selectbox("Source role for top domains", sorted(domains["source_role"].dropna().unique()))
        view = domains[domains["source_role"] == role]
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(
                view,
                x="domain",
                y="count",
                color="week",
                barmode="group",
                hover_data=["category"],
                labels={"count": "Source occurrences", "domain": "Domain"},
            )
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            render_context_panel(
                "Domain comparison",
                summary="This focuses on known-category domains and excludes domains still in the broad other bucket.",
                fields=("domain", "category", "count", "share_excluding_other_category"),
                source="data/source_category/source_domain_counts_excluding_other.csv",
                notes=("Domain is a practical source identifier; it is not always identical to publisher ownership.",),
            )
    with st.expander("Top domain rows", expanded=False):
        bounded_dataframe(domains, max_rows=200)

    st.subheader("Provider Category And Domain Movement")
    provider_movement = provider_category_change(selected_packages)
    if not provider_movement.empty:
        movement_type = st.selectbox(
            "Provider movement type",
            ["category", "domain_excluding_other_category"],
            format_func=lambda value: "Category" if value == "category" else "Domain",
        )
        movement = provider_movement[provider_movement["type"] == movement_type].copy()
        role = st.selectbox("Source role for provider movement", sorted(movement["source_role"].dropna().unique()))
        movement = movement[movement["source_role"] == role]
        movement = movement.sort_values("count", ascending=False).groupby(["week", "provider"], group_keys=False).head(6)
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(
                movement,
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
                "Provider movement",
                summary="Facet panels isolate each provider so cross-week changes are not hidden by total volume differences.",
                fields=("provider", "source_role", "type", "value", "count", "share"),
                source="data/source_category/provider_source_preferences.csv",
            )
        with st.expander("Provider movement rows", expanded=False):
            bounded_dataframe(movement, max_rows=300)

    st.subheader("New And Dropped Domains")
    chart_col, info_col = chart_explainer_columns()
    with chart_col:
        bounded_dataframe(domain_churn(selected_packages), max_rows=20)
    with info_col:
        render_context_panel(
            "Domain churn",
            summary="Churn compares adjacent selected weeks and asks which known-category domains entered or left the observed source universe.",
            fields=("transition", "new_domains", "dropped_domains", "sample_new_domains", "sample_dropped_domains"),
            formulas=("new_domains", "dropped_domains"),
            source="data/source_category/source_domain_counts_excluding_other.csv",
        )

    st.subheader("Diversity Across Selected Weeks")
    diversity = diversity_trend(selected_packages)
    if not diversity.empty:
        diversity_metric = st.selectbox(
            "Diversity metric",
            ["mean_semantic_diversity_score", "mean_redundancy_score", "mean_effective_domains"],
        )
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.line(
                diversity,
                x="week",
                y=diversity_metric,
                color="provider",
                line_dash="source_role",
                markers=True,
            )
            fig.update_layout(height=440, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            formula_map = {
                "mean_semantic_diversity_score": ("semantic_diversity_score", "redundancy_score"),
                "mean_redundancy_score": ("redundancy_score",),
                "mean_effective_domains": ("effective_number_of_domains", "domain_shannon_entropy"),
            }
            render_context_panel(
                "Diversity trend",
                summary="The trend averages repeat-level source-pool metrics by provider and searched/cited role for each selected week.",
                fields=("provider", "source_role", diversity_metric),
                formulas=formula_map.get(diversity_metric, (diversity_metric,)),
                source="data/faithful_diversity/provider_repeat_diversity_summary.csv",
                notes=("Semantic diversity is not combined with effective domains; it is a separate text-redundancy score.",),
            )
    with st.expander("Diversity rows", expanded=False):
        bounded_dataframe(diversity, max_rows=300)

st.subheader("Selected Package Week-over-Week Files")
st.caption("These files are generated inside the selected package and usually compare that package with its configured previous package.")
unknown_delta = csv_preview(package, "data/weekly_comparison/unknown_domain_delta.csv")
category_delta = csv_preview(package, "data/weekly_comparison/category_share_delta.csv")
claim_delta = csv_preview(package, "data/weekly_comparison/claim_support_delta.csv")

tabs = st.tabs(["Unknown domains", "Category movement", "Claim support", "Generated charts"])
with tabs[0]:
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(unknown_delta, max_rows=200)
    with info_col:
        render_context_panel(
            "Generated delta file",
            summary="This is the package-local previous/current unknown-domain comparison generated during package refresh.",
            fields=("new_domains", "dropped_domains", "unknown_domains"),
            source="data/weekly_comparison/unknown_domain_delta.csv",
        )
with tabs[1]:
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(category_delta, max_rows=300)
    with info_col:
        render_context_panel(
            "Generated category movement",
            summary="Share deltas compare category distributions between the configured previous and current package.",
            fields=("source_role", "category", "share"),
            source="data/weekly_comparison/category_share_delta.csv",
        )
with tabs[2]:
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(claim_delta, max_rows=300)
    with info_col:
        render_context_panel(
            "Generated claim-support movement",
            summary="Claim support is an automated evidence-alignment proxy and should be read as triage, not fact-checking.",
            fields=("claim_support_label", "count", "share"),
            formulas=("claim_support_formula",),
            source="data/weekly_comparison/claim_support_delta.csv",
        )
with tabs[3]:
    section_note("weekly_summary")
    render_png_gallery(package, chart_refs(package, "weekly_comparison"), columns=2)

render_page_reference("weekly_comparison")

