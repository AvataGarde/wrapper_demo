from __future__ import annotations

import pandas as pd

from app.dashboard_lib.package_loader import package_summary_rows
from app.dashboard_lib.ui import (
    bounded_dataframe,
    caveats,
    chart_explainer_columns,
    configure_page,
    package_artifact_kpis,
    package_kpis,
    package_selector,
    package_timeline,
    render_report_downloads,
    render_page_description,
    render_context_panel,
    render_page_reference,
    section_note,
    status_chart,
    week_header,
)


configure_page("Overview")

import streamlit as st

st.title("LLM Audit Academic-Value Dashboard")
package, packages = package_selector()

st.caption("Package-first dashboard. Source of truth: manifest, charts, CSVs, reports, and review inputs.")
week_header(package)
render_page_description("home")
package_kpis(package)
package_artifact_kpis(package)
caveats()

st.subheader("Collection Status")
chart_col, info_col = chart_explainer_columns()
with chart_col:
    status_chart(package)
with info_col:
    render_context_panel(
        "How to read status",
        summary="Use this chart to check whether the selected weekly package has usable provider-prompt-repeat outputs.",
        fields=("ok", "partial", "failed", "planned_cells"),
        source="manifest.json",
    )

st.subheader("Three-Package Timeline")
chart_col, info_col = chart_explainer_columns()
with chart_col:
    package_timeline(packages)
with info_col:
    render_context_panel(
        "What moves over time",
        summary="This compares refreshed package summaries, not raw provider calls. It is a quick freshness and workload signal.",
        fields=("week", "unknown_domains", "source_occurrences"),
        source="manifest.json across selected packages",
    )

st.subheader("Available Packages")
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(pd.DataFrame(package_summary_rows(packages)), max_rows=20)
with info_col:
    render_context_panel(
        "Package inventory",
        summary="The table uses relative package identifiers so it stays portable when the project moves to Linux.",
        fields=("week", "collection", "generated_at", "reports", "charts", "data_files", "review_inputs"),
        source="outputs/academic_value_simulation_*/manifest.json",
    )

st.subheader("Report Files")
download_col, info_col = chart_explainer_columns()
with download_col:
    render_report_downloads(package, reports=package.reports)
with info_col:
    render_context_panel(
        "Why downloads only",
        summary="Reports remain listed here, but generated report bodies are not rendered inline because visible UI must stay English-only and chart-led. Downloads are available only in editor mode.",
        source="reports/*.md",
    )
render_page_reference("home")
