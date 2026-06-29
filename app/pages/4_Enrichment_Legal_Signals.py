from __future__ import annotations

import plotly.express as px

from app.dashboard_lib.metric_dictionary import ENRICHMENT_ATTRIBUTE_DEFINITIONS
from app.dashboard_lib.ui import (
    bounded_dataframe,
    caveats,
    chart_explainer_columns,
    chart_refs,
    configure_page,
    csv_preview,
    package_selector,
    render_context_panel,
    render_png_gallery,
    render_page_description,
    render_page_reference,
    render_plotly_chart,
    section_note,
    week_header,
)


configure_page("Enrichment Signals")

import streamlit as st

st.title("Enrichment / Legal Signal Dashboard")
package, _ = package_selector()
week_header(package)
render_page_description("enrichment")
caveats()

overall = csv_preview(package, "data/enrichment/enrichment_attribute_overall.csv")
by_provider = csv_preview(package, "data/enrichment/enrichment_attribute_by_provider.csv")
review_queue = csv_preview(package, "data/enrichment/high_priority_enrichment_review_queue.csv", nrows=500)

if not by_provider.empty:
    attributes = sorted(by_provider["attribute"].dropna().unique())
    attribute = st.selectbox("Signal", attributes, index=attributes.index("review_risk_level") if "review_risk_level" in attributes else 0)
    roles = sorted(by_provider["source_role"].dropna().unique())
    role = st.selectbox("Source role", roles)
    selected = by_provider[(by_provider["attribute"] == attribute) & (by_provider["source_role"] == role)]
    chart_col, info_col = chart_explainer_columns()
    with chart_col:
        fig = px.bar(selected, x="provider", y="share", color="value", barmode="stack", hover_data=["count"])
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10), yaxis_tickformat=".0%")
        render_plotly_chart(fig)
    with info_col:
        render_context_panel(
            str(attribute).replace("_", " ").title(),
            summary=ENRICHMENT_ATTRIBUTE_DEFINITIONS.get(attribute, "This attribute is a machine-visible enrichment signal used for review triage."),
            fields=("source_role", "attribute", "provider", "value", "count", "share"),
            formulas=(attribute,) if attribute in ENRICHMENT_ATTRIBUTE_DEFINITIONS else (),
            source="data/enrichment/enrichment_attribute_by_provider.csv",
            notes=("The values are review signals and evidence-quality indicators, not legal conclusions.",),
        )
    with st.expander("Selected enrichment rows", expanded=False):
        bounded_dataframe(selected, max_rows=200)

st.subheader("Overall Signal Shares")
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(overall, max_rows=300)
with info_col:
    render_context_panel(
        "Overall signals",
        summary="This table aggregates enrichment attributes across providers before provider-specific filtering.",
        fields=("attribute", "value", "count", "share"),
        source="data/enrichment/enrichment_attribute_overall.csv",
    )

st.subheader("High-Priority Review Queue")
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(review_queue, max_rows=300)
with info_col:
    render_context_panel(
        "Review queue",
        summary="Rows are prioritized for human review because the available evidence is uncertain, weak, or policy-relevant.",
        fields=("domain", "provider", "source_role", "review_risk_level", "analysis_text_basis"),
        source="data/enrichment/high_priority_enrichment_review_queue.csv",
        notes=("Priority does not mean the source is legally risky.",),
    )

st.subheader("Generated Enrichment Charts")
section_note("enrichment")
render_png_gallery(package, chart_refs(package, "enrichment"), columns=2)

render_page_reference("enrichment")

