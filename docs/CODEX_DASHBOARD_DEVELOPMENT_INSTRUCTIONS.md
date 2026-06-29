# Codex Dashboard Development Instructions

Last updated: 2026-06-29

This is the active implementation and maintenance contract for the Streamlit dashboard in `D:\current\wrapper_demo`. The dashboard is package-first, English-only, source-backed, and useful to a researcher who needs to monitor weekly LLM audit runs, compare weeks, inspect artifacts, and manage manual domain review.

## 1. Current State

Dashboard v2 has been implemented:

- Entry point: `app\Home.py`
- Pages: `app\pages\1_Weekly_Run_Setup.py` through `app\pages\8_Answer_Explorer.py`
- Helpers: `app\dashboard_lib\package_loader.py`, `week_metadata.py`, `metric_dictionary.py`, `comparison.py`, `annotation.py`, `answer_explorer.py`, `job_runner.py`, `pipeline_runner.py`, `ui.py`
- Tests: `tests\test_dashboard_package_loader.py`, `tests\test_dashboard_pipeline_runner.py`, `tests\test_dashboard_comparison.py`, `tests\test_dashboard_annotation.py`, `tests\test_dashboard_answer_explorer.py`, `tests\test_dashboard_job_runner.py`, `tests\test_dashboard_ui_contract.py`
- Each page includes a visible page description, a top `Field guide` popover for page-level column/formula definitions, chart/table-adjacent explanation cards, and a collapsed bottom "Full page data dictionary" reference.
- `app\dashboard_lib\metric_dictionary.py` is the dashboard source of truth for captions, field definitions, page descriptions, enrichment attribute explanations, and metric formulas.
- `app\dashboard_lib\ui.py` is the shared display layer for KPI cards, bounded tables, full-CSV download controls, PNG galleries, local explanation cards, caveat chips, and project-relative path labels.
- `app\dashboard_lib\package_loader.py` must keep package discovery cache-safe for long-running Streamlit processes. `package_manifest_signature()` is part of the `cached_packages()` cache key so newly created or refreshed `academic_value_simulation*/manifest.json` files appear after page rerun/refresh without requiring a Streamlit restart solely for package discovery.
- PNG gallery explanation cards must identify whether a source artifact is a shared normalized CSV. For enrichment PNGs, the card must state the specific `attribute` and `source_role` slice used from `data\enrichment\enrichment_attribute_by_provider.csv`.
- Chart and table downloads follow a dashboard-wide rule: on-screen views may show a top-N or bounded preview, while editor-mode download buttons export the full CSV source artifact or the full DataFrame used for that view. `csv_preview()` annotates DataFrames with source-artifact metadata, and `bounded_dataframe()` plus `render_context_panel()` use that metadata to provide complete CSV downloads rather than visible-row exports.
- `app\dashboard_lib\ui.py` is also the single access-control surface for viewer-mode export restrictions: pages must use `render_download_button`, `render_file_uploader`, `render_plotly_chart`, and `bounded_dataframe` instead of direct Streamlit upload/download/chart/table primitives.
- Command previews, package paths, backup messages, and job-log display should use portable project-relative paths in the UI. Do not show concrete local roots such as `D:\current\wrapper_demo` in the web app.
- `app\dashboard_lib\ui.py` also hides the default Streamlit top header/toolbar/status widgets and reduces the top page padding. This is the shared fix for the large blank white strip that appeared above every page.
- `app\dashboard_lib\ui.py` renders a custom sticky mobile `Pages` navigation row for narrow screens. Keep it visible on phone-sized public views because the default Streamlit mobile menu is hidden with the framework chrome.
- `app\dashboard_lib\access_mode.py` now controls read-only viewer mode and per-session Admin unlock. The public read-only service can expose editor controls only after the admin password succeeds in the sidebar, and that unlock is not persisted beyond the browser session.
- `app\dashboard_lib\annotation.py` also owns Manual Review evidence helpers. `build_enrichment_review_evidence_table()` attaches representative package source-occurrence URLs to aggregate File 02 rows without changing File 02's `provider x category x domain` row unit. It must mark missing URL evidence as `needs_url_sample` rather than fabricating or inferring a URL.
- `deploy\nlp3\current_tunnel_url.sh`, `start_tunnel.sh`, `restart_tunnel.sh`, and `notify_tunnel_url.sh` keep the current Cloudflare quick-tunnel URL discoverable and email the current public URL to Georgia and Tianhui when the tunnel starts or restarts.
- Georgia's manual uses clean numbered screenshot assets only. Avoid adding diagonal connector lines or hand-drawn arrows unless they are verified visually after regeneration.
- `docs\human_annotation\00_CHINESE_NOVICE_ANNOTATION_GUIDE.md` is the Chinese beginner annotation guide for Tianhui/future Codex. It may contain Chinese text because it is documentation, but visible Streamlit UI remains English-only.

The refreshed package directories currently visible to the dashboard are:

```text
outputs\academic_value_simulation_2026-06-08_2026-06-09
outputs\academic_value_simulation_2026-06-15
outputs\academic_value_simulation_2026-06-24
outputs\academic_value_simulation_2026-06-28
```

They are displayed as weekly periods:

```text
2026-06-07 to 2026-06-13, collected from 2026-06-08/09 batches
2026-06-14 to 2026-06-20, collected from 2026-06-15 batch
2026-06-21 to 2026-06-27, collected from 2026-06-24/25 package
2026-06-28 to 2026-07-04, collected from 2026-06-28/29 batches
```

Period labels use the Sunday-to-Saturday calendar week containing the package
anchor/collection date. Do not label a package as `anchor date + 6 days`.
Examples: `2026-06-24` is shown as `2026-06-21 to 2026-06-27`; `2026-06-28`
is shown as `2026-06-28 to 2026-07-04`.

The dashboard reads generated artifacts from each package:

- `manifest.json`
- PNG charts under `charts\`
- CSVs under `data\`
- `unknown_domains_for_review.csv`
- review input files listed in the manifest
- Markdown reports only as listed artifacts, with downloads enabled only in editor mode unless their rendered text is known to be English-only

Domain-registry refresh state, 2026-06-29:

- Georgia's completed domain annotations were merged into `domains.yaml`.
- The registry now has 18 categories and 375 domains.
- New category vocabulary:
  `non-legal-professional`, `independent-news-uk`,
  `independent-news-intl`, `regional-news-uk`, `substack`, and
  `tech-company`.
- Local packages regenerated from the new registry:
  2026-06-08/09, 2026-06-15, and 2026-06-24.
- nlp3 packages regenerated from the new registry:
  2026-06-08/09, 2026-06-15, 2026-06-24, and 2026-06-28.
- The nlp3-generated 2026-06-28 package plus raw answer JSON under
  `outputs\2026-06-28` and `outputs\2026-06-29` were copied back to local so
  local package discovery and Answer Explorer can inspect the same latest week.
- Unknown-domain review rows after regeneration:
  761 for 2026-06-08/09, 789 for 2026-06-15, 954 for 2026-06-24, and 937 for
  2026-06-28.
- The new categories now appear in each regenerated package's
  `data\source_category\source_category_counts.csv`.

## 2. Non-Negotiable UI Requirements

- All visible Streamlit UI text must be English-only.
- In read-only viewer mode, the dashboard is browse-only: no download button, upload control, chart image export, server-side job, or `domains.yaml` write may execute. Plotly charts remove image export controls, uploads must not render an active uploader, and bounded tables must route exports through the shared full-CSV buttons. Use the shared helpers in `app\dashboard_lib\ui.py`; do not call `st.download_button`, `st.file_uploader`, `st.plotly_chart`, or `st.dataframe` directly from page files.
- Every KPI group, chart, PNG gallery, CSV preview, and review/action section must have a nearby explanation. Prefer the chart/table-adjacent right-side explanation card pattern over a large glossary at the page top.
- Explanation cards must include the relevant fields, calculations, source artifact, and caveats where applicable. For example, a diversity chart must define the selected diversity metric and show whether it is semantic diversity, redundancy, or effective domains.
- Use the weekly period label anywhere a user is comparing packages.
- Hide only framework chrome that interferes with the app, such as the Streamlit default header/toolbar. Do not hide dashboard status messages, read-only warnings, or job logs.
- On mobile widths, preserve the custom top `Pages` navigation row. It is the primary page navigation for collaborators using the public phone view.
- The public/read-only dashboard may offer Admin unlock in the sidebar, but normal collaborator guidance should still describe viewer mode as the default.
- Keep caveats visible:
  - Review priority is not legal risk.
  - Source importance is not causal influence.
  - Stance proxy is not publisher ideology.
  - Claim support is not human fact-checking.
- Do not render historical generated Markdown report bodies inline if they can introduce non-English text. List the report files; downloads are editor-mode only.
- Keep tables bounded by default. Large CSVs should preview the first bounded rows and explain the limit. Editor-mode downloads must export the complete source CSV artifact, not only the top 25/top 50/visible preview rows.
- Use a quiet research/operations dashboard style: restrained colors, sidebar package selection, chart-first layouts, compact heading scale, bounded tables in expanders, and no landing-page/marketing layout.

## 3. Required Page Behavior

### Home

- Sidebar package selector plus visible weekly period label.
- KPI cards for planned cells, status counts, unknown domains, source occurrences, and artifact counts.
- Captions explaining what each KPI group means.
- A timeline across all refreshed packages.
- Report-file list, not inline report rendering; report downloads are editor-mode only.

### 1. Weekly Run Setup

- Let the user choose a week date, run mode, previous baseline package, and readiness state.
- Explain run mode directly on the page:
  - `plan-only` validates the weekly setup and planned commands without provider collection.
  - `report-only` rebuilds reports, charts, CSVs, comparisons, and dashboard packages from existing batch outputs.
  - `run-live` collects fresh provider responses and can spend provider credits.
- Explain previous baseline package directly on the page: it is one earlier weekly package used as the baseline for week-over-week package-generation outputs; choosing `None` creates a standalone weekly package.
- The previous baseline package selector must be based on the target `Week date`, not on the package selected in the sidebar. For a 2026-06-28 run, `2026-06-21 to 2026-06-27 [academic_value_simulation_2026-06-24]` must be available and should be the default baseline.
- The page must explicitly distinguish this single baseline selector from the N-week analytical selector on the `Weekly Comparison` page.
- Provide four provider API key password fields for the job: OpenAI, Anthropic, Gemini/Google, and Perplexity.
- Blank provider API key fields must inherit server-side defaults from the running process/`.env`.
- Nonblank provider API key fields must be passed only as temporary environment variables to the submitted background job; they must not be written to `.env`, job JSON, or terminal logs.
- Show plan-only, report-only, and live-run command previews.
- Report-only can be executable from the UI.
- Live-run must require explicit readiness confirmation before it becomes executable.
- If the process is running with `LLM_AUDIT_DASHBOARD_READ_ONLY=1`, job-start buttons must remain disabled until Admin unlock succeeds for the current browser session.
- If any dashboard job is `queued` or `running`, Weekly Run Setup must disable the input controls and `Start weekly job` button to prevent duplicate background jobs after refreshes, tab duplication, or repeated clicks.
- A running job must show a `Cancel running job` control. It is disabled in read-only viewer mode and becomes available after Admin unlock. Cancelling should terminate the recorded wrapper/child process tree where possible and mark the job `cancelled`.
- Starting a job must create dashboard job records under `outputs\dashboard_jobs\`.
- Successful `report-only` and `run-live` jobs must create or refresh `outputs\academic_value_simulation_<week-date>\manifest.json`; the page should show this expected package path for the selected target week.
- After a job completes, the package selector should discover the new/updated package on the next page rerun/refresh through manifest-signature cache invalidation. Do not rely on restarting Streamlit as the normal package refresh mechanism.
- Show job status, progress, elapsed time, and terminal-style logs. Logs must render in a fixed-height scrollable box rather than expanding the page indefinitely.
- Preserve readable line breaks in job logs. `app\dashboard_lib\ui.py::format_log_text()` is responsible for splitting wrapped provider progress markers such as `[42/900]`, `Warning:`, `PARTIAL (...)`, and `FAILED (...)` before rendering the scrollable log box.
- Never start provider API work silently.

### 2. Batch Progress

- Show batch manifests listed by the selected package.
- Explain `ok`, `partial`, and `failed`.
- Show provider/status breakdown and logical repeat coverage.
- Keep latest job/error rows bounded and filterable.

### 3. Source Category

- Single-week view: searched/cited categories, top domains, provider preferences, unknown-domain queue.
- Multi-week view: package multi-select comparing domain/category/provider differences.
- Show top categories/domains across selected weeks.
- Show new and dropped domains between selected weeks.
- Explain source role, category, domain count, share, unknown-domain meaning, and how source-category CSVs are generated from enriched source occurrences.

### 4. Enrichment Legal Signals

- Show enrichment attribute shares by provider/source role.
- Explain each attribute group: fetch status, license status, paywall status, robots/AI status, TDM reservation, partner status, attribution status, overlap status, analysis text basis, and review risk level.
- Keep the legal caveat visible: these are machine-visible signals for review triage, not legal conclusions.
- When the selected attribute changes, the local explanation card must change with it.
- Static PNG charts can share one source CSV. In the generated enrichment gallery, repeated `Source artifact` paths are expected because each chart filters the same normalized CSV by a different `attribute` and `source_role`; the UI must explain this so users do not read repeated paths as duplicate charts.

### 5. Faithful Diversity

- Show relevance, diversity, coverage, claim support, and generated Faithful/Diversity charts.
- Explain relevance, importance, claim support, semantic diversity, redundancy, effective domains, searched source, and cited source.
- Add cross-week diversity comparison for selected packages and source roles.
- Formula requirements:
  - answer-source relevance = `0.45*dense cosine + 0.35*sparse TF-IDF cosine + 0.20*max(verbatim ratio, near-verbatim ratio, max sentence similarity)`, clipped to `[0, 1]`.
  - source importance = `answer_source_relevance_score * rank_weight * text_basis_weight`, clipped to `[0, 1]`.
  - redundancy = `max(mean pairwise dense similarity, mean pairwise sparse similarity)` within a source pool.
  - semantic diversity = `1 - redundancy`; it is not combined with effective domains.
  - domain entropy = `-sum(p_domain * ln(p_domain))`.
  - domain HHI = `sum(p_domain^2)`.
  - effective domains = `exp(domain_shannon_entropy)`.
  - answer sentence coverage = covered answer sentences divided by answer sentences, using the cited-source sparse-similarity threshold documented in `metric_dictionary.py`.
  - claim support is the automated source-evidence proxy documented in `metric_dictionary.py`, not human fact-checking.

### 6. Weekly Comparison

- Support selecting two or more packages.
- Compare:
  - provider/category/domain changes across weeks;
  - top category and top domain per selected week;
  - new domains entering and old domains dropping out;
  - searched vs cited diversity metrics;
  - package-level status and unknown-domain movement.
- Continue to display package-local weekly-comparison CSVs when available.
- Each comparison chart/table must state whether it is using manifests, source-category CSVs, provider preference CSVs, domain-count CSVs, or Faithful/Diversity CSVs.

### 7. Manual Review

- Make `unknown_domains_for_review.csv` the primary workflow.
- Explain the upload format:
  - `domain` is required.
  - At least one action column is required, such as `collaborator_category`, `suggested_category`, `collaborator_publisher`, `collaborator_notes`, or `remove`.
  - Blank action cells mean no change.
  - `remove` marks a row to ignore from import.
- Provide a visible example table and an editor-mode downloadable example annotation CSV near the upload validator.
- Explain that the upload can be a completed copy of `unknown_domains_for_review.csv` or a CSV matching the example format.
- Provider-specific or other review files are optional references, not required upload inputs; downloading them is editor-mode only.
- Add a high-priority enrichment review evidence bridge for File 02. The page must load `data\enrichment\high_priority_enrichment_review_queue.csv` and attach representative URL samples from `data\source_category\source_occurrences_all.csv` by provider, domain, and category where possible.
- File 02 remains aggregate-level (`provider x category x domain`). Do not collapse it to one row per domain, and do not present attached sample URLs as exhaustive evidence.
- If no matching sample URL is available, the evidence table must show `evidence_status=no_matching_url` and `suggested_georgia_review_status=needs_url_sample`; the page text must tell reviewers not to guess.
- Uploaded CSV must be validated, previewed, and summarized before apply. Uploads are editor-mode only.
- Applying changes must create a timestamped backup of `domains.yaml`.
- Applying changes must update only explicit reviewed domain rows and must not change raw provider JSON.
- Success/error messages should use project-relative paths for backup files.
- In read-only viewer mode, downloads and uploads are disabled. Upload validation, preview, and applying `domains.yaml` changes require Admin unlock/editor mode.

### 8. Answer Explorer

- Load answer records from the batch manifests listed in the selected package's `batch_scope`.
- Resolve raw provider answer JSON paths in a portable way so Windows-style paths in older manifests still resolve on nlp3 under `outputs/YYYY-MM-DD/`.
- Let the user filter by topic, framing, question/prompt, provider, logical repeat, and status.
- Treat physical `attempt_no` as provenance and `repeat_index` as the analytic repeat. Logical repeats should come from package source-occurrence CSVs when available, with batch-scope fallback mapping when needed.
- Show one saved answer run per provider/prompt/repeat row. The user must be able to open a row through an explicit `Open` button or equivalent row-selection control.
- The selected answer detail panel must show provider, repeat, framing, status, model, prompt text, saved answer text, source selection justification, and validation notes.
- Show cited and searched sources separately. For each source, show title, website/domain, URL, snippet or cited text where available, category/publisher when available, source role, and rank.
- Show source snapshots only when an artifact package contains a captured snapshot image path. Current packages do not contain webpage snapshot images; the page must state that directly instead of generating or implying one.
- In editor mode, provide filtered metadata CSV and answer/source JSONL downloads. In read-only viewer mode, use `render_download_button` so the controls are disabled.
- Keep answer/source tables bounded and avoid direct `st.dataframe` calls outside `app\dashboard_lib\ui.py`.
- Explain that answer inspection is source-backed from raw JSON and batch manifests and does not recompute metrics or mutate raw provider JSON.

## 4. Backend Helper Expectations

Prefer helpers under `app\dashboard_lib\`:

- `week_metadata.py`: package names, weekly periods, collection labels, display labels.
- `metric_dictionary.py`: metric definitions, captions, attribute definitions, caveats.
- `comparison.py`: normalized multi-package CSV loading and comparison tables.
- `annotation.py`: upload validation, proposed domain update preview, backup, safe apply, and File 02 aggregate-to-sample evidence matching.
- `answer_explorer.py`: raw answer JSON loading, batch manifest mapping, portable run-path resolution, logical repeat mapping, source-card rows, and answer metadata/JSONL export generation.
- `job_runner.py` or expanded `pipeline_runner.py`: command specs, background job records, status, logs, and progress.
- `scripts/import_raw_runs_to_db.py`: PostgreSQL backfill for provider response JSON. It imports only `*__*__attempt*.json` raw response files and skips report/summary JSON in date folders.

Existing helpers may be expanded where cleaner. Keep `app\lib.py` intact as legacy DB helper.

## 5. Commands

Package refresh commands already used:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_academic_value_simulation.py --out outputs\academic_value_simulation_2026-06-08_2026-06-09 --batch phase3-2026-06-08 1 phase3-2026-06-08 --batch phase3-2026-06-09-r4 4 phase3-2026-06-09-r4 --source-label "2026-06-08/09 weekly 4-repeat package" --faithful-python D:\anaconda3\envs\llmaudit\python.exe --embedding-model all-MiniLM-L6-v2 --bootstrap-samples 400 --compute-faithful --force
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_academic_value_simulation.py --out outputs\academic_value_simulation_2026-06-15 --batch phase3-2026-06-15 1 phase3-2026-06-15 --source-label "2026-06-15 weekly 4-repeat package" --faithful-python D:\anaconda3\envs\llmaudit\python.exe --embedding-model all-MiniLM-L6-v2 --bootstrap-samples 400 --compute-faithful --compare-previous outputs\academic_value_simulation_2026-06-08_2026-06-09 --previous-label 2026-06-08/09 --current-label 2026-06-15 --force
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --compare-previous outputs\academic_value_simulation_2026-06-15 --previous-label 2026-06-15 --current-label 2026-06-24 --force
```

Run the dashboard:

```powershell
D:\anaconda3\envs\llmaudit\python.exe -m streamlit run app\Home.py --server.port 8501
```

Validate before handoff:

```powershell
D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts app tests
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q
```

Latest validation result:

```text
D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts app tests -> passed
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q -> 128 passed, 15 warnings
Streamlit browser smoke across Home plus the original seven pages -> passed; description and local explanation cards visible; no CJK text or local Windows root path visible
D:\anaconda3\envs\llmaudit\python.exe -m compileall app tests after viewer-mode export lock -> passed
D:\anaconda3\envs\llmaudit\python.exe -m pytest tests\test_dashboard_read_only.py tests\test_dashboard_ui_contract.py tests\test_dashboard_job_runner.py tests\test_dashboard_annotation.py tests\test_dashboard_comparison.py tests\test_dashboard_package_loader.py tests\test_dashboard_pipeline_runner.py -q after viewer-mode export lock -> 34 passed
nlp3 .venv/bin/python -m compileall app tests after viewer-mode export lock -> passed
nlp3 same 34-test dashboard suite after viewer-mode export lock -> 34 passed
Public read-only smoke after viewer-mode export lock -> Manual Review disables all dashboard download controls and renders no file input; Weekly Comparison removes Plotly Download/PNG/Image export; Weekly Run Setup keeps Start and Cancel disabled while a job is active in viewer mode
Log wrapping repair after viewer-mode export lock -> local and nlp3 `compileall app tests` passed; local and nlp3 `pytest tests\test_dashboard_ui_contract.py tests\test_dashboard_read_only.py -q` returned 14 passed; public Weekly Run Setup smoke showed readable line breaks in `.audit-log-box`
Answer Explorer local validation -> `python -m compileall app tests` passed; `python -m pytest tests\test_dashboard_answer_explorer.py tests\test_dashboard_ui_contract.py -q` returned 11 passed; package load smoke for `outputs\academic_value_simulation_2026-06-24` returned 1200 answer runs and repeat coverage 1-4
Answer Explorer nlp3 validation -> `.venv/bin/python -m compileall app tests` passed; `.venv/bin/python -m pytest tests/test_dashboard_answer_explorer.py tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py tests/test_dashboard_job_runner.py -q` returned 23 passed; public `/Answer_Explorer` smoke confirmed filters, answer rows, saved answer text, cited/searched source tabs, and the no-snapshot note after old-week raw JSON was synced to nlp3
PostgreSQL old-week raw import -> `scripts/import_raw_runs_to_db.py --dry-run` found 4001 old-week provider response JSON files; actual nlp3 import completed with `imported=4001 failed=0`; DB counts after import are `runs=3955`, `answers=3955`, `raw_responses=3955`, and `source_occurrences=66963`
Answer Explorer category repair -> raw source rows without embedded category now use `domains.yaml`/suffix-rule fallback in `app/dashboard_lib/answer_explorer.py`; `save_to_db()` also writes no-fetch registry classifications into `source_documents`, `source_enrichments`, and `source_occurrence_enrichments` during raw-response import. Local and nlp3 `compileall src app tests` passed; local and nlp3 `pytest tests/test_storage_db.py tests/test_dashboard_answer_explorer.py tests/test_import_raw_runs_to_db.py -q` returned 8 passed. Old-week nlp3 backfill now has `source_documents=15679`, `source_enrichments=15679`, `source_occurrence_enrichments=66963`, `occurrences_without_enrichment=0`, and `gov.uk` verifies as `government` for 5532 occurrences.
Local PostgreSQL transfer -> local historical DB rows were migrated to nlp3 via JSONL/GZip natural-key bundles, not whole-DB restore. Final nlp3 counts are `runs=4256`, `answers=4256`, `raw_responses=4256`, `source_occurrences=75159`, `source_documents=17646`, `source_enrichments=17646`, `source_occurrence_enrichments=75159`, and `metrics_run=600`; `missing_occurrence_enrichment=0`. Local DB had no populated embedding or Faithful/Diversity DB metric rows (`embedding_cache=0`, `source_relevance_metrics=0`, `source_pool_metrics=0`, `source_selection_metrics=0`), so dashboard Faithful/Diversity views still use package CSV/Markdown artifacts.
```

Current local app URL:

```text
http://localhost:8501
```

## 5.1 Linux `nlp3` Deployment

Current deployed path:

```text
/LOCAL2/thz501/gatekeeper
```

Current public review URL:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

The public quick tunnel should target the read-only dashboard on
`127.0.0.1:8502` by default. The owner/write-capable dashboard remains on
`127.0.0.1:8501` for SSH/local access.

The current quick-tunnel URL is not guaranteed to stay fixed. Print the current
URL with:

```bash
bash deploy/nlp3/current_tunnel_url.sh
cat logs/current_tunnel_url.txt
```

Tunnel start/restart now sends a human-readable email with the current public
URL to `Georgia.Jenkins@liverpool.ac.uk` and `thz501@liverpool.ac.uk` by
default. The email must not include `http://127.0.0.1:8502`.

The CS collaborator maintenance manual is:

```text
docs/NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md
```

The non-CS dashboard user manual for Georgia is:

```text
docs/GEORGIA_DASHBOARD_USER_MANUAL.md
```

The Codex-facing nlp3 operations runbook is:

```text
docs/CODEX_NLP3_OPERATIONS_RUNBOOK.md
```

Remote start/restart commands:

```bash
ssh nlp3
cd /LOCAL2/thz501/gatekeeper
./start_dashboard.sh
bash deploy/nlp3/start_dashboard.sh
bash deploy/nlp3/start_tunnel.sh
bash deploy/nlp3/status.sh
bash deploy/nlp3/current_tunnel_url.sh
bash deploy/nlp3/notify_tunnel_url.sh --force
curl http://127.0.0.1:8501/_stcore/health
```

Remote runtime state:

- Python environment: `.venv` with Python 3.11.
- PyTorch/embedding environment is installed in the same `.venv`: `torch==2.5.1+cu121`, CUDA 12.1 runtime, `sentence-transformers==5.1.0`, `transformers==4.57.6`, `scikit-learn==1.8.0`, `matplotlib==3.10.5`, and `seaborn==0.13.2`.
- Provider SDK environment is installed in the same `.venv`: `perplexityai==0.34.0`, `openai==2.36.0`, `anthropic==0.102.0`, `google-generativeai==0.8.5`, and `google-genai==1.32.0`.
- Server provider API keys are not currently stored in nlp3 `.env`; blank Weekly Run Setup API key fields will not work until server secrets are configured. For now, use the form's temporary API key fields for live jobs.
- Answer Explorer requires the historical raw provider JSON directories referenced by batch manifests. The server now has the raw old-week directories needed by the three baseline packages: `outputs/2026-06-07`, `outputs/2026-06-08`, `outputs/2026-06-09`, `outputs/2026-06-15`, `outputs/2026-06-16`, `outputs/2026-06-17`, `outputs/2026-06-24`, `outputs/2026-06-25`, and `outputs/2026-06-26`. Do not delete these directories if answer inspection must keep working.
- PostgreSQL now also contains old baseline provider responses plus historical local DB rows. The current dashboard remains package/file-first, but DB-first legacy helpers can now query `runs`, `answers`, `raw_responses`, `source_occurrences`, richer source-document/enrichment rows, and `metrics_run` for the baseline/local historical runs.
- Source-category enrichment tables are backfilled/upgraded from local DB and `domains.yaml`: `source_documents=17646`, `source_enrichments=17646`, and `source_occurrence_enrichments=75159`. Do not render raw source categories as final unless they have been checked against the registry fallback; `gov.uk` should display as `government`.
- Local DB did not contain populated embedding rows or Faithful/Diversity DB metric rows. Keep using package artifacts under `data/faithful_diversity/` unless the DB metric tables are explicitly populated later.
- Do not import the active 2026-06-28 live run until the job finishes writing raw JSON/package artifacts.
- GPU smoke test: PyTorch sees NVIDIA TITAN V and NVIDIA GeForce GTX 1080 Ti; `sentence-transformers/all-MiniLM-L6-v2` encoded one test sentence on CUDA with shape `(1, 384)`.
- Streamlit listens on `0.0.0.0:8501`.
- Read-only collaborator Streamlit can run on `127.0.0.1:8502` with `LLM_AUDIT_DASHBOARD_READ_ONLY=1`.
- In read-only mode, package browsing, filters, static PNG viewing, and interactive chart viewing remain available; downloads, uploads, Plotly chart image export, job starts, and `domains.yaml` writes are blocked until Admin unlock succeeds for that browser session.
- When an admin password hash is configured in `.env`, the read-only process shows a sidebar Admin unlock. A successful unlock enables editor controls for the current browser session only.
- The top Streamlit header/menu chrome is intentionally hidden by shared CSS in `app/dashboard_lib/ui.py`.
- The custom mobile `Pages` navigation row must stay visible in phone-width smoke tests.
- Streamlit PID/logs: `outputs/dashboard_runtime/streamlit_8501.pid`, `outputs/dashboard_runtime/streamlit_8501.out.log`, and `outputs/dashboard_runtime/streamlit_8501.err.log`.
- PostgreSQL runs as a user-space service from `.venv`, data directory `db/postgres`, local port `127.0.0.1:55432`.
- PostgreSQL database: `gatekeeper`, initialized with 24 public objects.
- PostgreSQL connection values on nlp3: host `127.0.0.1`, port `55432`, database `gatekeeper`, user `thz501`; password is stored in `/LOCAL2/thz501/gatekeeper/.env` and must not be committed in plaintext.
- PostgreSQL table/view list: `deploy/nlp3/POSTGRES_CONNECTION.md` and `deploy/nlp3/postgres_tables.tsv`.
- Access matrix and production public-access request: `deploy/nlp3/ACCESS_MATRIX.md` and `deploy/nlp3/PUBLIC_ACCESS_REQUEST.md`.
- Cloudflare quick tunnel binary/logs: `bin/cloudflared`, `logs/cloudflared.pid`, `logs/cloudflared.log`.
- Cloudflare quick tunnel URL and notification logs: `logs/current_tunnel_url.txt`, `logs/last_notified_tunnel_url.txt`, and `logs/tunnel_notifications.log`.
- Checked-in deployment helper scripts: `deploy/nlp3/start_dashboard.sh`, `deploy/nlp3/start_tunnel.sh`, `deploy/nlp3/restart_tunnel.sh`, `deploy/nlp3/current_tunnel_url.sh`, `deploy/nlp3/notify_tunnel_url.sh`, and `deploy/nlp3/status.sh`.
- English manuals added on 2026-06-27:
  - `docs/NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md` covers nlp3 service maintenance, credentials, PostgreSQL details, start/stop/restart commands, logs, weekly reruns, public-access alternatives, and troubleshooting.
  - `docs/GEORGIA_DASHBOARD_USER_MANUAL.md` is the non-CS page-by-page guide with clean numbered screenshots for Home, Weekly Run Setup, Batch Progress, Source Category, Enrichment Legal Signals, Faithful Diversity, Weekly Comparison, and Manual Review.
- Screenshot assets for Georgia's guide live under `docs/manual_assets/georgia_dashboard/`; numbered versions live under `docs/manual_assets/georgia_dashboard/numbered/`. Regenerate them with `docs/manual_assets/georgia_dashboard/annotate_screenshots.py` after recapturing page screenshots.

Regeneration caveats after the 2026-06-29 domain refresh:

- Old package regeneration on nlp3 requires the full enrichment JSONL files
  under `outputs/enrichment_phase3-*_cited_full.jsonl` and
  `outputs/enrichment_phase3-*_searched_full.jsonl`, not only raw provider JSON
  and package directories.
- The 2026-06-29 nlp3 rebuild initially failed because old-week enrichment JSONL
  files for 2026-06-08/09, 2026-06-15, and 2026-06-24 were absent on nlp3; they
  were synced from local and should not be deleted if old packages may need to
  be regenerated again.
- `scripts/generate_0906_reports.py` now contains `resolve_manifest_path()` and
  `manifest_path_keys()` so Windows-authored batch manifests can be rebuilt on
  Linux. Keep `tests/test_0906_reporting.py::test_manifest_path_resolver_remaps_windows_outputs_path`
  passing whenever the batch manifest format changes.
- Streamlit package discovery uses `st.cache_data`; after regenerating packages
  in-place on nlp3, restart owner/read-only Streamlit or clear the cache so the
  public dashboard immediately reads the new manifests.

Remote validation already run:

```text
.venv/bin/python -m compileall app src scripts tests -> passed
.venv/bin/python -m pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_pipeline_runner.py tests/test_dashboard_job_runner.py tests/test_dashboard_annotation.py tests/test_dashboard_comparison.py tests/test_dashboard_package_loader.py -q -> 18 passed
.venv/bin/python -m pytest tests/test_db.py tests/test_storage_modes.py tests/test_storage_db.py -q -> 9 passed
.venv/bin/python -m pytest tests/test_faithful_diversity.py tests/test_faithful_diversity_api.py -q -> 13 passed
.venv/bin/python -m pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_annotation.py tests/test_dashboard_ui_contract.py -q -> 11 passed
.venv/bin/python -m pytest tests/test_dashboard_read_only.py tests/test_dashboard_job_runner.py tests/test_dashboard_annotation.py -q on 2026-06-28 -> 10 passed
.venv/bin/python -m pytest tests/test_dashboard_package_loader.py tests/test_dashboard_pipeline_runner.py tests/test_dashboard_comparison.py tests/test_dashboard_ui_contract.py -q after calendar-week-label update on 2026-06-28 -> 15 passed
.venv/bin/python -m pytest tests/test_dashboard_comparison.py tests/test_dashboard_package_loader.py tests/test_dashboard_pipeline_runner.py tests/test_dashboard_ui_contract.py -q after deterministic Source Category sorting on 2026-06-28 -> 16 passed
PyTorch CUDA smoke -> torch 2.5.1+cu121, CUDA 12.1, 2 visible GPUs
SentenceTransformer smoke -> `sentence-transformers/all-MiniLM-L6-v2`, CUDA device, embedding shape `(1, 384)`
Public browser smoke through trycloudflare URL after calendar-week-label update -> dashboard visible, selected weekly package shows `2026-06-21 to 2026-06-27`, old `2026-06-24 to 2026-06-30` label absent, no Streamlit exception
Read-only collaborator service on nlp3 -> PID 672213 on 127.0.0.1:8502, health ok
SSH tunnel simulation -> local 8510 forwarded to nlp3 127.0.0.1:8502, health ok
deploy/nlp3/status.sh after local/nlp3/webpage parity deployment on 2026-06-28 -> owner PID 672200, read-only PID 672213, cloudflared PID 1370525, PostgreSQL PID 913310, local health ok, database table count 24
Public quick-tunnel health check on 2026-06-28 -> `ok`
Local/remote stable-file parity on 2026-06-28 -> 605 files compared, 0 missing, 0 extra, 0 content diffs
Local read-only 8503 vs public tunnel webpage parity on 2026-06-28 -> Home plus the original seven page files had identical visible text
Local compile/test after mobile-navigation fix on 2026-06-28 -> `compileall app tests` passed; `pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py tests/test_dashboard_package_loader.py -q` returned 14 passed
Remote compile/test after mobile-navigation fix on 2026-06-28 -> `compileall app tests` passed; `pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py -q` returned 9 passed
deploy/nlp3/status.sh after mobile-navigation deployment on 2026-06-28 -> owner PID 824711, read-only PID 824725, cloudflared PID 1370525, PostgreSQL PID 913310, local health ok, database table count 24
Public phone-width smoke after mobile-navigation deployment on 2026-06-28 -> `.audit-mobile-nav` visible; `Review` link opened `/Manual_Review`; stale sidebar-only unlock wording absent
Local compile/test after Weekly Run Setup previous-baseline fix on 2026-06-28 -> `compileall app tests` passed; `pytest tests/test_dashboard_pipeline_runner.py tests/test_dashboard_ui_contract.py -q` returned 11 passed
Remote compile/test after Weekly Run Setup previous-baseline fix on 2026-06-28 -> `compileall app tests` passed; `pytest tests/test_dashboard_pipeline_runner.py tests/test_dashboard_ui_contract.py -q` returned 11 passed
deploy/nlp3/status.sh after Weekly Run Setup previous-baseline fix on 2026-06-28 -> owner PID 993028, read-only PID 993038, cloudflared PID 1370525, PostgreSQL PID 913310, local health ok, database table count 24
Public Weekly Run Setup smoke after previous-baseline fix on 2026-06-28 -> target period `2026-06-28 to 2026-07-04`; previous baseline default `2026-06-21 to 2026-06-27 [academic_value_simulation_2026-06-24]`; N-week clarification visible
Provider import smoke after provider-SDK repair on 2026-06-28 -> `perplexity`, `openai`, `anthropic`, `google.generativeai`, `google.genai`, and `src.wrapper.PROVIDERS` imported successfully
Remote provider/config test after provider-SDK repair on 2026-06-28 -> `pytest tests/test_provider_config.py tests/test_dashboard_pipeline_runner.py -q` returned 14 passed, 1 warning
Remote weekly plan-only smoke after provider-SDK repair on 2026-06-28 -> `run_weekly_academic_pipeline.py --week-date 2026-06-28 --plan-only --compare-previous outputs/academic_value_simulation_2026-06-24 --previous-label 2026-06-24 --current-label 2026-06-28 --force` passed
Remote dependency check after provider-SDK repair on 2026-06-28 -> `pip check` reported no broken requirements
Cost-estimation fallback repair on 2026-06-28 -> `estimate_batch_cost.py` now falls back to official provider costs in `config/cost_profiles.yaml` when nlp3 lacks historical raw run JSON for profile history dates; it warns that source-count validation is unavailable instead of exiting
Local cost-fallback validation on 2026-06-28 -> `compileall src scripts tests` passed; `pytest tests/test_pricing.py tests/test_provider_config.py tests/test_dashboard_pipeline_runner.py -q` returned 21 passed, 1 warning
Remote cost-fallback validation on 2026-06-28 -> `compileall src scripts tests` passed; `pytest tests/test_pricing.py tests/test_provider_config.py tests/test_dashboard_pipeline_runner.py -q` returned 21 passed, 1 warning
Remote repeat-3 cost estimate after fallback repair on 2026-06-28 -> estimated `$47.70` for the first 900-call chunk using official profile costs; weekly `--plan-only` passed; no partial `phase3-2026-06-28-1/2` manifests or `academic_value_simulation_2026-06-28` package existed after the failed preflight jobs
Local job-lock/cancel validation on 2026-06-28 -> `compileall app tests` passed; `pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_ui_contract.py -q` returned 15 passed
Remote job-lock/cancel validation on 2026-06-28 -> `compileall app tests` passed; `pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_ui_contract.py -q` returned 15 passed
Public Weekly Run Setup smoke after job-lock/cancel deployment on 2026-06-28 -> active running job `20260628_165237_aa674552` detected; `Start weekly job` disabled; `Cancel running job` disabled in read-only viewer mode; `.audit-log-box` visible with fixed max height and `overflow: auto`
Georgia domain-registry merge on 2026-06-29 -> local and nlp3 `domains.yaml` synced; `pytest tests/test_domains.py tests/test_enrichment.py tests/test_dashboard_annotation.py -q` returned 29 passed on both machines.
Domain-aware package regeneration on 2026-06-29 -> local packages 2026-06-08/09, 2026-06-15, and 2026-06-24 rebuilt; nlp3 packages 2026-06-08/09, 2026-06-15, 2026-06-24, and 2026-06-28 rebuilt; local copied back the nlp3 2026-06-28 package plus `outputs/2026-06-28`, `outputs/2026-06-29`, and the two 2026-06-28 batch manifests.
Cross-platform report-regeneration validation on 2026-06-29 -> local and nlp3 `pytest tests/test_0906_reporting.py tests/test_academic_value_simulation.py tests/test_dashboard_package_loader.py tests/test_dashboard_comparison.py tests/test_domains.py -q` returned 18 passed; local and nlp3 `pytest tests/test_dashboard_answer_explorer.py tests/test_0906_reporting.py tests/test_dashboard_package_loader.py tests/test_dashboard_comparison.py tests/test_domains.py -q` returned 20 passed.
Answer Explorer 2026-06-28 local smoke on 2026-06-29 -> `load_answer_records()` loaded 1200 answer records and resolved the first `/LOCAL2/.../outputs/...` manifest path to local `D:\current\wrapper_demo\outputs\2026-06-28\...`.
NLP3 Streamlit restart after domain-aware regeneration on 2026-06-29 -> owner PID `1781930`, read-only PID `1781943`, health ok; Cloudflared PID `1370525` and PostgreSQL PID `913310` unchanged.
Dashboard package-cache/source-artifact repair on 2026-06-29 -> nlp3 job `20260628_165237_aa674552` was verified as `succeeded` and generated `outputs/academic_value_simulation_2026-06-28`; `cached_packages()` now keys on `package_manifest_signature()` so new/updated package manifests appear after page rerun/refresh; PNG explanation cards now show chart-specific source-artifact slice notes. Local and nlp3 `pytest tests/test_dashboard_package_loader.py tests/test_dashboard_ui_contract.py -q` returned 15 passed; local and nlp3 `compileall app tests` passed; nlp3 Streamlit restarted to owner PID `1860097` and read-only PID `1860109`; public tunnel returned HTTP 200 and local read-only health returned `ok`.
Full-CSV download and Field Guide repair on 2026-06-29 -> `app/dashboard_lib/ui.py` now centralizes full-CSV download notes and controls; `csv_preview()` annotates artifact-backed DataFrames so `bounded_dataframe()` downloads the complete source CSV even when the screen preview is bounded; chart explanation cards expose full source CSV downloads; Plotly image export buttons are removed; each page now has a top `Field guide` popover plus the bottom full dictionary. Local and nlp3 `pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_package_loader.py -q` returned 17 passed; local and nlp3 `compileall app tests` passed; local and nlp3 AppTest rendered Home plus pages 1-8 with zero exceptions; nlp3 Streamlit restarted to owner PID `1923442` and read-only PID `1923453`, both health checks ok.
Annotation evidence bridge on 2026-06-29 -> `app/dashboard_lib/annotation.py` added `build_enrichment_review_evidence_table()`; Manual Review now shows "High-Priority Enrichment Review Evidence" with File 02 aggregate rows linked to representative package source-occurrence URLs where available. `compileall app tests` passed; targeted dashboard tests returned 22 passed with `TMP`/`TEMP` set to `tmp\pytest`.
```

Local/server parity validation, 2026-06-27:

```text
Local path: D:\current\wrapper_demo
Server path: /LOCAL2/thz501/gatekeeper
Compared source/artifact files after read-only access update: 504 executable/artifact files, excluding the two self-updating handoff docs
Mismatches: 0
Stable executable/artifact hash excluding these two self-updating handoff docs: 8b22beb9cab6bb9391612197a387bb9240a7343a2b2d356e6342af87ca210598 across 509 files
Dashboard package loader summaries matched exactly for all three refreshed weekly packages.
Local Streamlit restarted on port 8501, PID 21588, health ok.
nlp3 owner/read-only Streamlit PIDs from this earlier parity check were superseded by the 2026-06-28 calendar-week-label deployment status above.
Cloudflare quick-tunnel health check: ok.
```

After the 2026-06-28 admin-unlock, top-header CSS, tunnel notification, and
manual-screenshot updates, the remote Streamlit services were restarted and
health-checked. The changed docs should still be synced to nlp3 whenever this
file or the handoff/manuals are edited locally.

Important deployment caveats:

- Direct public IP access is not currently available from user-space configuration. nlp3 listens on 10.x private networking; the observed outbound public IP does not accept inbound `:8501`.
- `ssh1.csc.liv.ac.uk` can reach nlp3 internally, but external high ports on ssh1 are blocked; a user-space proxy on `ssh1:8501` was not externally reachable.
- Rechecked on 2026-06-27: external `ssh1.csc.liv.ac.uk:22` is reachable, but `ssh1.csc.liv.ac.uk:8501` and `138.253.184.201:8501` are not reachable.
- The current public URL is a Cloudflare quick tunnel. It is an immediate review URL, not a guaranteed stable production address.
- The quick tunnel defaults to the read-only dashboard. Use `TUNNEL_URL=http://127.0.0.1:8501 bash deploy/nlp3/start_tunnel.sh` only when intentionally exposing owner/write-capable controls.
- A quick-tunnel restart may produce a new URL. `start_tunnel.sh` and `restart_tunnel.sh` now save the current URL and email it to Georgia and Tianhui unless `TUNNEL_NOTIFY=0` is set.
- For a test-only notification, use `TUNNEL_NOTIFY_EMAILS=thz501@liverpool.ac.uk bash deploy/nlp3/notify_tunnel_url.sh --force`.
- A fixed public IP/port route remains blocked by institutional network policy from user-space. Use `deploy/nlp3/PUBLIC_ACCESS_REQUEST.md` to request a stable reverse proxy, approved port, or managed named tunnel.
- For stable production, use an institutional reverse proxy/opened firewall port or a named Cloudflare tunnel under an owned domain.
- When direct public access is unavailable but a collaborator has nlp3 access, use `deploy/nlp3/start_readonly_dashboard.sh` plus SSH local port forwarding from their own account. Full instructions are in `deploy/nlp3/SSH_TUNNEL_ACCESS.md`.
- Local and remote PostgreSQL use the same compatibility `schema.sql` because pgvector is not installed on nlp3. The original pgvector schema is preserved on the server as `schema_pgvector_original.sql`; embedding-cache DB writes that cast to `::vector` still need pgvector or a small compatibility patch.
- The PostgreSQL role password is set, but local `pg_hba.conf` still uses loopback `trust` authentication. Change it to `scram-sha-256` or `md5` and reload PostgreSQL before treating the password as enforced.
- The deployed `.env` does not contain provider API keys. Live provider runs on nlp3 require server-side secret configuration before use.

## 6. Test And QA Checklist

Tests now cover:

- package week metadata and display labels;
- caption/metric dictionary coverage;
- English-only dashboard source strings;
- multi-week category/domain/provider comparison outputs;
- new and dropped domain detection;
- diversity trend extraction across selected packages;
- manual review CSV validation, preview, backup, and gated apply;
- answer explorer raw JSON loading, portable path resolution, logical repeat mapping, source expansion, and editor-mode metadata export;
- dashboard job command building, status transitions, logs, and live-run confirmation safety.

Manual QA:

- Open Home plus all eight page files.
- Confirm no Chinese text appears in visible Streamlit UI.
- Confirm every chart/table/KPI section has a nearby explanation card or explicit caption.
- Confirm formula-heavy sections explain the calculation next to the chart rather than only in a top-of-page glossary.
- Confirm each refreshed package is shown as a weekly period.
- Confirm multi-week comparison works with all three selected packages.
- Confirm Manual Review explains the CSV format and does not update `domains.yaml` without explicit apply.
- Confirm Weekly Run Setup shows progress/log feedback while a job is running.
- Confirm visible paths are portable project-relative paths, not concrete local Windows paths.

Latest manual/browser QA status:

- Home plus the original seven pages opened successfully in the in-app browser before Answer Explorer was added.
- No Streamlit exception was visible.
- Weekly-period labels were visible on every page.
- No CJK characters were found in visible Streamlit UI text during smoke.
- No `D:\current\wrapper_demo` or `D:/current/wrapper_demo` path was visible during smoke.

## 7. Important Boundaries

- Do not recompute embeddings just to view a package.
- Do not mutate raw provider JSON.
- Do not treat legal/enrichment flags as legal conclusions.
- Do not treat source importance as causal influence.
- Do not treat content stance proxy as publisher ideology.
- Do not make PostgreSQL required for dashboard v2.
- Do not hide live provider execution behind an ordinary button. It must require explicit readiness confirmation.
