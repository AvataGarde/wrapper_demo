from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.dashboard_lib.access_mode import dashboard_read_only, read_only_message
from app.dashboard_lib.annotation import (
    apply_domain_updates,
    build_enrichment_review_evidence_table,
    validate_annotation_dataframe,
)
from app.dashboard_lib.package_loader import PROJECT_ROOT, load_csv_artifact, safe_artifact_path
from app.dashboard_lib.ui import (
    bounded_dataframe,
    chart_explainer_columns,
    configure_page,
    csv_preview,
    package_selector,
    render_context_panel,
    render_download_button,
    render_export_disabled_notice,
    render_file_uploader,
    render_page_description,
    render_page_reference,
    relative_project_path,
    section_note,
    week_header,
)


configure_page("Manual Review")

import streamlit as st

st.title("Manual Review Workspace")
package, _ = package_selector()
week_header(package)
render_page_description("manual_review")
read_only = dashboard_read_only()
if read_only:
    st.info(read_only_message("Applying validated domain updates"))
    render_export_disabled_notice("Downloads and uploads")

st.markdown(
    """
    <div class="audit-note">
    The combined unknown-domain file is the primary workflow. Optional review files are context only;
    a single completed combined CSV is enough for domain registry updates in editor mode.
    </div>
    """,
    unsafe_allow_html=True,
)

primary_rel = "unknown_domains_for_review.csv"
primary_path = safe_artifact_path(package, primary_rel)

st.subheader("Primary Domain Review File")
section_note("manual_primary")
if primary_path.exists():
    render_download_button(
        "Download combined unknown-domain CSV",
        data=primary_path.read_bytes(),
        file_name=primary_path.name,
        mime="text/csv",
        key="download-primary-unknown-domains",
    )
unknowns = csv_preview(package, primary_rel, nrows=500)
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(unknowns, max_rows=300)
with info_col:
    render_context_panel(
        "Primary review queue",
        summary="This is the only upload file needed for the domain registry workflow. Other review files are optional context.",
        fields=("domain", "total_occurrences", "searched_occurrences", "cited_occurrences", "suggested_category", "collaborator_category", "remove"),
        source=primary_rel,
    )

st.subheader("Upload Format")
st.caption(
    "Required: domain. Add at least one action column: collaborator_category, suggested_category, collaborator_publisher, collaborator_notes, or remove. Blank action cells mean no change."
)
format_example = pd.DataFrame(
    [
        {
            "domain": "example.org",
            "collaborator_category": "thinktank-pollster",
            "collaborator_publisher": "Example Institute",
            "collaborator_notes": "Reviewed by collaborator",
            "remove": "",
        },
        {
            "domain": "example-news.co.uk",
            "collaborator_category": "mainstream-news-uk",
            "collaborator_publisher": "Example News",
            "collaborator_notes": "National news outlet",
            "remove": "",
        },
        {
            "domain": "skip-this-example.net",
            "collaborator_category": "",
            "collaborator_publisher": "",
            "collaborator_notes": "Not a source domain for import",
            "remove": "yes",
        }
    ]
)
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(format_example, max_rows=5)
    render_download_button(
        "Download example annotation CSV",
        data=format_example.to_csv(index=False),
        file_name="example_unknown_domains_annotation.csv",
        mime="text/csv",
        key="download-example-annotation-csv",
    )
with info_col:
    render_context_panel(
        "Upload rules",
        summary="Use one row per domain. Fill collaborator_category when you know the source-actor class; fill collaborator_publisher for a readable publisher/source name; set remove to yes for rows that should not be imported.",
        fields=("domain", "collaborator_category", "collaborator_publisher", "collaborator_notes", "remove"),
        source="uploaded CSV",
        notes=(
            "Blank action cells mean no change for that field.",
            "A checked remove value skips that row from import.",
            "domains.yaml is changed only after validation, preview, checkbox confirmation, and Apply.",
        ),
    )

st.subheader("Optional Review Files")
st.caption("These files are supporting queues or calibration samples. They are not required for the domain import workflow, and downloads are available only in editor mode.")
for item in package.review_inputs:
    rel = item.get("relative_path") or ""
    if rel == primary_rel:
        continue
    path = safe_artifact_path(package, rel)
    cols = st.columns([2, 3, 1])
    cols[0].write(item.get("label") or Path(rel).name)
    cols[1].caption(item.get("target_workflow") or "")
    if path.exists():
        with cols[2]:
            render_download_button("Download", data=path.read_bytes(), file_name=path.name, key=f"download-{rel}")

st.subheader("High-Priority Enrichment Review Evidence")
section_note("manual_enrichment_evidence")
st.caption(
    "File 02 is an aggregate provider/category/domain queue. This table keeps each aggregate row intact and adds representative sample URLs from the selected package when available."
)
try:
    enrichment_queue = load_csv_artifact(package, "data/enrichment/high_priority_enrichment_review_queue.csv", nrows=None)
except Exception as exc:
    st.warning(f"Could not load high-priority enrichment queue: {exc}")
    enrichment_queue = pd.DataFrame()
try:
    occurrence_samples = load_csv_artifact(package, "data/source_category/source_occurrences_all.csv", nrows=None)
except Exception as exc:
    st.warning(f"Could not load source occurrence samples: {exc}")
    occurrence_samples = pd.DataFrame()

enrichment_evidence = build_enrichment_review_evidence_table(enrichment_queue, occurrence_samples)
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(enrichment_evidence, max_rows=100)
with info_col:
    render_context_panel(
        "File 02 evidence bridge",
        summary=(
            "Use this table to decide which page examples to inspect for high-priority enrichment review rows. "
            "Rows without sample URLs are explicitly marked needs_url_sample; do not guess from the aggregate row alone."
        ),
        fields=(
            "review_risk_level",
            "provider",
            "category",
            "domain",
            "occurrences",
            "evidence_status",
            "sample_urls",
            "sample_evidence_excerpt",
        ),
        source="data/enrichment/high_priority_enrichment_review_queue.csv",
        source_detail="Sample URLs are matched from data/source_category/source_occurrences_all.csv by provider, domain, and category where possible.",
        notes=(
            "Review priority is workload triage, not legal risk.",
            "File 02 remains aggregate-level; repeated domains can still need separate row-level notes.",
            "If evidence_status is no_matching_url, mark the row needs_url_sample or uncertain.",
        ),
    )

annotation_root = PROJECT_ROOT / "docs" / "human_annotation"
guide_files = [
    "00_CHINESE_NOVICE_ANNOTATION_GUIDE.md",
    "01_README.md",
    "02_GEORGIA_ANNOTATION_GUIDE.md",
    "03_FIELD_BY_FIELD_ANNOTATION_INSTRUCTIONS.md",
    "05_ENRICHMENT_RAW_DATA_EXAMPLE_AND_FLOW.md",
    "06_ENRICHMENT_RAW_EXAMPLES_WALKTHROUGH.md",
]
available_guides = [name for name in guide_files if (annotation_root / name).exists()]
if available_guides:
    with st.expander("Human annotation guide files"):
        st.caption("Guides are listed here so the dashboard body stays concise and English-only. Downloads are available only in editor mode.")
        for name in available_guides:
            path = annotation_root / name
            render_download_button(
                f"Download {name}",
                data=path.read_text(encoding="utf-8"),
                file_name=name,
                mime="text/markdown",
                key=f"guide-{name}",
            )

st.subheader("Validate Uploaded Annotation CSV")
section_note("manual_upload")
st.markdown(
    """
    <div class="audit-note">
    Upload a completed copy of the combined unknown-domain CSV or the example CSV format above.
    The validator expects a <code>domain</code> column and at least one action column such as
    <code>collaborator_category</code>, <code>collaborator_publisher</code>,
    <code>collaborator_notes</code>, or <code>remove</code>. The upload is validated and previewed
    before any registry update is allowed.
    </div>
    """,
    unsafe_allow_html=True,
)
uploaded = render_file_uploader("Upload a completed combined unknown-domain CSV", type=["csv"])
if uploaded is not None:
    uploaded_df = pd.read_csv(uploaded)
    validation = validate_annotation_dataframe(uploaded_df)
    c1, c2, c3 = st.columns(3)
    c1.metric("Uploaded rows", f"{validation.rows:,}")
    c2.metric("Actionable rows", f"{validation.actionable_rows:,}")
    c3.metric("Validation", "Valid" if validation.valid else "Needs fixes")

    for error in validation.errors:
        st.error(error)
    for warning in validation.warnings:
        st.warning(warning)

    st.caption("Preview of uploaded rows.")
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(uploaded_df, max_rows=100)
    with info_col:
        render_context_panel(
            "Uploaded rows",
            summary="This is the raw uploaded CSV preview before conversion into registry updates.",
            fields=("domain", "collaborator_category", "collaborator_publisher", "collaborator_notes", "remove"),
        )

    st.caption("Preview of proposed domains.yaml updates. Only these rows would be applied.")
    table_col, info_col = chart_explainer_columns()
    with table_col:
        bounded_dataframe(validation.proposed_changes, max_rows=200)
    with info_col:
        render_context_panel(
            "Proposed registry updates",
            summary="Only explicit reviewed rows are converted into domain registry entries. The write creates a timestamped backup first.",
            fields=("domain", "category", "publisher", "country", "outlet_type"),
            source="domains.yaml",
        )

    confirm_apply = st.checkbox(
        "I have reviewed the proposed changes and want to update domains.yaml with a timestamped backup.",
        disabled=read_only,
    )
    if st.button(
        "Apply validated domain updates",
        type="primary",
        disabled=read_only or not (validation.valid and confirm_apply),
    ):
        try:
            backup = apply_domain_updates(validation.proposed_changes, registry_path=PROJECT_ROOT / "domains.yaml")
            st.success(f"domains.yaml updated. Backup created: {relative_project_path(backup)}")
        except Exception as exc:
            st.error(str(exc))

render_page_reference("manual_review")
