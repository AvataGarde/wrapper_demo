from __future__ import annotations

import re
from pathlib import Path

from app.dashboard_lib.ui import chart_context_fields, chart_source_artifact_note, format_log_text
from app.dashboard_lib.metric_dictionary import (
    PAGE_DESCRIPTIONS,
    SECTION_CAPTIONS,
    column_definitions_for_page,
    formulas_for_page,
    metric_definition,
)


def test_dashboard_source_strings_are_english_only():
    cjk = re.compile(r"[\u4e00-\u9fff]")
    app_root = Path("app")
    offenders: list[str] = []
    for path in app_root.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if cjk.search(text):
            offenders.append(str(path))

    assert offenders == []


def test_metric_dictionary_covers_required_dashboard_sections():
    required_sections = {
        "home_kpis",
        "status_chart",
        "source_category",
        "provider_preferences",
        "weekly_domain_churn",
        "weekly_diversity",
        "manual_enrichment_evidence",
        "manual_upload",
        "job_runner",
    }
    assert required_sections <= set(SECTION_CAPTIONS)
    assert "not legal risk" in metric_definition("review_risk_level")


def test_page_descriptions_and_formula_definitions_are_available():
    pages = {
        "home",
        "weekly_run_setup",
        "batch_progress",
        "source_category",
        "enrichment",
        "faithful_diversity",
        "weekly_comparison",
        "manual_review",
        "answer_explorer",
    }

    assert pages <= set(PAGE_DESCRIPTIONS)
    for page in pages:
        assert column_definitions_for_page(page), page

    faithful_formulas = dict(formulas_for_page("faithful_diversity"))
    assert "semantic_diversity_score" in faithful_formulas
    assert "1 - redundancy_score" in faithful_formulas["semantic_diversity_score"]
    assert "max(mean dense similarity, mean sparse similarity)" in faithful_formulas["redundancy_score"]
    assert "exp(domain_shannon_entropy)" in faithful_formulas["effective_number_of_domains"]


def test_mobile_navigation_contract_is_present():
    ui_source = Path("app/dashboard_lib/ui.py").read_text(encoding="utf-8")

    assert "audit-mobile-nav" in ui_source
    assert "@media (max-width: 760px)" in ui_source
    for route in (
        "/",
        "/Weekly_Run_Setup",
        "/Batch_Progress",
        "/Source_Category",
        "/Enrichment_Legal_Signals",
        "/Faithful_Diversity",
        "/Weekly_Comparison",
        "/Answer_Explorer",
        "/Manual_Review",
    ):
        assert route in ui_source


def test_scrollable_log_box_contract_is_present():
    ui_source = Path("app/dashboard_lib/ui.py").read_text(encoding="utf-8")
    run_setup_source = Path("app/pages/1_Weekly_Run_Setup.py").read_text(encoding="utf-8")

    assert "audit-log-box" in ui_source
    assert "max-height" in ui_source
    assert "overflow: auto" in ui_source
    assert "render_log_box" in run_setup_source
    assert "format_log_text" in ui_source


def test_log_formatter_splits_wrapped_provider_progress_lines():
    ugly = (
        "[42/900] immigration neutral x openai ... OK -> ./outputs/a.json "
        "[43/900] immigration neutral x gemini ... Both GOOGLE_API_KEY and GEMINI_API_KEY are set. "
        "Warning: there are non-text parts in the response. "
        "PARTIAL (low_source_count:9<10) -> ./outputs/b.json "
        "[44/900] immigration neutral x anthropic ... OK -> ./outputs/c.json"
    )

    pretty = format_log_text(ugly)

    assert "\n[43/900]" in pretty
    assert "\nWarning:" in pretty
    assert "\nPARTIAL (low_source_count:9<10)" in pretty
    assert "\n[44/900]" in pretty


def test_viewer_mode_export_controls_are_centralized():
    ui_path = Path("app/dashboard_lib/ui.py")
    forbidden = {
        "st.download_button": "render_download_button",
        "st.file_uploader": "render_file_uploader",
        "st.plotly_chart": "render_plotly_chart",
        "st.dataframe": "bounded_dataframe",
        ".download_button(": "render_download_button",
    }
    offenders: list[str] = []
    for path in Path("app").rglob("*.py"):
        if path == ui_path or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for needle, wrapper in forbidden.items():
            if needle in text:
                offenders.append(f"{path}: uses {needle}; use {wrapper}")

    assert offenders == []

    ui_source = ui_path.read_text(encoding="utf-8")
    assert "VIEWER_EXPORT_DISABLED_MESSAGE" in ui_source
    assert "modeBarButtonsToRemove" in ui_source
    assert "toImage" in ui_source
    assert "sendDataToCloud" in ui_source


def test_full_csv_download_policy_is_centralized():
    ui_source = Path("app/dashboard_lib/ui.py").read_text(encoding="utf-8")

    assert "FULL_CSV_DOWNLOAD_NOTE" in ui_source
    assert "Download full table CSV" in ui_source
    assert "Download full source CSV" in ui_source
    assert "dashboard_source_relative_path" in ui_source
    assert "complete source CSV artifact" in ui_source
    assert "not just the visible rows" in ui_source


def test_top_page_field_guide_is_visible():
    ui_source = Path("app/dashboard_lib/ui.py").read_text(encoding="utf-8")

    assert "audit-dictionary-dock" in ui_source
    assert "Field guide" in ui_source
    assert "Need definitions?" in ui_source
    assert "Full page data dictionary" in ui_source


def test_source_category_unknown_queue_is_limited_to_top_50():
    source = Path("app/pages/3_Source_Category.py").read_text(encoding="utf-8")

    assert "UNKNOWN_DOMAIN_QUEUE_LIMIT = 50" in source
    assert "top_unknown_domains" in source
    assert "bounded_dataframe(top_unknowns, max_rows=UNKNOWN_DOMAIN_QUEUE_LIMIT)" in source


def test_enrichment_chart_source_artifact_note_explains_shared_csv_slice():
    chart = {
        "id": "enrichment.license_status.cited",
        "section": "enrichment",
        "csv_relative_path": "data/enrichment/enrichment_attribute_by_provider.csv",
    }

    note = chart_source_artifact_note(chart)

    assert "shared normalized CSV" in note
    assert "attribute = 'license_status'" in note
    assert "source_role = 'cited'" in note
    assert "not that the charts are duplicates" in note
    assert "attribute" in chart_context_fields(chart)
    assert "value" in chart_context_fields(chart)


def test_manual_review_file02_evidence_section_is_present():
    source = Path("app/pages/7_Manual_Review.py").read_text(encoding="utf-8")

    assert "High-Priority Enrichment Review Evidence" in source
    assert "build_enrichment_review_evidence_table" in source
    assert "needs_url_sample" in source
    assert "data/source_category/source_occurrences_all.csv" in source
