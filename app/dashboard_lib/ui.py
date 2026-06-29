from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st

from app.dashboard_lib.access_mode import (
    admin_password_configured,
    dashboard_read_only,
    read_only_process_enabled,
    set_session_editor_unlocked,
    verify_admin_password,
)
from app.dashboard_lib.metric_dictionary import CAVEAT_TEXT, column_definition, metric_definition, section_caption
from app.dashboard_lib.metric_dictionary import column_definitions_for_page, formulas_for_page, page_description
from app.dashboard_lib.package_loader import (
    DashboardPackage,
    PROJECT_ROOT,
    artifact_exists,
    discover_packages,
    load_csv_artifact,
    package_manifest_signature,
    package_summary_rows,
    read_text_artifact,
    safe_artifact_path,
)


STATUS_ORDER = ["ok", "partial", "failed"]
VIEWER_EXPORT_DISABLED_MESSAGE = (
    "Downloads, uploads, and chart exports are disabled in read-only viewer mode. "
    "Ask an admin to unlock editor mode for this browser session."
)
FULL_CSV_DOWNLOAD_NOTE = (
    "On-screen tables and charts may be filtered or limited to top rows for readability. "
    "Editor-mode CSV downloads export the complete source table used for that view, not just the visible preview."
)


MOBILE_NAV_ITEMS = [
    ("Home", "/"),
    ("Run Setup", "/Weekly_Run_Setup"),
    ("Progress", "/Batch_Progress"),
    ("Sources", "/Source_Category"),
    ("Enrichment", "/Enrichment_Legal_Signals"),
    ("Faithful", "/Faithful_Diversity"),
    ("Compare", "/Weekly_Comparison"),
    ("Answers", "/Answer_Explorer"),
    ("Review", "/Manual_Review"),
]


def _render_mobile_navigation() -> None:
    links = "\n".join(
        f'<a href="{escape(href)}" target="_self">{escape(label)}</a>'
        for label, href in MOBILE_NAV_ITEMS
    )
    st.markdown(
        f"""
        <nav class="audit-mobile-nav" aria-label="Dashboard pages">
            <span class="audit-mobile-nav-label">Pages</span>
            {links}
        </nav>
        """,
        unsafe_allow_html=True,
    )


def _render_admin_access_panel() -> None:
    if not read_only_process_enabled():
        return
    if dashboard_read_only():
        st.sidebar.warning("Read-only viewer mode")
        with st.sidebar.expander("Admin unlock", expanded=False):
            st.caption("Enter the admin password to unlock editor controls for this browser session.")
            if admin_password_configured():
                password = st.text_input("Admin password", type="password", key="dashboard-admin-password")
                if st.button("Unlock editor mode", key="dashboard-admin-unlock"):
                    if verify_admin_password(password):
                        set_session_editor_unlocked(True)
                        st.success("Editor mode unlocked for this browser session.")
                        st.rerun()
                    else:
                        st.error("Invalid admin password.")
            else:
                st.caption("Admin unlock is not configured on this server.")
        st.markdown(
            """
            <div class="audit-warn">
            This dashboard is running in read-only viewer mode. Package browsing,
            filters, and charts are available; downloads, uploads, chart exports,
            server-side jobs, and domains.yaml writes are disabled until an admin
            unlocks editor mode for this browser session.
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.success("Editor mode unlocked")
        st.sidebar.caption("Write controls are enabled for this browser session.")
        if st.sidebar.button("Lock back to viewer mode", key="dashboard-admin-lock"):
            set_session_editor_unlocked(False)
            st.rerun()
        st.markdown(
            """
            <div class="audit-note">
            Editor mode is unlocked for this browser session. Server-side jobs
            and domains.yaml updates are enabled where the page allows them.
            </div>
            """,
            unsafe_allow_html=True,
        )


def configure_page(title: str) -> None:
    st.set_page_config(page_title=f"LLM Audit | {title}", layout="wide")
    st.markdown(
        """
        <style>
        header[data-testid="stHeader"],
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        div[data-testid="stStatusWidget"],
        #MainMenu,
        footer {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }
        .stApp {background: #f7f9fb;}
        section[data-testid="stSidebar"] {background: #eef2f5;}
        .block-container {padding-top: 0.65rem; padding-bottom: 2.5rem;}
        h1, h2, h3 {letter-spacing: 0 !important;}
        h1 {font-size: 1.8rem !important;}
        h2 {font-size: 1.18rem !important; margin-top: 1.2rem !important;}
        h3 {font-size: 1rem !important;}
        div[data-testid="stMetric"] {
            border: 1px solid #d9e0e7;
            border-radius: 8px;
            padding: 0.75rem 0.85rem;
            background: #fbfcfd;
        }
        .audit-note {
            border-left: 4px solid #4f7c8a;
            background: #f4f8fa;
            padding: 0.7rem 0.9rem;
            border-radius: 6px;
            color: #1f3340;
        }
        .audit-warn {
            border-left: 4px solid #a06a2b;
            background: #fff8ed;
            padding: 0.7rem 0.9rem;
            border-radius: 6px;
            color: #3c2a12;
        }
        span[data-baseweb="tag"] {
            background-color: #e6edf2 !important;
            color: #17303d !important;
            border: 1px solid #c9d8e1 !important;
            border-radius: 6px !important;
        }
        span[data-baseweb="tag"] svg {
            color: #476f85 !important;
            fill: #476f85 !important;
        }
        .audit-caveats {
            border: 1px solid #d9e0e7;
            background: #fbfcfd;
            padding: 0.5rem 0.6rem;
            border-radius: 8px;
            margin: 0.45rem 0 0.85rem 0;
        }
        .audit-pill {
            display: inline-block;
            border: 1px solid #cfdae2;
            background: #f2f6f8;
            border-radius: 999px;
            padding: 0.18rem 0.48rem;
            margin: 0.12rem 0.18rem 0.12rem 0;
            font-size: 0.75rem;
            color: #274250;
        }
        .audit-page-brief {
            border: 1px solid #d9e0e7;
            border-left: 4px solid #476f85;
            background: #f8fafb;
            padding: 0.75rem 0.95rem;
            border-radius: 8px;
            color: #22313b;
            margin: 0.5rem 0 0.9rem 0;
        }
        .audit-dictionary-dock {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            border: 1px solid #d8e1e8;
            background: #fbfcfd;
            border-radius: 8px;
            padding: 0.55rem 0.7rem;
            margin: -0.25rem 0 0.9rem 0;
            color: #243440;
            font-size: 0.86rem;
        }
        .audit-dictionary-dock strong {
            color: #142936;
        }
        .audit-download-note {
            border: 1px solid #d8e1e8;
            background: #f8fafb;
            border-radius: 8px;
            padding: 0.45rem 0.55rem;
            margin: 0.35rem 0 0.45rem 0;
            color: #425765;
            font-size: 0.78rem;
            line-height: 1.35;
        }
        .audit-help-card {
            border: 1px solid #d8e1e8;
            border-radius: 8px;
            background: #fbfcfd;
            padding: 0.78rem 0.88rem;
            margin-top: 0.1rem;
            color: #243440;
        }
        .audit-help-card h4 {
            margin: 0 0 0.45rem 0;
            font-size: 0.88rem;
            letter-spacing: 0 !important;
            color: #132530;
        }
        .audit-help-card p {
            margin: 0.2rem 0 0.48rem 0;
            font-size: 0.82rem;
            line-height: 1.35;
        }
        .audit-help-card ul {
            padding-left: 1rem;
            margin: 0.25rem 0 0.45rem 0;
        }
        .audit-help-card li {
            margin: 0.22rem 0;
            font-size: 0.8rem;
            line-height: 1.32;
        }
        .audit-kicker {
            color: #587181;
            text-transform: uppercase;
            font-size: 0.68rem;
            letter-spacing: 0.06em;
            font-weight: 700;
            margin-top: 0.4rem;
        }
        .audit-formula {
            display: block;
            background: #eef4f6;
            border: 1px solid #d6e3e8;
            border-radius: 6px;
            padding: 0.45rem 0.55rem;
            margin: 0.33rem 0;
            font-size: 0.78rem;
            line-height: 1.35;
            color: #17303d;
            overflow-wrap: anywhere;
        }
        .audit-path {
            color: #526a78;
            font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
            font-size: 0.74rem;
            overflow-wrap: anywhere;
        }
        .audit-log-box {
            max-height: 28rem;
            overflow: auto;
            border: 1px solid #cfd9e2;
            background: #101820;
            color: #e8f0f4;
            border-radius: 8px;
            padding: 0.75rem 0.85rem;
            box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.18);
        }
        .audit-log-box pre {
            margin: 0;
            white-space: pre-wrap;
            overflow-wrap: anywhere;
            font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
            font-size: 0.78rem;
            line-height: 1.42;
        }
        .audit-answer-toolbar {
            border: 1px solid #d8e1e8;
            background: #fbfcfd;
            border-radius: 8px;
            padding: 0.78rem 0.88rem;
            margin: 0.35rem 0 0.75rem 0;
        }
        .audit-answer-card {
            border: 1px solid #cfdce5;
            background: #ffffff;
            border-radius: 8px;
            padding: 1rem 1.05rem;
            box-shadow: 0 1px 3px rgba(16, 40, 56, 0.06);
            color: #1f2d36;
            line-height: 1.55;
            overflow-wrap: anywhere;
        }
        .audit-answer-card p {
            margin: 0 0 0.68rem 0;
        }
        .audit-source-card {
            border: 1px solid #d9e2e8;
            background: #fbfcfd;
            border-radius: 8px;
            padding: 0.75rem 0.82rem;
            margin: 0.55rem 0;
            color: #23333d;
        }
        .audit-source-title {
            font-weight: 750;
            color: #142936;
            line-height: 1.25;
            margin-bottom: 0.16rem;
        }
        .audit-source-meta {
            color: #587181;
            font-size: 0.78rem;
            line-height: 1.35;
            overflow-wrap: anywhere;
        }
        .audit-source-snippet {
            border-left: 3px solid #b9cbd5;
            margin-top: 0.5rem;
            padding-left: 0.62rem;
            color: #2f3f48;
            font-size: 0.87rem;
            line-height: 1.42;
            overflow-wrap: anywhere;
        }
        .audit-snapshot-empty {
            border: 1px dashed #c6d4dd;
            background: #f2f6f8;
            border-radius: 8px;
            padding: 0.75rem;
            color: #506875;
            font-size: 0.82rem;
            line-height: 1.35;
        }
        .audit-meta-grid {
            display: flex;
            flex-wrap: wrap;
            gap: 0.35rem;
            margin: 0.35rem 0 0.55rem 0;
        }
        .audit-run-card {
            border: 1px solid #d8e1e8;
            background: #fbfcfd;
            border-radius: 8px;
            padding: 0.58rem 0.65rem;
            margin: 0.28rem 0 0.5rem 0;
            min-height: 4.4rem;
        }
        .audit-run-title {
            color: #142936;
            font-weight: 750;
            line-height: 1.28;
            overflow-wrap: anywhere;
        }
        .audit-run-meta {
            color: #526a78;
            font-size: 0.78rem;
            line-height: 1.35;
            margin-top: 0.22rem;
        }
        .audit-mobile-nav {
            display: none;
        }
        .audit-mobile-nav-label {
            display: inline-flex;
            align-items: center;
            color: #587181;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            padding: 0.35rem 0.2rem 0.35rem 0;
            white-space: nowrap;
        }
        .audit-mobile-nav a {
            color: #17303d;
            text-decoration: none;
            border: 1px solid #c9d8e1;
            background: #fbfcfd;
            border-radius: 999px;
            padding: 0.35rem 0.62rem;
            font-size: 0.82rem;
            font-weight: 650;
            white-space: nowrap;
            box-shadow: 0 1px 2px rgba(16, 40, 56, 0.06);
        }
        .audit-mobile-nav a:focus,
        .audit-mobile-nav a:hover {
            background: #eaf2f6;
            border-color: #8fb1c1;
            color: #102b38;
        }
        @media (max-width: 760px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
                padding-top: 0.35rem;
            }
            h1 {
                font-size: 1.55rem !important;
                line-height: 1.18 !important;
            }
            h2 {
                font-size: 1.08rem !important;
            }
            .audit-note,
            .audit-warn,
            .audit-page-brief,
            .audit-dictionary-dock,
            .audit-help-card {
                font-size: 0.9rem;
                line-height: 1.42;
                padding: 0.62rem 0.72rem;
            }
            .audit-dictionary-dock {
                display: block;
            }
            .audit-mobile-nav {
                display: flex;
                align-items: center;
                gap: 0.42rem;
                overflow-x: auto;
                -webkit-overflow-scrolling: touch;
                scrollbar-width: thin;
                position: sticky;
                top: 0;
                z-index: 999;
                margin: -0.1rem -0.1rem 0.65rem -0.1rem;
                padding: 0.48rem 0.1rem 0.58rem 0.1rem;
                background: #f7f9fb;
                border-bottom: 1px solid #d9e0e7;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    _render_mobile_navigation()
    _render_admin_access_panel()


@st.cache_data(show_spinner=False)
def cached_packages(
    root: str | None = None,
    manifest_signature: tuple[tuple[str, int, int], ...] = (),
) -> list[DashboardPackage]:
    # The signature is part of the cache key so long-running Streamlit processes
    # notice new or refreshed packages without a server restart.
    return discover_packages(Path(root).resolve() if root else None)


def package_selector() -> tuple[DashboardPackage, list[DashboardPackage]]:
    packages = cached_packages(manifest_signature=package_manifest_signature())
    if not packages:
        st.error("No academic-value packages with manifest.json were found.")
        st.stop()
    labels = [f"{package.display_label} [{package.name}]" for package in packages]
    default_index = len(labels) - 1
    selected = st.sidebar.selectbox("Package", labels, index=default_index)
    package = packages[labels.index(selected)]
    st.session_state["dashboard_selected_package_root"] = str(package.root)
    st.session_state["dashboard_selected_package_name"] = package.name
    st.sidebar.caption(f"Weekly period: {package.period_label}")
    st.sidebar.caption(f"Collection: {package.week.collection_label}")
    st.sidebar.caption(f"Generated: {package.generated_at or 'unknown'}")
    st.sidebar.caption(f"Package path: {relative_project_path(package.root)}")
    return package, packages


def multi_package_selector(
    packages: list[DashboardPackage],
    *,
    label: str = "Compare weekly packages",
    default_count: int = 3,
) -> list[DashboardPackage]:
    options = [f"{package.display_label} [{package.name}]" for package in packages]
    default = options[-default_count:] if len(options) >= default_count else options
    selected = st.multiselect(label, options, default=default)
    return [packages[options.index(item)] for item in selected]


def week_header(package: DashboardPackage) -> None:
    st.markdown(
        f"""
        <div class="audit-note">
        Selected weekly period: <strong>{package.period_label}</strong>.
        Collection source: <strong>{package.week.collection_label}</strong>.
        Package: <code>{relative_project_path(package.root)}</code>.
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_note(key_or_text: str) -> None:
    st.caption(section_caption(key_or_text))


def metric_note(metric: str) -> None:
    st.caption(metric_definition(metric))


def render_page_description(page_key: str) -> None:
    description = page_description(page_key)
    if description:
        st.markdown(
            f"""
            <div class="audit-page-brief">
            <strong>What this page shows and how it is generated.</strong><br>
            {description}
            <br><span class="audit-path">Detailed field and formula notes now live beside the relevant chart or table.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    render_page_dictionary_dock(page_key)


def _render_dictionary_contents(page_key: str) -> None:
    columns = column_definitions_for_page(page_key)
    formulas = formulas_for_page(page_key)
    if columns:
        st.markdown("**Columns and chart fields**")
        for field, definition in columns:
            st.markdown(f"- `{field}`: {definition}")
    if formulas:
        st.markdown("**Calculations and interpretation**")
        for metric, definition in formulas:
            st.markdown(f"- `{metric}`: {definition}")


def render_page_dictionary_dock(page_key: str) -> None:
    columns = column_definitions_for_page(page_key)
    formulas = formulas_for_page(page_key)
    if not columns and not formulas:
        return
    note_col, action_col = st.columns([0.72, 0.28], vertical_alignment="center")
    with note_col:
        st.markdown(
            """
            <div class="audit-dictionary-dock">
            <span><strong>Need definitions?</strong> Open the field guide for this page's columns, chart fields, and formulas.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with action_col:
        popover = getattr(st, "popover", None)
        if popover is not None:
            with popover("Field guide"):
                _render_dictionary_contents(page_key)
        else:
            with st.expander("Field guide", expanded=False):
                _render_dictionary_contents(page_key)


def relative_project_path(path: str | Path) -> str:
    candidate = Path(path).resolve()
    try:
        return str(candidate.relative_to(PROJECT_ROOT.resolve())).replace("\\", "/")
    except ValueError:
        return candidate.name


def chart_context_fields(chart: dict[str, Any]) -> tuple[str, ...]:
    section = str(chart.get("section") or "")
    if section == "enrichment":
        return ("source_role", "attribute", "provider", "value", "count", "share")
    if section == "weekly_comparison":
        return ("week", "provider", "source_role", "category", "domain", "count", "share", "transition")
    if section == "faithful_diversity":
        return (
            "provider",
            "source_role",
            "mean_relevance",
            "mean_semantic_diversity_score",
            "mean_redundancy_score",
            "mean_effective_domains",
            "claim_support_label",
        )
    return ("source_role", "provider", "category", "domain", "count", "share")


def chart_source_artifact_note(chart: dict[str, Any]) -> str:
    chart_id = str(chart.get("id") or "")
    source = str(chart.get("csv_relative_path") or chart.get("relative_path") or "")
    if (
        chart_id.startswith("enrichment.")
        and source.replace("\\", "/") == "data/enrichment/enrichment_attribute_by_provider.csv"
    ):
        parts = chart_id.split(".")
        attribute = parts[1] if len(parts) >= 3 else "the chart attribute"
        source_role = parts[2] if len(parts) >= 3 else "the chart source role"
        return (
            "This is a shared normalized CSV. This PNG filters rows where "
            f"attribute = {attribute!r} and source_role = {source_role!r}, then plots count and share by "
            "provider and value. Repeated Source artifact labels on this page mean different chart slices "
            "come from the same table, not that the charts are duplicates."
        )
    if source.endswith("source_category_counts.csv"):
        return (
            "This is a shared source-category table. The chart title/id determines whether the PNG uses "
            "searched rows, cited rows, or a searched-vs-cited comparison from the same category-count data."
        )
    if source:
        return (
            "The PNG is a static package artifact generated from this CSV during package refresh. "
            "The chart title and fields describe the grouping used for this slice."
        )
    return ""


def _definition_items(fields: list[str] | tuple[str, ...]) -> str:
    items = []
    for field in fields:
        items.append(
            f"<li><strong><code>{escape(field)}</code></strong>: {escape(column_definition(field))}</li>"
        )
    return "\n".join(items)


def _formula_items(formulas: list[str] | tuple[str, ...]) -> str:
    items = []
    for formula in formulas:
        items.append(
            f'<span class="audit-formula"><strong><code>{escape(formula)}</code></strong><br>{escape(metric_definition(formula))}</span>'
        )
    return "\n".join(items)


def render_context_panel(
    title: str,
    *,
    summary: str | None = None,
    fields: list[str] | tuple[str, ...] = (),
    formulas: list[str] | tuple[str, ...] = (),
    source: str | Path | None = None,
    source_detail: str | None = None,
    notes: list[str] | tuple[str, ...] = (),
) -> None:
    parts = [f"<div class=\"audit-help-card\"><h4>{escape(title)}</h4>"]
    if summary:
        parts.append(f"<p>{escape(summary)}</p>")
    if fields:
        parts.append('<div class="audit-kicker">Fields</div>')
        parts.append(f"<ul>{_definition_items(fields)}</ul>")
    if formulas:
        parts.append('<div class="audit-kicker">Calculations</div>')
        parts.append(_formula_items(formulas))
    if notes:
        parts.append('<div class="audit-kicker">Read with care</div>')
        parts.append("<ul>" + "".join(f"<li>{escape(note)}</li>" for note in notes) + "</ul>")
    if source:
        source_text = str(source).replace("\\", "/")
        parts.append('<div class="audit-kicker">Source artifact</div>')
        parts.append(f'<div class="audit-path">{escape(source_text)}</div>')
        if source_detail:
            parts.append(f"<p>{escape(source_detail)}</p>")
    parts.append("</div>")
    st.markdown("\n".join(parts), unsafe_allow_html=True)
    if source:
        render_source_csv_download(
            source,
            key=_stable_download_key(
                "source-csv",
                st.session_state.get("dashboard_selected_package_name"),
                source,
                title,
            ),
        )


def chart_explainer_columns() -> tuple[Any, Any]:
    return st.columns([0.68, 0.32], gap="large", vertical_alignment="top")


def render_page_reference(page_key: str) -> None:
    with st.expander("Full page data dictionary", expanded=False):
        _render_dictionary_contents(page_key)


def render_log_box(text: str) -> None:
    safe_text = escape(format_log_text(text or "No log output yet.")).replace("\n", "<br>")
    st.markdown(
        f'<div class="audit-log-box"><pre>{safe_text}</pre></div>',
        unsafe_allow_html=True,
    )


def format_log_text(text: str) -> str:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    # Keep the raw log file unchanged, but make wrapped provider progress lines readable in the UI.
    normalized = re.sub(r"([^\n])(\[\d+/\d+\]\s)", r"\1\n\2", normalized)
    normalized = re.sub(r"([^\n])(\[\d{4}-\d{2}-\d{2}T)", r"\1\n\2", normalized)
    normalized = re.sub(r"([.!?])\s+(Warning:)", r"\1\n\2", normalized)
    normalized = re.sub(r"([.!?])\s+(PARTIAL \()", r"\1\n\2", normalized)
    normalized = re.sub(r"([.!?])\s+(FAILED \()", r"\1\n\2", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip("\n")


def viewer_exports_disabled() -> bool:
    return dashboard_read_only()


def render_export_disabled_notice(action: str = "Downloads and uploads") -> None:
    if viewer_exports_disabled():
        st.info(f"{action} are disabled in read-only viewer mode. Admin unlock is required to enable editor controls.")


def plotly_chart_config() -> dict[str, Any]:
    return {"displaylogo": False, "modeBarButtonsToRemove": ["toImage", "sendDataToCloud"]}


def render_plotly_chart(fig: Any, **kwargs: Any) -> None:
    kwargs.setdefault("width", "stretch")
    kwargs.setdefault("config", plotly_chart_config())
    st.plotly_chart(fig, **kwargs)


def render_download_button(label: str, **kwargs: Any) -> None:
    key = kwargs.get("key")
    if viewer_exports_disabled():
        disabled_key = f"{key}-disabled" if key else None
        st.button(label, disabled=True, key=disabled_key, help=VIEWER_EXPORT_DISABLED_MESSAGE)
        return
    st.download_button(label, **kwargs)


def _stable_download_key(prefix: str, *parts: Any) -> str:
    raw = "||".join(str(part) for part in parts if part is not None)
    digest = hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _artifact_path_from_current_package(relative_path: str | Path) -> Path | None:
    source_text = str(relative_path).strip()
    if not source_text or "*" in source_text:
        return None
    root_text = str(st.session_state.get("dashboard_selected_package_root") or "")
    if not root_text:
        return None
    package = DashboardPackage(root=Path(root_text).resolve(), manifest={})
    try:
        path = safe_artifact_path(package, source_text)
    except Exception:
        return None
    if path.exists() and path.is_file():
        return path
    return None


def render_download_policy_note(text: str | None = None) -> None:
    st.markdown(
        f'<div class="audit-download-note">{escape(text or FULL_CSV_DOWNLOAD_NOTE)}</div>',
        unsafe_allow_html=True,
    )


def render_source_csv_download(
    source: str | Path,
    *,
    label: str = "Download full source CSV",
    key: str | None = None,
) -> None:
    source_text = str(source).replace("\\", "/")
    if not source_text.lower().endswith(".csv"):
        return
    path = _artifact_path_from_current_package(source_text)
    if path is None:
        return
    render_download_policy_note("This download exports the complete source CSV artifact, not just the visible chart or table preview.")
    render_download_button(
        label,
        data=path.read_bytes(),
        file_name=path.name,
        mime="text/csv",
        key=key or _stable_download_key("source-csv", st.session_state.get("dashboard_selected_package_name"), source_text),
    )


def render_file_uploader(label: str, **kwargs: Any) -> Any:
    if viewer_exports_disabled():
        st.info(f"{label} is disabled in read-only viewer mode. Admin unlock is required before files can be uploaded.")
        return None
    return st.file_uploader(label, **kwargs)


def caveats() -> None:
    st.markdown(
        """
        <div class="audit-caveats">
        <span class="audit-pill">Review priority is not legal risk</span>
        <span class="audit-pill">Source importance is not causal influence</span>
        <span class="audit-pill">Stance proxy is not publisher ideology</span>
        <span class="audit-pill">Claim support is not human fact-checking</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def package_kpis(package: DashboardPackage) -> None:
    section_note("home_kpis")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Planned cells", f"{package.planned_cells:,}", help=metric_definition("planned_cells"))
    c2.metric("OK", f"{package.status_counts.get('ok', 0):,}", help=metric_definition("ok"))
    c3.metric("Partial", f"{package.status_counts.get('partial', 0):,}", help=metric_definition("partial"))
    c4.metric("Unknown domains", f"{package.unknown_domains:,}", help=metric_definition("unknown_domains"))
    c5.metric("Source occurrences", f"{package.source_occurrences:,}", help=metric_definition("source_occurrences"))


def package_artifact_kpis(package: DashboardPackage) -> None:
    section_note("artifact_kpis")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Reports", f"{int(package.counts.get('reports', 0)):,}")
    c2.metric("Charts", f"{int(package.counts.get('charts', 0)):,}")
    c3.metric("Data files", f"{int(package.counts.get('data_files', 0)):,}")
    c4.metric("Review inputs", f"{int(package.counts.get('review_inputs', 0)):,}")


def status_chart(package: DashboardPackage) -> None:
    section_note("status_chart")
    rows = [
        {"status": status, "count": package.status_counts.get(status, 0)}
        for status in STATUS_ORDER
        if package.status_counts.get(status, 0)
    ]
    if not rows:
        return
    fig = px.bar(pd.DataFrame(rows), x="status", y="count", color="status", text="count")
    fig.update_layout(showlegend=False, height=300, margin=dict(l=10, r=10, t=20, b=10))
    render_plotly_chart(fig)


def package_timeline(packages: list[DashboardPackage]) -> None:
    df = pd.DataFrame(package_summary_rows(packages))
    if df.empty:
        return
    section_note("package_timeline")
    fig = px.line(
        df,
        x="week",
        y=["unknown_domains", "source_occurrences"],
        markers=True,
        title="Package movement",
    )
    fig.update_layout(height=340, margin=dict(l=10, r=10, t=45, b=10), legend_title_text="")
    render_plotly_chart(fig)


def _source_artifact_for_dataframe(df: pd.DataFrame) -> Path | None:
    root = df.attrs.get("dashboard_source_package_root")
    relative_path = df.attrs.get("dashboard_source_relative_path")
    if not root or not relative_path:
        return None
    package = DashboardPackage(root=Path(str(root)).resolve(), manifest={})
    try:
        path = safe_artifact_path(package, str(relative_path))
    except Exception:
        return None
    if path.exists() and path.is_file():
        return path
    return None


def bounded_dataframe(
    df: pd.DataFrame,
    *,
    max_rows: int = 500,
    hide_index: bool = True,
    download_label: str = "Download full table CSV",
    download_file_name: str | None = None,
    download_key: str | None = None,
) -> None:
    if df.empty:
        st.info("No rows available.")
        return
    artifact_path = _source_artifact_for_dataframe(df)
    source_relative_path = str(df.attrs.get("dashboard_source_relative_path") or "")
    preview_df = df
    preview_limited = len(df) > max_rows
    if len(df) > max_rows:
        preview_df = df.head(max_rows)
        st.caption(f"Showing first {max_rows:,} of {len(df):,} loaded rows.")
    if artifact_path is not None:
        render_download_policy_note(
            f"Table preview is bounded for readability. Download exports the complete source CSV artifact "
            f"`{source_relative_path}`, not just the visible rows."
        )
        render_download_button(
            download_label,
            data=artifact_path.read_bytes(),
            file_name=download_file_name or artifact_path.name,
            mime="text/csv",
            key=download_key
            or _stable_download_key(
                "table-source-csv",
                st.session_state.get("dashboard_selected_package_name"),
                source_relative_path,
                max_rows,
                len(df),
            ),
        )
    else:
        row_scope = "all rows in this table object"
        if preview_limited:
            row_scope = f"all {len(df):,} loaded rows in this table object"
        render_download_policy_note(f"Table preview is bounded for readability. Download exports {row_scope}, not just the visible rows.")
        render_download_button(
            download_label,
            data=df.to_csv(index=False).encode("utf-8"),
            file_name=download_file_name or "dashboard_table.csv",
            mime="text/csv",
            key=download_key or _stable_download_key("table-dataframe-csv", tuple(df.columns), len(df), max_rows),
        )
    if viewer_exports_disabled():
        st.table(preview_df)
    else:
        st.dataframe(preview_df, width="stretch", hide_index=hide_index)


def csv_preview(package: DashboardPackage, relative_path: str, *, nrows: int = 500) -> pd.DataFrame:
    try:
        df = load_csv_artifact(package, relative_path, nrows=nrows)
        df.attrs["dashboard_source_package_root"] = str(package.root)
        df.attrs["dashboard_source_relative_path"] = str(relative_path).replace("\\", "/")
        df.attrs["dashboard_source_nrows_loaded"] = nrows
        return df
    except Exception as exc:
        st.warning(f"Could not load {relative_path}: {exc}")
        return pd.DataFrame()


def chart_refs(package: DashboardPackage, section: str | None = None) -> list[dict[str, Any]]:
    charts = package.charts
    if section:
        charts = [chart for chart in charts if chart.get("section") == section]
    return [chart for chart in charts if artifact_exists(package, chart.get("relative_path", ""))]


def render_png_gallery(package: DashboardPackage, charts: list[dict[str, Any]], *, columns: int = 2) -> None:
    if not charts:
        st.info("No chart artifacts found for this section.")
        return
    for chart in charts:
        path = safe_artifact_path(package, chart["relative_path"])
        image_col, info_col = chart_explainer_columns()
        with image_col:
            st.image(str(path), caption=str(chart.get("title") or chart.get("id") or path.name))
        with info_col:
            render_context_panel(
                str(chart.get("title") or "Generated chart"),
                summary="This PNG was generated during package refresh and is shown as a static artifact.",
                fields=chart_context_fields(chart),
                source=chart.get("csv_relative_path") or chart.get("relative_path") or path.name,
                source_detail=chart_source_artifact_note(chart),
            )
        st.divider()


def render_report_downloads(package: DashboardPackage, reports: list[str] | None = None) -> None:
    reports = reports or package.reports
    available = [report for report in reports if artifact_exists(package, report)]
    if not available:
        st.info("No Markdown reports found.")
        return
    section_note("report_downloads")
    for report in available:
        text = read_text_artifact(package, report)
        cols = st.columns([3, 4, 1])
        cols[0].write(Path(report).name)
        cols[1].caption(report)
        with cols[2]:
            render_download_button(
                "Download",
                data=text,
                file_name=Path(report).name,
                mime="text/markdown",
                key=f"report-download-{package.name}-{report}",
            )


def render_report_tabs(package: DashboardPackage, reports: list[str] | None = None) -> None:
    render_report_downloads(package, reports)


def provider_filter(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "provider" not in df.columns:
        return df
    providers = sorted(str(value) for value in df["provider"].dropna().unique())
    selected = st.multiselect("Provider", providers, default=providers)
    return df[df["provider"].astype(str).isin(selected)] if selected else df


def role_filter(df: pd.DataFrame, column: str = "source_role") -> pd.DataFrame:
    if df.empty or column not in df.columns:
        return df
    roles = sorted(str(value) for value in df[column].dropna().unique())
    selected = st.multiselect("Source role", roles, default=roles)
    return df[df[column].astype(str).isin(selected)] if selected else df

