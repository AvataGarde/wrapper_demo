from __future__ import annotations

from datetime import date

from app.dashboard_lib.access_mode import dashboard_read_only, read_only_message
from app.dashboard_lib.job_runner import (
    active_job,
    cancel_dashboard_job,
    elapsed_seconds,
    list_jobs,
    read_log,
    running_jobs,
    start_dashboard_job,
)
from app.dashboard_lib.pipeline_runner import (
    build_report_only_command,
    build_weekly_pipeline_command_for_date,
    previous_baseline_candidates_for_date,
)
from app.dashboard_lib.week_metadata import calendar_week_bounds
from app.dashboard_lib.ui import (
    chart_explainer_columns,
    configure_page,
    package_selector,
    render_context_panel,
    render_log_box,
    render_page_description,
    render_page_reference,
    section_note,
    week_header,
)


configure_page("Weekly Run Setup")

import streamlit as st

PROVIDER_KEY_FIELDS = (
    ("OpenAI", "OPENAI_API_KEY"),
    ("Anthropic", "ANTHROPIC_API_KEY"),
    ("Gemini / Google", "GEMINI_API_KEY"),
    ("Perplexity", "PERPLEXITY_API_KEY"),
)


def provider_env_overrides(values: dict[str, str]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for _, env_name in PROVIDER_KEY_FIELDS:
        value = values.get(env_name, "").strip()
        if value:
            overrides[env_name] = value
            if env_name == "GEMINI_API_KEY":
                overrides["GOOGLE_API_KEY"] = value
    return overrides


st.title("Weekly Run Setup")
package, packages = package_selector()
week_header(package)
render_page_description("weekly_run_setup")
section_note("job_runner")
read_only = dashboard_read_only()
if read_only:
    st.info(read_only_message("Starting weekly jobs"))
jobs = list_jobs()
current_running_job = active_job()
job_locked = current_running_job is not None
if job_locked:
    lock_col, cancel_col = st.columns([0.72, 0.28], vertical_alignment="center")
    with lock_col:
        st.warning(
            "A dashboard job is already running. New weekly jobs are disabled until it finishes, "
            "fails, is marked stale, or is cancelled."
        )
        st.caption(
            f"Running job: {current_running_job.get('job_id')} "
            f"({current_running_job.get('message') or current_running_job.get('status')})."
        )
    with cancel_col:
        if st.button("Cancel running job", type="secondary", disabled=read_only):
            try:
                cancel_dashboard_job(str(current_running_job.get("job_id")))
                st.success("Cancellation requested.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
        if read_only:
            st.caption("Admin unlock is required to cancel jobs from the public viewer.")

st.subheader("Run Options")
mode_col, comparison_col = chart_explainer_columns()
with mode_col:
    st.markdown(
        """
        <div class="audit-note">
        <strong>Run mode</strong> controls how much work the weekly pipeline performs:
        <br><strong>plan-only</strong>: validate the weekly setup and show the planned commands without provider collection.
        <br><strong>report-only</strong>: rebuild reports, charts, CSVs, comparisons, and dashboard packages from existing batch outputs.
        <br><strong>run-live</strong>: collect fresh provider responses, then rebuild the package. This can spend provider credits and requires explicit readiness confirmation.
        </div>
        """,
        unsafe_allow_html=True,
    )
with comparison_col:
    st.markdown(
        """
        <div class="audit-note">
        <strong>Previous baseline package</strong> is one earlier weekly package used only to generate week-over-week charts and CSVs for the new package.
        It is not the N-week analysis selector; choose multiple weeks on the <strong>Weekly Comparison</strong> page after packages exist.
        Choose <strong>None</strong> when you only want a standalone weekly package.
        </div>
        """,
        unsafe_allow_html=True,
    )

c1, c2, c3 = st.columns([1, 1, 2])
default_week_date = date.today()
week_date = c1.date_input("Week date", value=default_week_date, disabled=job_locked)
mode = c2.selectbox("Run mode", ["plan-only", "report-only", "run-live"], index=1, disabled=job_locked)
target_period_start, target_period_end = calendar_week_bounds(week_date)
previous_candidates = previous_baseline_candidates_for_date(packages, week_date)
previous_default = previous_candidates[-1] if previous_candidates else None
previous_options = ["None"] + [f"{item.period_label} [{item.name}]" for item in previous_candidates]
default_index = previous_options.index(f"{previous_default.period_label} [{previous_default.name}]") if previous_default else 0
previous_label = c3.selectbox(
    "Previous baseline package",
    previous_options,
    index=default_index,
    disabled=job_locked,
)
st.caption(
    "Target dashboard period: "
    f"{target_period_start.isoformat()} to {target_period_end.isoformat()}. "
    "The baseline list is based on this week date, not on the package selected in the sidebar."
)
expected_package = f"outputs/academic_value_simulation_{week_date.isoformat()}"
st.caption(
    "Successful report-only and run-live jobs create or refresh "
    f"`{expected_package}/manifest.json`; dashboard package discovery refreshes automatically when that manifest changes."
)

with st.form("weekly-run-form"):
    st.markdown("**Provider API keys for this job**")
    st.caption("Leave a field blank to use the server-side default API key already loaded from .env. Entered keys are used only for this background job and are not written to .env, job JSON, or terminal logs.")
    api_cols = st.columns(4)
    api_values: dict[str, str] = {}
    for column, (provider_label, env_name) in zip(api_cols, PROVIDER_KEY_FIELDS):
        api_values[env_name] = column.text_input(
            f"{provider_label} API key",
            type="password",
            placeholder=f"Use server {env_name}",
            disabled=read_only or job_locked,
        )
    live_ready = st.checkbox(
        "I confirm provider API keys, cost budget, and server runtime are ready for a live provider run.",
        disabled=read_only or job_locked or mode != "run-live",
    )
    submitted = st.form_submit_button("Start weekly job", type="primary", disabled=read_only or job_locked)

previous_package = None
if previous_label != "None":
    previous_package = previous_candidates[previous_options.index(previous_label) - 1]

weekly_spec = build_weekly_pipeline_command_for_date(
    week_date.isoformat(),
    mode=mode,
    previous_package=previous_package,
    current_label=week_date.isoformat(),
)
package_refresh_spec = build_report_only_command(package, previous_package=previous_package)
api_overrides = provider_env_overrides(api_values)

st.subheader("Command Preview")
command_col, info_col = chart_explainer_columns()
with command_col:
    st.caption("Portable command display. The background runner resolves the real Python executable and project root on the server.")
    st.code(weekly_spec.portable_printable, language="powershell")
with info_col:
    render_context_panel(
        "Run control",
        summary="The button starts a server-side dashboard job and writes status plus logs under outputs/dashboard_jobs.",
        fields=("week", "collection", "status", "progress", "returncode"),
        source="outputs/dashboard_jobs/*.json and *.log",
        notes=(
            "Live provider mode is disabled until the readiness checkbox is checked.",
            "Blank API key fields use the server default environment loaded from .env.",
            "Entered API keys are passed only as temporary process environment variables.",
        ),
    )

if api_overrides:
    supplied_keys = ", ".join(sorted(key for key in api_overrides if key != "GOOGLE_API_KEY"))
    st.caption(f"Temporary provider API overrides supplied for this job: {supplied_keys}. Secret values are hidden.")
else:
    st.caption("No temporary provider API overrides supplied. The job will use server-side defaults from the running environment.")

with st.expander("Package refresh command for the selected existing package"):
    st.caption("Use this when you want to rebuild the selected package from existing batch manifests without provider API collection.")
    st.code(package_refresh_spec.portable_printable, language="powershell")

if submitted:
    if read_only:
        st.error(read_only_message("Starting weekly jobs"))
    elif active_job() is not None:
        st.error("A dashboard job is already running. Cancel or wait for it before starting another one.")
    elif mode == "run-live" and not live_ready:
        st.error("Live provider runs require the readiness confirmation checkbox.")
    else:
        try:
            job = start_dashboard_job(weekly_spec, allow_live=live_ready, env_overrides=api_overrides)
            st.success(f"Started dashboard job {job.job_id}.")
        except Exception as exc:
            st.error(str(exc))

st.subheader("Job Status")
if st.button("Refresh job status"):
    st.rerun()

jobs = list_jobs()
active_jobs = running_jobs()
if active_jobs:
    st.caption(f"Active jobs detected: {', '.join(str(job.get('job_id')) for job in active_jobs)}")
if not jobs:
    st.info("No dashboard jobs have been started yet.")
else:
    selected_job_id = st.selectbox("Dashboard job", [job["job_id"] for job in jobs], index=0)
    selected = next(job for job in jobs if job["job_id"] == selected_job_id)
    st.progress(float(selected.get("progress") or 0.0), text=str(selected.get("message") or selected.get("status")))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Status", str(selected.get("status") or "unknown"))
    c2.metric("Elapsed seconds", f"{elapsed_seconds(selected):.0f}")
    c3.metric("Return code", str(selected.get("returncode", "")))
    c4.metric("PID", str(selected.get("pid") or ""))
    if selected.get("child_pid"):
        st.caption(f"Child process PID: {selected.get('child_pid')}")
    st.caption("Latest terminal-style output from the background command.")
    render_log_box(read_log(selected_job_id, tail_chars=20000))

render_page_reference("weekly_run_setup")
