from __future__ import annotations

import plotly.express as px

from app.dashboard_lib.comparison import diversity_trend
from app.dashboard_lib.metric_dictionary import metric_definition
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


configure_page("Faithful Diversity")

import streamlit as st

st.title("Faithful / Diversity Dashboard")
package, packages = package_selector()
week_header(package)
render_page_description("faithful_diversity")
caveats()

relevance = csv_preview(package, "data/faithful_diversity/provider_repeat_relevance_summary.csv")
diversity = csv_preview(package, "data/faithful_diversity/provider_repeat_diversity_summary.csv")
coverage = csv_preview(package, "data/faithful_diversity/provider_repeat_answer_coverage_summary.csv")
claim_support = csv_preview(package, "data/faithful_diversity/claim_support_metrics.csv", nrows=500)

tabs = st.tabs(["Relevance", "Diversity", "Coverage", "Claim Support", "Cross-Week Diversity", "Generated Charts"])

with tabs[0]:
    if not relevance.empty:
        metric = st.selectbox("Relevance metric", ["mean_relevance", "mean_importance", "strong_or_moderate_support_share"])
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.line(relevance, x="repeat_index", y=metric, color="provider", line_dash="source_role", markers=True)
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            render_context_panel(
                "Answer-source relevance",
                summary="These summaries average source-level answer/source scores by provider, repeat, and searched/cited role.",
                fields=("repeat_index", "provider", "source_role", metric),
                formulas=("answer_source_relevance_score", "source_importance_score") if metric == "mean_importance" else ("answer_source_relevance_score",),
                source="data/faithful_diversity/provider_repeat_relevance_summary.csv",
            )
    with st.expander("Relevance rows", expanded=False):
        bounded_dataframe(relevance, max_rows=300)

with tabs[1]:
    if not diversity.empty:
        metric = st.selectbox("Diversity metric", ["mean_semantic_diversity_score", "mean_redundancy_score", "mean_effective_domains"])
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.line(diversity, x="repeat_index", y=metric, color="provider", line_dash="source_role", markers=True)
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            formula_map = {
                "mean_semantic_diversity_score": ("semantic_diversity_score", "redundancy_score"),
                "mean_redundancy_score": ("redundancy_score",),
                "mean_effective_domains": ("effective_number_of_domains", "domain_shannon_entropy", "domain_hhi"),
            }
            render_context_panel(
                "Source-pool diversity",
                summary="Each line summarizes source pools for one provider and source role across logical repeats.",
                fields=("repeat_index", "provider", "source_role", metric),
                formulas=formula_map.get(metric, (metric,)),
                source="data/faithful_diversity/provider_repeat_diversity_summary.csv",
                notes=("Semantic diversity is not combined with effective domains; they answer different questions.",),
            )
    with st.expander("Diversity rows", expanded=False):
        bounded_dataframe(diversity, max_rows=300)

with tabs[2]:
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(coverage, max_rows=300)
    with info_col:
        render_context_panel(
            "Answer coverage",
            summary="Coverage looks at whether answer sentences can be connected to cited-source evidence sentences.",
            fields=("repeat_index", "provider", "answer_sentences", "covered_sentence_share", "mean_sentence_source_similarity"),
            formulas=("covered_sentence_share_formula",),
            source="data/faithful_diversity/provider_repeat_answer_coverage_summary.csv",
        )

with tabs[3]:
    if not claim_support.empty and "claim_support_label" in claim_support.columns:
        counts = claim_support.groupby(["provider", "claim_support_label"], dropna=False).size().reset_index(name="claims")
        chart_col, info_col = chart_explainer_columns()
        with chart_col:
            fig = px.bar(counts, x="provider", y="claims", color="claim_support_label", barmode="stack")
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
            render_plotly_chart(fig)
        with info_col:
            render_context_panel(
                "Claim-support proxy",
                summary="Claims are matched to source evidence sentences using sparse similarity. This is triage, not a human fact-check.",
                fields=("provider", "claim_support_label", "best_cited_support_score", "best_searched_support_score"),
                formulas=("claim_support_formula",),
                source="data/faithful_diversity/claim_support_metrics.csv",
            )
    with st.expander("Claim support rows", expanded=False):
        bounded_dataframe(claim_support, max_rows=300)

with tabs[4]:
    selected_packages = multi_package_selector(packages, label="Packages for diversity comparison")
    if len(selected_packages) < 2:
        st.info("Select at least two packages to compare diversity across weeks.")
    else:
        section_note("weekly_diversity")
        trend = diversity_trend(selected_packages)
        if not trend.empty:
            metric = st.selectbox(
                "Cross-week diversity metric",
                ["mean_semantic_diversity_score", "mean_redundancy_score", "mean_effective_domains"],
                key="cross-week-diversity-metric",
            )
            chart_col, info_col = chart_explainer_columns()
            with chart_col:
                fig = px.line(
                    trend,
                    x="week",
                    y=metric,
                    color="provider",
                    line_dash="source_role",
                    markers=True,
                    labels={metric: metric.replace("_", " ").title()},
                )
                fig.update_layout(height=440, margin=dict(l=10, r=10, t=20, b=10))
                render_plotly_chart(fig)
            with info_col:
                render_context_panel(
                    "Cross-week diversity",
                    summary="The selected weekly packages are normalized and averaged by provider/source role.",
                    fields=("week", "provider", "source_role", metric),
                    formulas=("semantic_diversity_score", "redundancy_score", "effective_number_of_domains"),
                    source="data/faithful_diversity/provider_repeat_diversity_summary.csv",
                )
        with st.expander("Cross-week diversity rows", expanded=False):
            bounded_dataframe(trend, max_rows=300)

with tabs[5]:
    section_note("faithful_diversity")
    render_png_gallery(package, chart_refs(package, "faithful_diversity"), columns=2)

render_page_reference("faithful_diversity")

