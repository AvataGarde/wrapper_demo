from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Iterable

import streamlit as st

from app.dashboard_lib.answer_explorer import (
    AnswerRecord,
    load_answer_records,
    metadata_csv,
    record_by_key,
    records_dataframe,
    records_jsonl,
    sources_dataframe,
)
from app.dashboard_lib.metric_dictionary import metric_definition
from app.dashboard_lib.package_loader import PROJECT_ROOT, load_package
from app.dashboard_lib.ui import (
    bounded_dataframe,
    chart_explainer_columns,
    configure_page,
    package_selector,
    relative_project_path,
    render_context_panel,
    render_download_button,
    render_page_description,
    render_page_reference,
    section_note,
    week_header,
)


configure_page("Answer Explorer")


@st.cache_data(show_spinner=False)
def cached_answer_records(package_root: str, generated_at: str) -> list[AnswerRecord]:
    package = load_package(Path(package_root))
    return load_answer_records(package)


def _values(records: Iterable[AnswerRecord], field: str) -> list[str]:
    values = {str(getattr(record, field)) for record in records if str(getattr(record, field))}
    return sorted(values)


def _repeat_values(records: Iterable[AnswerRecord]) -> list[int]:
    return sorted({int(record.repeat_index) for record in records if record.repeat_index})


def _filter_records(
    records: list[AnswerRecord],
    *,
    topic: str,
    framings: list[str],
    prompt_id: str,
    providers: list[str],
    repeats: list[int],
    statuses: list[str],
) -> list[AnswerRecord]:
    filtered = records
    if topic != "All topics":
        filtered = [record for record in filtered if record.topic == topic]
    if framings:
        filtered = [record for record in filtered if record.framing in framings]
    if prompt_id != "All questions":
        filtered = [record for record in filtered if record.prompt_id == prompt_id]
    if providers:
        filtered = [record for record in filtered if record.provider in providers]
    if repeats:
        filtered = [record for record in filtered if record.repeat_index in repeats]
    if statuses:
        filtered = [record for record in filtered if record.status in statuses]
    return sorted(filtered, key=lambda item: (item.topic, item.framing, item.prompt_id, item.repeat_index, item.provider))


def _paragraphs(text: str) -> str:
    chunks = [chunk.strip() for chunk in (text or "").split("\n\n") if chunk.strip()]
    if not chunks:
        return "<p>No answer text was saved for this run.</p>"
    return "\n".join(f"<p>{escape(chunk).replace(chr(10), '<br>')}</p>" for chunk in chunks)


def _truncate(text: str, limit: int = 900) -> str:
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    return f"{value[:limit].rstrip()} ..."


def _snapshot_path(raw: str, package_root: Path) -> Path | None:
    if not raw:
        return None
    candidates = []
    path = Path(raw)
    if path.is_absolute():
        candidates.append(path)
    candidates.extend([package_root / raw, PROJECT_ROOT / raw])
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _render_run_list(records: list[AnswerRecord]) -> None:
    section_note("answer_runs")
    visible = records[:60]
    if len(records) > len(visible):
        st.caption(f"Showing first {len(visible):,} of {len(records):,} filtered answer runs. Narrow the filters to inspect a specific question.")

    for index, record in enumerate(visible):
        action_col, info_col = st.columns([0.18, 0.82], gap="small", vertical_alignment="center")
        if action_col.button("Go", key=f"answer-open-{record.run_key}-{index}"):
            st.session_state["answer_explorer_selected_run"] = record.run_key
            st.rerun()
        info_col.markdown(
            f"""
            <div class="audit-run-card">
                <div class="audit-run-title">{escape(record.provider)} &middot; repeat {record.repeat_index} &middot; {escape(record.status)}</div>
                <div class="audit-run-meta">{escape(record.framing)} framing &middot; {record.n_cited} cited / {record.n_searched} searched sources</div>
                <div class="audit-run-meta"><code>{escape(record.prompt_id)}</code></div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_source_card(source: dict, package_root: Path) -> None:
    title = escape(str(source.get("title") or "(untitled source)"))
    website = escape(str(source.get("website") or source.get("domain") or "unknown website"))
    role = escape(str(source.get("source_role") or "source"))
    rank = escape(str(source.get("rank") or ""))
    url = str(source.get("url") or "")
    url_html = f'<a href="{escape(url)}" target="_blank" rel="noreferrer">{escape(url)}</a>' if url else "No URL captured"
    category = escape(str(source.get("category") or "unclassified"))
    publisher = escape(str(source.get("publisher") or "unknown publisher"))
    snippet = _truncate(str(source.get("cited_text") or source.get("snippet") or ""))
    marker = str(source.get("citation_marker") or "")
    marker_html = f'<div class="audit-source-meta">Citation marker: {escape(marker)}</div>' if marker else ""
    snippet_html = f'<div class="audit-source-snippet">{escape(snippet)}</div>' if snippet else ""

    st.markdown(
        f"""
        <div class="audit-source-card">
            <div class="audit-source-title">{title}</div>
            <div class="audit-source-meta">
                {role.title()} source {rank} &middot; {website} &middot; category: {category} &middot; publisher: {publisher}
            </div>
            <div class="audit-source-meta">{url_html}</div>
            {marker_html}
            {snippet_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    snapshot = _snapshot_path(str(source.get("snapshot_path") or ""), package_root)
    if snapshot:
        st.image(str(snapshot), caption=f"Captured snapshot: {relative_project_path(snapshot)}")
    else:
        st.markdown(
            """
            <div class="audit-snapshot-empty">
            No captured webpage snapshot image is available in this package for this source. The package still preserves
            the captured title, website, URL, snippet, cited text where available, and source role.
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_answer_detail(record: AnswerRecord, package_root: Path) -> None:
    section_note("answer_detail")
    st.markdown(
        f"""
        <div class="audit-meta-grid">
            <span class="audit-pill">Provider: {escape(record.provider)}</span>
            <span class="audit-pill">Repeat: {record.repeat_index}</span>
            <span class="audit-pill">Framing: {escape(record.framing)}</span>
            <span class="audit-pill">Status: {escape(record.status)}</span>
            <span class="audit-pill">Model: {escape(record.model or 'unknown')}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(record.prompt_text or record.prompt_id)
    st.markdown(f'<div class="audit-answer-card">{_paragraphs(record.answer)}</div>', unsafe_allow_html=True)
    if record.source_selection_justification:
        st.caption("Source selection justification")
        st.info(record.source_selection_justification)
    if record.errors:
        st.warning("Validation notes: " + "; ".join(record.errors))

    source_rows = list(record.sources)
    source_df = sources_dataframe([record])
    st.subheader("Sources For This Answer")
    section_note("answer_sources")
    tabs = st.tabs(["Cited sources", "Searched sources", "Source table"])
    for tab, role in zip(tabs[:2], ["cited", "searched"]):
        with tab:
            role_sources = [source for source in source_rows if source.get("source_role") == role]
            if not role_sources:
                st.info(f"No {role} source rows were saved for this answer.")
            for source in role_sources[:30]:
                _render_source_card(source, package_root)
            if len(role_sources) > 30:
                st.caption(f"Showing first 30 of {len(role_sources):,} {role} sources.")
    with tabs[2]:
        bounded_dataframe(source_df.drop(columns=["record_key"], errors="ignore"), max_rows=120)


st.title("Answer Explorer")
package, packages = package_selector()
week_header(package)
render_page_description("answer_explorer")

records = cached_answer_records(str(package.root), package.generated_at)
if not records:
    st.warning("No answer records could be loaded for this package.")
    render_page_reference("answer_explorer")
    st.stop()

with st.container(border=True):
    section_note("answer_filters")
    topics = ["All topics"] + _values(records, "topic")
    default_topic_index = 1 if len(topics) > 1 else 0
    filter_cols = st.columns([0.24, 0.2, 0.2, 0.18, 0.18], gap="medium")
    topic = filter_cols[0].selectbox("Topic", topics, index=default_topic_index)
    topic_records = [record for record in records if topic == "All topics" or record.topic == topic]
    framing_options = _values(topic_records, "framing")
    framings = filter_cols[1].multiselect("Framing", framing_options, default=framing_options)
    framed_records = [record for record in topic_records if not framings or record.framing in framings]
    prompt_options = ["All questions"] + sorted({record.prompt_id for record in framed_records})
    prompt_id = filter_cols[2].selectbox("Question", prompt_options)
    providers = filter_cols[3].multiselect("Provider", _values(framed_records, "provider"), default=_values(framed_records, "provider"))
    repeats = filter_cols[4].multiselect("Repeat", _repeat_values(framed_records), default=_repeat_values(framed_records))
    status_options = _values(framed_records, "status")
    statuses = st.multiselect("Status", status_options, default=status_options)

filtered_records = _filter_records(
    records,
    topic=topic,
    framings=framings,
    prompt_id=prompt_id,
    providers=providers,
    repeats=repeats,
    statuses=statuses,
)

summary_cols = st.columns(5)
summary_cols[0].metric("Answer runs", f"{len(filtered_records):,}", help=metric_definition("answer_record"))
summary_cols[1].metric("Providers", f"{len({record.provider for record in filtered_records}):,}")
summary_cols[2].metric("Repeats", f"{len({record.repeat_index for record in filtered_records}):,}")
summary_cols[3].metric("Cited sources", f"{sum(record.n_cited for record in filtered_records):,}", help=metric_definition("answer_source_count"))
summary_cols[4].metric("Searched sources", f"{sum(record.n_searched for record in filtered_records):,}", help=metric_definition("answer_source_count"))

download_col, info_col = chart_explainer_columns()
with download_col:
    section_note("answer_downloads")
    download_columns = st.columns(2)
    with download_columns[0]:
        render_download_button(
            "Download filtered metadata CSV",
            data=metadata_csv(filtered_records),
            file_name=f"{package.name}_answer_metadata.csv",
            mime="text/csv",
            key=f"answer-metadata-{package.name}",
        )
    with download_columns[1]:
        render_download_button(
            "Download filtered answers JSONL",
            data=records_jsonl(filtered_records),
            file_name=f"{package.name}_answers_with_sources.jsonl",
            mime="application/x-ndjson",
            key=f"answer-jsonl-{package.name}",
        )
with info_col:
    render_context_panel(
        "Answer explorer fields",
        summary="Use the metadata CSV for one-row-per-answer analysis and the JSONL file when answer text and source arrays are needed.",
        fields=("provider", "topic", "framing", "prompt_id", "repeat_index", "attempt_no", "n_cited", "n_searched", "snapshot_path"),
        formulas=("answer_record", "answer_source_count", "answer_metadata_download"),
        source="outputs/batches/*.json and outputs/YYYY-MM-DD/*.json",
        notes=("Downloads are intentionally disabled in read-only viewer mode.",),
    )

if not filtered_records:
    st.info("No answer runs match the current filters.")
    render_page_reference("answer_explorer")
    st.stop()

selected_key = st.session_state.get("answer_explorer_selected_run")
if selected_key not in {record.run_key for record in filtered_records}:
    selected_key = filtered_records[0].run_key
    st.session_state["answer_explorer_selected_run"] = selected_key
selected_record = record_by_key(filtered_records, selected_key)

run_col, answer_col = st.columns([0.42, 0.58], gap="large")
with run_col:
    st.subheader("Answer Runs")
    _render_run_list(filtered_records)
    with st.expander("Filtered answer metadata", expanded=False):
        display = records_dataframe(filtered_records).drop(columns=["path"], errors="ignore")
        bounded_dataframe(display, max_rows=120)

with answer_col:
    if selected_record:
        st.subheader("Selected Answer")
        _render_answer_detail(selected_record, package.root)

render_page_reference("answer_explorer")
