from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd
import plotly.express as px

from app.dashboard_lib.package_loader import PROJECT_ROOT
from app.dashboard_lib.metric_dictionary import metric_definition
from app.dashboard_lib.ui import (
    bounded_dataframe,
    chart_explainer_columns,
    configure_page,
    package_selector,
    render_context_panel,
    render_page_description,
    render_page_reference,
    render_plotly_chart,
    section_note,
    week_header,
)


configure_page("Batch Progress")

import streamlit as st

st.title("Batch Progress Monitor")
package, _ = package_selector()
week_header(package)
render_page_description("batch_progress")


def load_batch(batch_name: str) -> dict:
    path = PROJECT_ROOT / "outputs" / "batches" / f"{batch_name}.json"
    if not path.exists():
        return {"batch_name": batch_name, "missing": True, "jobs": []}
    return json.loads(path.read_text(encoding="utf-8-sig"))


scopes = package.batch_scope
rows = []
job_rows = []
for scope in scopes:
    batch = load_batch(scope.batch_name)
    jobs = batch.get("jobs") or []
    counts = Counter(str(job.get("status") or "unknown") for job in jobs)
    rows.append(
        {
            "batch_name": scope.batch_name,
            "logical_repeats": ",".join(str(value) for value in scope.logical_repeats),
            "repeat_start": scope.repeat_start,
            "jobs": len(jobs),
            "ok": counts.get("ok", 0),
            "partial": counts.get("partial", 0),
            "failed": counts.get("failed", 0),
            "started_at": batch.get("started_at", ""),
            "ended_at": batch.get("ended_at", ""),
            "missing": bool(batch.get("missing")),
        }
    )
    for job in jobs:
        job_rows.append(
            {
                "batch_name": scope.batch_name,
                "provider": job.get("provider"),
                "status": job.get("status"),
                "prompt_id": job.get("prompt_id"),
                "attempt_no": job.get("attempt_no"),
                "error": job.get("error") or job.get("validation_error") or "",
            }
        )

summary = pd.DataFrame(rows)
table_col, info_col = chart_explainer_columns()
with table_col:
    bounded_dataframe(summary, max_rows=20)
with info_col:
    render_context_panel(
        "Batch manifest map",
        summary="Each row maps an artifact package to the physical batch manifest that produced its logical repeats.",
        fields=("batch_name", "logical_repeats", "repeat_start", "jobs", "ok", "partial", "failed"),
        source="outputs/batches/*.json",
    )
st.caption(
    f"Status definitions: ok - {metric_definition('ok')} partial - {metric_definition('partial')} failed - {metric_definition('failed')}"
)

if job_rows:
    jobs = pd.DataFrame(job_rows)
    status = jobs.groupby(["batch_name", "provider", "status"], dropna=False).size().reset_index(name="jobs")
    chart_col, info_col = chart_explainer_columns()
    with chart_col:
        fig = px.bar(status, x="provider", y="jobs", color="status", facet_col="batch_name", barmode="stack")
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=45, b=10))
        render_plotly_chart(fig)
    with info_col:
        render_context_panel(
            "Provider status breakdown",
            summary="This chart reveals whether partial/failed cells cluster in one provider or one physical batch.",
            fields=("batch_name", "provider", "status", "jobs"),
            source="outputs/batches/*.json",
            notes=("Partial cells remain usable for source analysis but carry validation caveats.",),
        )
    st.subheader("Latest Job Rows")
    st.caption("Rows are bounded so the page stays responsive while still exposing recent provider, prompt, and error detail.")
    status_filter = st.multiselect("Status", sorted(jobs["status"].dropna().unique()), default=sorted(jobs["status"].dropna().unique()))
    filtered = jobs[jobs["status"].isin(status_filter)] if status_filter else jobs
    bounded_dataframe(filtered, max_rows=500)
else:
    st.info("No batch jobs were found for this package.")

render_page_reference("batch_progress")

