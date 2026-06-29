# Codex Project Handoff: LLM Audit Wrapper Demo

Last updated: 2026-06-29

Read this file first in every new Codex conversation for this project. It is the current operational handoff for `D:\current\wrapper_demo`: research aim, implementation state, generated data, known gaps, and exact next commands.

For the CS collaborator server maintenance guide, read:

```text
docs\NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md
```

For Georgia's non-CS dashboard user manual with numbered page screenshots,
read:

```text
docs\GEORGIA_DASHBOARD_USER_MANUAL.md
```

For the Codex-facing nlp3 operations runbook, read:

```text
docs\CODEX_NLP3_OPERATIONS_RUNBOOK.md
```

## 0. Active Dashboard v2 Status, 2026-06-28

The dashboard implementation task is now active. Earlier notes saying not to start UI work are historical and no longer apply.

Current package baseline after the 2026-06-29 domain-registry refresh:

```text
outputs\academic_value_simulation_2026-06-08_2026-06-09
  Weekly period shown in dashboard: 2026-06-07 to 2026-06-13
  Collection dates: 2026-06-08/09
  Current counts: 4 reports, 46 charts, 43 data files, 5 review inputs

outputs\academic_value_simulation_2026-06-15
  Weekly period shown in dashboard: 2026-06-14 to 2026-06-20
  Collection dates: 2026-06-15
  Current counts: 5 reports, 53 charts, 50 data files, 5 review inputs

outputs\academic_value_simulation_2026-06-24
  Weekly period shown in dashboard: 2026-06-21 to 2026-06-27
  Collection dates: 2026-06-24/25
  Current counts: 5 reports, 53 charts, 50 data files, 5 review inputs

outputs\academic_value_simulation_2026-06-28
  Weekly period shown in dashboard: 2026-06-28 to 2026-07-04
  Collection dates: 2026-06-28/29
  Current counts: 5 reports, 53 charts, 50 data files, 5 review inputs
  This package was generated on nlp3 after the live provider run and copied back
  to local with the raw answer JSON needed by Answer Explorer.
```

Weekly period labels use the Sunday-to-Saturday calendar week containing the
collection/run anchor date. For example, `2026-06-24` belongs to `2026-06-21 to
2026-06-27`, while `2026-06-28` starts the next period, `2026-06-28 to
2026-07-04`.
This rule is implemented in `app\dashboard_lib\week_metadata.py`; pipeline
commands still use the package run anchor date, such as `--week-date
2026-06-24`, rather than the Sunday period start.

Dashboard v2 state after the corrective pass:

- `app\Home.py` and `app\pages\1_Weekly_Run_Setup.py` through `app\pages\8_Answer_Explorer.py` load package manifests, CSVs, PNGs, reports, review inputs, batch manifests, and raw answer JSON artifacts.
- `app\dashboard_lib\package_loader.py`, `week_metadata.py`, `metric_dictionary.py`, `comparison.py`, `annotation.py`, `answer_explorer.py`, `job_runner.py`, `pipeline_runner.py`, and `ui.py` hold the package-first dashboard helper layer.
- Sidebar package labels now show weekly periods and collection labels.
- Visible Streamlit UI text is English-only.
- Generated Markdown reports are listed instead of rendered inline. They are downloadable only in editor mode.
- KPI, chart, table, queue, upload, and job-control sections now have captions or metric explanations.
- Every page has a compact "What this page shows and how it is generated" description, plus a top `Field guide` popover for page-level column/formula definitions. Detailed field definitions and formulas are placed beside the relevant chart/table as right-side explanation cards, with a collapsed "Full page data dictionary" reference still kept at the bottom.
- Faithful/Diversity and Weekly Comparison now explain the actual formulas for answer-source relevance, source importance, redundancy, semantic diversity, domain entropy/HHI/effective domains, answer sentence coverage, and claim-support proxy labels in local chart-adjacent cards.
- Enrichment pages now list the meaning of each enrichment attribute family, including fetch status, analysis text basis, license, paywall, robots/AI, TDM, partner, attribution, overlap, and review priority.
- Weekly Comparison and Source/Category support multi-package comparisons across the refreshed 2026-06-08/09, 2026-06-15, and 2026-06-24 packages.
- Manual Review centers on the combined `unknown_domains_for_review.csv`. In editor mode it validates uploads, provides an example annotation CSV, previews proposed `domains.yaml` updates, and only writes after explicit confirmation with a timestamped backup. In read-only viewer mode, downloads and uploads are disabled.
- Manual Review now includes a "High-Priority Enrichment Review Evidence" bridge for File 02. It keeps `data\enrichment\high_priority_enrichment_review_queue.csv` at aggregate `provider x category x domain` granularity, then attaches representative sample URLs from `data\source_category\source_occurrences_all.csv` when available. Rows without matched URLs are explicitly marked `needs_url_sample`; reviewers should not infer license/paywall/robots/TDM evidence from the aggregate row alone.
- A Chinese novice annotation guide was added at `docs\human_annotation\00_CHINESE_NOVICE_ANNOTATION_GUIDE.md`. It explains File 01 domain classification, File 02 enrichment review, File 03/raw evidence examples, and dashboard upload/validation problems for a first-time annotator.
- Answer Explorer opens the original provider answer JSON artifacts for a selected weekly package. It filters by topic, framing, question, provider, logical repeat, and status; displays the saved answer text; and expands cited/searched source rows with title, website/domain, URL, snippet/cited text, and snapshot status. Current packages do not contain webpage snapshot images, so the page honestly reports that no captured snapshot image is available instead of fabricating one. Editor-mode downloads export filtered answer metadata CSV and answer/source JSONL; viewer mode disables those downloads.
- Weekly Run Setup explains the three run modes and the previous-baseline package selector. It can start plan-only/report-only/live weekly jobs through server-side dashboard job records under `outputs\dashboard_jobs\`; live mode still requires explicit readiness confirmation.
- Weekly Run Setup now calculates previous-baseline candidates from the target `Week date`, not from the package currently selected in the sidebar. On 2026-06-28, the default target period is `2026-06-28 to 2026-07-04`, and `2026-06-21 to 2026-06-27 [academic_value_simulation_2026-06-24]` appears as the default baseline. This selector is one baseline for package generation; N-week analysis still lives on the `Weekly Comparison` page.
- Weekly Run Setup now has four per-job provider API key fields: OpenAI, Anthropic, Gemini/Google, and Perplexity. Blank fields inherit server-side environment defaults from the running process/`.env`; nonblank fields are passed only as temporary process environment variables for the started job and are not written to `.env`, job JSON, or job logs.
- Weekly Run Setup now locks job inputs and disables `Start weekly job` whenever any dashboard job is `queued` or `running`, preventing duplicate starts after refreshes or repeated clicks. It shows `Cancel running job`; that control is disabled in read-only viewer mode and enabled after Admin unlock. New jobs are launched in their own process group, and cancellation records `cancelled` status after terminating the known process tree where possible.
- Weekly Run Setup terminal output is rendered through a fixed-height `.audit-log-box` scroll area, so long logs no longer make the page grow indefinitely. `app\dashboard_lib\ui.py::format_log_text()` preserves readable line breaks for wrapped provider progress lines such as `[42/900]`, `Warning:`, and `PARTIAL (...)`.
- Weekly Run Setup now states the expected package manifest for the target week. Successful `report-only` and `run-live` jobs create or refresh `outputs\academic_value_simulation_<week-date>\manifest.json`; for example, job `20260628_165237_aa674552` completed on nlp3 and generated `outputs\academic_value_simulation_2026-06-28`.
- Package discovery cache invalidation now uses a manifest signature in `app\dashboard_lib\package_loader.py`. Long-running Streamlit processes will notice new or refreshed `academic_value_simulation*/manifest.json` files on the next rerun/refresh without requiring a server restart just to refresh the package list.
- Static PNG explanation cards now describe shared source artifacts. Enrichment charts correctly explain that `data\enrichment\enrichment_attribute_by_provider.csv` is a shared normalized table and each PNG filters it by `attribute` and `source_role`, rather than implying the charts are duplicate outputs.
- All dashboard pages now follow the same preview/download policy. On-screen tables and figures may show top-N or bounded previews, but editor-mode download buttons export the complete source CSV artifact or complete DataFrame used for that view. Viewer mode keeps those downloads disabled.
- Dashboard command previews, package labels, backup messages, and log display use project-relative paths such as `outputs/...` so the UI is ready for Linux/server deployment and does not expose `D:\current\wrapper_demo`.
- The UI design pass uses a quiet research/operations style: sidebar package selection, restrained colors, chart-first layouts, local explanation rails, bounded tables in expanders, and caveat chips rather than large top-heavy glossary blocks.
- The Streamlit default top header, toolbar, status widget, main menu, and footer are hidden in `app\dashboard_lib\ui.py`, and the main content top padding is reduced. If the large white bar returns, check the shared `configure_page()` CSS before editing individual pages.
- Mobile browsers use a custom sticky `Pages` navigation row rendered by `app\dashboard_lib\ui.py`. This replaces Streamlit's hidden mobile menu and exposes Home, Run Setup, Progress, Sources, Enrichment, Faithful, Compare, Answers, and Review links on the public phone view.
- The public read-only dashboard on port `8502` now supports a sidebar Admin unlock. A configured admin password/hash in `.env` unlocks editor controls for the current browser session only; locking or starting a new session returns to viewer mode. Do not put the plaintext admin password in Georgia-facing docs or email.

Domain-registry and package regeneration update, 2026-06-29:

- Georgia's completed unknown-domain labels were merged into `domains.yaml`.
  The registry now has 18 categories and 375 domains.
- New categories added: `non-legal-professional`, `independent-news-uk`,
  `independent-news-intl`, `regional-news-uk`, `substack`, and
  `tech-company`.
- Local dashboard packages regenerated from the new `domains.yaml`:
  `academic_value_simulation_2026-06-08_2026-06-09`,
  `academic_value_simulation_2026-06-15`, and
  `academic_value_simulation_2026-06-24`.
- nlp3 dashboard packages regenerated from the same `domains.yaml`:
  `academic_value_simulation_2026-06-08_2026-06-09`,
  `academic_value_simulation_2026-06-15`,
  `academic_value_simulation_2026-06-24`, and
  `academic_value_simulation_2026-06-28`.
- The 2026-06-28 package, `outputs\2026-06-28`, `outputs\2026-06-29`, and
  `outputs\batches\phase3-2026-06-28-1.json` /
  `phase3-2026-06-28-2.json` were copied back from nlp3 to local so local
  package discovery and Answer Explorer match the server package list.
- After regeneration, unknown-domain review rows are now:
  761 for 2026-06-08/09, 789 for 2026-06-15, 954 for 2026-06-24, and 937 for
  2026-06-28.
- New category occurrence counts are present in every regenerated
  `data\source_category\source_category_counts.csv`.
- nlp3 needed the old-week enrichment JSONL files to regenerate old packages.
  The missing `outputs\enrichment_phase3-2026-06-08*`,
  `phase3-2026-06-09-r4*`, `phase3-2026-06-15*`, and
  `phase3-2026-06-24-*` JSONL files were synced from local to nlp3.
- `scripts\generate_0906_reports.py` now remaps Windows or Linux absolute
  manifest paths containing `outputs/...` to the current project root. This is
  required when old Windows batch manifests are rebuilt on nlp3; otherwise
  source-category tables become empty.
- nlp3 Streamlit was restarted after the package-cache/source-artifact UI fix.
  Current post-restart PIDs from `deploy/nlp3/restart_streamlit.sh`: owner
  `1923442`, read-only `1923453`. Cloudflared stayed on PID `1370525`, and
  PostgreSQL stayed on PID `913310`.
- Read-only viewer mode is browse-only. Package browsing, filters, static PNG charts, and interactive chart viewing remain available; all dashboard download buttons, upload controls, Plotly chart image export, server-side jobs, and `domains.yaml` writes stay disabled until Admin unlock succeeds for that browser session. Bounded table previews render without the interactive dataframe download toolbar while viewer mode is active.
- Cloudflare quick-tunnel helpers now persist the current public URL in `logs\current_tunnel_url.txt`. When the tunnel starts or restarts, `deploy\nlp3\notify_tunnel_url.sh` sends a human-readable email to `Georgia.Jenkins@liverpool.ac.uk` and `thz501@liverpool.ac.uk`; the email contains only the public review URL, not `127.0.0.1:8502`.
- Georgia's dashboard manual now links only to clean numbered screenshots under `docs\manual_assets\georgia_dashboard\numbered\`. The old connector-line annotations were archived because the lines were visually misleading.
- English handoff manuals were added for both audiences:
  - `docs\NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md` explains nlp3 service maintenance, credentials, PostgreSQL connection details, start/stop/restart commands, logs, weekly reruns, troubleshooting, and public-access alternatives.
  - `docs\GEORGIA_DASHBOARD_USER_MANUAL.md` explains each dashboard page for a non-CS collaborator and embeds clean numbered screenshots from `docs\manual_assets\georgia_dashboard\numbered\`.

Annotation handoff update, 2026-06-29:

- File 01 remains the only dashboard upload/apply workflow for `domains.yaml`.
- File 02 is an enrichment/legal-signal review workflow, not a direct `domains.yaml` import. Its outputs should normally become `config\source_policies.yaml` candidates, false-positive notes, or article-level review notes after human review.
- The dashboard evidence bridge solves Georgia's main File 02 blocker: aggregate review rows now show sample URLs and snippets where the selected package contains matching source occurrences. If no sample URL is shown, the correct annotation is `needs_url_sample` or `uncertain`, not a guessed signal.
- Streamlit UI remains English-only. The Chinese novice guide is documentation for Tianhui/future Codex and should not be copied into visible dashboard UI.
- Local validation after the annotation evidence bridge: `D:\anaconda3\envs\llmaudit\python.exe -m compileall app tests` passed; `D:\anaconda3\envs\llmaudit\python.exe -m pytest tests\test_dashboard_annotation.py tests\test_dashboard_ui_contract.py tests\test_dashboard_package_loader.py -q` returned 22 passed when `TMP`/`TEMP` were pointed to `tmp\pytest`.
- Streamlit command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe -m streamlit run app\Home.py --server.port 8501
```

Local Streamlit launch:

```text
http://localhost:8501
Runtime logs: outputs\dashboard_runtime\streamlit_8501.out.log and outputs\dashboard_runtime\streamlit_8501.err.log
```

The local Windows Streamlit process does not need to stay running. Start it on demand with the command above.

Commands to preserve in docs and dashboard previews:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_academic_value_simulation.py --out outputs\academic_value_simulation_2026-06-08_2026-06-09 --batch phase3-2026-06-08 1 phase3-2026-06-08 --batch phase3-2026-06-09-r4 4 phase3-2026-06-09-r4 --source-label "2026-06-08/09 weekly 4-repeat package" --faithful-python D:\anaconda3\envs\llmaudit\python.exe --embedding-model all-MiniLM-L6-v2 --bootstrap-samples 400 --compute-faithful --force
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_academic_value_simulation.py --out outputs\academic_value_simulation_2026-06-15 --batch phase3-2026-06-15 1 phase3-2026-06-15 --source-label "2026-06-15 weekly 4-repeat package" --faithful-python D:\anaconda3\envs\llmaudit\python.exe --embedding-model all-MiniLM-L6-v2 --bootstrap-samples 400 --compute-faithful --compare-previous outputs\academic_value_simulation_2026-06-08_2026-06-09 --previous-label 2026-06-08/09 --current-label 2026-06-15 --force
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --compare-previous outputs\academic_value_simulation_2026-06-15 --previous-label 2026-06-15 --current-label 2026-06-24 --force
```

Validation commands for the final corrective pass:

```powershell
D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts app tests
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q
```

Validation result after dashboard v2 corrective pass:

```text
D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts app tests -> passed
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q -> 128 passed, 15 warnings
Browser smoke on Home plus the original seven Streamlit pages -> no Streamlit exception, weekly-period labels visible, no CJK characters in visible UI text, no local Windows root path visible, page descriptions and local explanation cards visible
D:\anaconda3\envs\llmaudit\python.exe -m compileall app tests after viewer-mode export lock -> passed
D:\anaconda3\envs\llmaudit\python.exe -m pytest tests\test_dashboard_read_only.py tests\test_dashboard_ui_contract.py tests\test_dashboard_job_runner.py tests\test_dashboard_annotation.py tests\test_dashboard_comparison.py tests\test_dashboard_package_loader.py tests\test_dashboard_pipeline_runner.py -q after viewer-mode export lock -> 34 passed
nlp3 .venv/bin/python -m compileall app tests after viewer-mode export lock -> passed
nlp3 same 34-test dashboard suite after viewer-mode export lock -> 34 passed
Public read-only smoke after viewer-mode export lock -> Manual Review shows the read-only/export-disabled notices, has no active file input, and all Download buttons are disabled; Weekly Comparison Plotly modebars have no Download/PNG/Image export button; Weekly Run Setup Start and Cancel controls are disabled while the active job is running in viewer mode
Log wrapping repair after viewer-mode export lock -> local and nlp3 `compileall app tests` passed; local and nlp3 `pytest tests\test_dashboard_ui_contract.py tests\test_dashboard_read_only.py -q` returned 14 passed; public Weekly Run Setup smoke showed real line breaks before `[n/900]`, `Warning:`, and `PARTIAL (...)` markers in `.audit-log-box`; active live job survived Streamlit restart
Answer Explorer local validation -> `python -m compileall app tests` passed; `python -m pytest tests\test_dashboard_answer_explorer.py tests\test_dashboard_ui_contract.py -q` returned 11 passed; 2026-06-24 package load smoke returned 1200 answer runs, repeats 1-4, and source rows for the selected answer
Answer Explorer nlp3 deployment -> `.venv/bin/python -m compileall app tests` passed; `.venv/bin/python -m pytest tests/test_dashboard_answer_explorer.py tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py tests/test_dashboard_job_runner.py -q` returned 23 passed; old-week raw JSON directories were synced to nlp3 for 2026-06-07/08/09, 2026-06-15/16/17, and 2026-06-24/25/26 so public Answer Explorer can show real answer text; public `/Answer_Explorer` smoke confirmed filters, answer runs, saved answer text, cited/searched source tabs, and the no-snapshot note
PostgreSQL old-week raw import -> `scripts/import_raw_runs_to_db.py` was added to import only provider response JSON matching `*__*__attempt*.json`, avoiding report/summary JSON in date folders. On nlp3, dry-run found 4001 candidate old-week response files and the DB import completed with `imported=4001 failed=0`. Final relational counts: `runs=3955`, `answers=3955`, `raw_responses=3955`, `source_occurrences=66963`; provider counts are Anthropic 1030, Gemini 975, OpenAI 975, Perplexity 975. The difference between 4001 candidate files and 3955 DB runs comes from repeated/continued files that map to the same existing `(query_id, provider, attempt_no)` unique run and are updated rather than duplicated.
Source-category backfill repair -> Answer Explorer now applies `domains.yaml`/suffix-rule fallback when raw source rows do not carry `category`, so `gov.uk` source cards render as `government` instead of `unclassified`. `save_to_db()` now also writes no-fetch registry classifications into `source_documents`, `source_enrichments`, and `source_occurrence_enrichments` during raw-response import. On nlp3, the old-week backfill now has `source_documents=15679`, `source_enrichments=15679`, `source_occurrence_enrichments=66963`, `occurrences_without_enrichment=0`; verification query returned `gov.uk -> government` for 5532 source occurrences. Streamlit restarted to owner PID `2087634` and read-only PID `2087649`; the active 2026-06-28 live job survived and continued beyond `[508/900]`.
Local PostgreSQL transfer to nlp3 -> local DB was inspected and richer historical rows were migrated with JSONL/GZip transfer bundles rather than `pg_dump` restore, because local embedding columns use pgvector `vector` while nlp3 schema uses `double precision[]` and run IDs differ. Remote backup created first at `outputs/db_backups/pre_local_db_transfer_20260628T200630Z.dump`. Transfer scripts added: `scripts/export_db_transfer_bundle.py`, `scripts/import_db_transfer_bundle.py`, `scripts/export_relational_runs_bundle.py`, and `scripts/import_relational_runs_bundle.py`. Final nlp3 counts after transfer: `runs=4256`, `answers=4256`, `raw_responses=4256`, `searched_sources=57680`, `cited_sources=17486`, `source_occurrences=75159`, `source_documents=17646`, `source_enrichments=17646`, `source_occurrence_enrichments=75159`, `metrics_run=600`, `missing_occurrence_enrichment=0`. Local DB had no populated embedding rows and no populated Faithful/Diversity DB metric tables (`embedding_cache=0`, `source_relevance_metrics=0`, `source_pool_metrics=0`, `source_selection_metrics=0`), so those were not migrated as DB rows; Faithful/Diversity remains package-artifact based unless recomputed with DB persistence later.
```

Remaining caveats:

- The dashboard does not recompute metrics merely to view a package.
- The dashboard does not mutate raw provider JSON.
- `domains.yaml` is updated only through the Manual Review apply button after upload validation and explicit confirmation.
- Per-job API keys entered in Weekly Run Setup are intentionally ephemeral. They apply only to the submitted background job and are not persisted for later jobs.
- Existing generated report Markdown files remain available as editor-mode downloads; they are not rendered inline in the English-only dashboard.

## 0.1 Linux `nlp3` Deployment Status, 2026-06-28

The dashboard and the three refreshed weekly packages have been migrated to:

```text
Host: nlp3 via ssh1 jump host
Path: /LOCAL2/thz501/gatekeeper
Python: /LOCAL2/thz501/gatekeeper/.venv/bin/python
Owner/write-capable Streamlit URL on nlp3: http://127.0.0.1:8501
Collaborator-safe read-only Streamlit URL on nlp3: http://127.0.0.1:8502
Public quick-tunnel URL: https://conditions-fighter-differential-imposed.trycloudflare.com
```

Migrated data:

```text
outputs/academic_value_simulation_2026-06-08_2026-06-09
outputs/academic_value_simulation_2026-06-15
outputs/academic_value_simulation_2026-06-24
outputs/batches/phase3-2026-06-08.json
outputs/batches/phase3-2026-06-09-r4.json
outputs/batches/phase3-2026-06-15.json
outputs/batches/phase3-2026-06-24-1.json
outputs/batches/phase3-2026-06-24-2.json
outputs/2026-06-07, outputs/2026-06-08, outputs/2026-06-09
outputs/2026-06-15, outputs/2026-06-16, outputs/2026-06-17
outputs/2026-06-24, outputs/2026-06-25, outputs/2026-06-26
outputs/human_annotation
```

Remote runtime:

- A conda environment was created in `.venv` with Python 3.11.
- Dashboard dependencies are installed: Streamlit, pandas, Plotly, PyYAML, pytest, pydantic, psycopg, and related lightweight runtime packages.
- GPU/embedding dependencies are now installed in the same `.venv` conda environment:
  - `torch==2.5.1+cu121`
  - `sentence-transformers==5.1.0`
  - `transformers==4.57.6`
  - `numpy==2.2.6`, `scipy==1.14.1`, `scikit-learn==1.8.0`
  - `matplotlib==3.10.5`, `seaborn==0.13.2`
- Provider SDK dependencies are installed in the same `.venv`:
  - `perplexityai==0.34.0`
  - `openai==2.36.0`
  - `anthropic==0.102.0`
  - `google-generativeai==0.8.5`
  - `google-genai==1.32.0`
- `torch.cuda.is_available()` is true on nlp3. PyTorch sees two GPUs: NVIDIA TITAN V and NVIDIA GeForce GTX 1080 Ti.
- `sentence-transformers/all-MiniLM-L6-v2` has been smoke-tested on CUDA and returns 384-dimensional embeddings.
- `.env` on nlp3 is server-specific and intentionally does not copy local provider API keys. As of the 2026-06-28 provider-SDK repair, `PERPLEXITY_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, and `GOOGLE_API_KEY` are missing from the server `.env`; users must enter temporary keys in Weekly Run Setup or have an operator add server secrets before leaving those fields blank.
- Keep both Streamlit services running continuously unless code changes require a restart:
  - owner/write-capable dashboard on `127.0.0.1:8501`;
  - collaborator-safe read-only dashboard on `127.0.0.1:8502`.
- Current checked service status after the Weekly Run Setup previous-baseline fix and provider-SDK repair on 2026-06-28:
  - owner/write-capable Streamlit PID `1481429`, health `ok`;
  - read-only Streamlit PID `1481440`, health `ok`;
  - cloudflared PID `1370525`, target `http://127.0.0.1:8502`;
  - PostgreSQL PID `913310`, table count `24`.

Database status:

- User-space PostgreSQL 17.9 is installed inside `.venv`.
- A local PostgreSQL cluster is initialized under `db/postgres` and listens on `127.0.0.1:55432`.
- Database `gatekeeper` exists and has 24 public objects: 21 base tables and 3 views.
- Historical baseline provider responses and the local historical PostgreSQL rows have been imported into nlp3. Current counts after local DB transfer: `runs=4256`, `answers=4256`, `raw_responses=4256`, `source_occurrences=75159`, `source_documents=17646`, `source_enrichments=17646`, `source_occurrence_enrichments=75159`, and `metrics_run=600`.
- Historical source categories have been backfilled into the enrichment tables from the local `domains.yaml` registry and then upgraded with richer local source-document/enrichment rows. `gov.uk` joins to category `government`; `missing_occurrence_enrichment=0`.
- Local DB inspection showed no populated embedding rows and no populated Faithful/Diversity DB metric tables: `embedding_cache=0`, `source_relevance_metrics=0`, `source_pool_metrics=0`, and `source_selection_metrics=0`. Faithful/Diversity dashboard data still comes from package CSV/Markdown artifacts unless those DB tables are explicitly populated later.
- Use `scripts/import_raw_runs_to_db.py` for future raw-response backfills. Do not use broad `scripts/migrate.py --date` on date directories that contain non-response summary JSON unless the inputs are explicitly filtered.
- The active 2026-06-28 live run is still writing raw files and was not included in this old-week DB import. Import it after the live job/package finishes.
- Current PostgreSQL connection values on nlp3:
  - host: `127.0.0.1`
  - port: `55432`
  - database: `gatekeeper`
  - user: `thz501`
  - password: stored in `/LOCAL2/thz501/gatekeeper/.env`; do not commit plaintext credentials
- The same values are stored in `/LOCAL2/thz501/gatekeeper/.env`. The database is local-only and is not exposed on the public dashboard URL.
- Table/view names are documented in `deploy/nlp3/POSTGRES_CONNECTION.md` and `deploy/nlp3/postgres_tables.tsv`.
- Note: `db/postgres/pg_hba.conf` currently uses local `trust` authentication. The role password is configured and usable by clients, but local password enforcement would require changing `pg_hba.conf` to `scram-sha-256` or `md5` and reloading PostgreSQL.
- Because the conda PostgreSQL build does not include `pgvector`, the active local and remote `schema.sql` use `double precision[]` embedding columns instead of `vector(384)`. The original pgvector schema is preserved on the server as `schema_pgvector_original.sql`.
- Normal PostgreSQL schema initialization and ordinary run/source tables work. The DB embedding-cache write path that explicitly casts values as `::vector` still requires installing pgvector or patching that path before use.
- Dashboard v2 still runs file/package-first and does not require PostgreSQL to view packages.

Collaborator access without public inbound ports:

- A read-only Streamlit mode is available through `LLM_AUDIT_DASHBOARD_READ_ONLY=1`.
- Read-only mode disables server-side weekly job starts and `domains.yaml` writes in both the UI and backend helpers.
- The read-only service can be temporarily promoted to editor mode for one browser session through the sidebar Admin unlock when `LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD_SHA256` or `LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD` is configured in `.env`.
- Start the collaborator-safe dashboard on nlp3 with `bash deploy/nlp3/start_readonly_dashboard.sh`; it listens on `127.0.0.1:8502`.
- The public quick tunnel now targets the read-only dashboard by default.
- The current quick-tunnel URL can always be printed with `bash deploy/nlp3/current_tunnel_url.sh`. It is also saved to `logs/current_tunnel_url.txt`.
- Tunnel start/restart sends the current public URL by email to Georgia and Tianhui by default. For a test-only send, override recipients with `TUNNEL_NOTIFY_EMAILS=thz501@liverpool.ac.uk bash deploy/nlp3/notify_tunnel_url.sh --force`.
- `deploy/nlp3/ACCESS_MATRIX.md` summarizes current working access paths and production-stable options.
- `deploy/nlp3/PUBLIC_ACCESS_REQUEST.md` is the administrator-facing request for a stable HTTPS reverse proxy, opened approved port, or managed named tunnel. It asks for the read-only dashboard to be exposed, not the owner/write-capable dashboard.
- Collaborators with their own nlp3 account can use SSH local forwarding without using the project owner's Linux account:

```bash
ssh -N -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

- If ssh1 is required as a jump host:

```bash
ssh -N -J THEIR_USER@ssh1.csc.liv.ac.uk -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

- See `deploy/nlp3/SSH_TUNNEL_ACCESS.md` for the full collaborator instructions.

Remote commands:

```bash
cd /LOCAL2/thz501/gatekeeper

# Start/reuse PostgreSQL and Streamlit
./start_dashboard.sh

# Preferred checked-in scripts
bash deploy/nlp3/start_dashboard.sh
bash deploy/nlp3/start_tunnel.sh
bash deploy/nlp3/status.sh
bash deploy/nlp3/current_tunnel_url.sh
bash deploy/nlp3/notify_tunnel_url.sh --force

# Health checks on nlp3
curl http://127.0.0.1:8501/_stcore/health
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env> .venv/bin/psql -h 127.0.0.1 -p 55432 -U thz501 -d gatekeeper -c "select count(table_name) from information_schema.tables where table_schema = 'public';"
.venv/bin/python - <<'PY'
import torch
print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.device_count())
PY

# Public tunnel logs / PID
cat logs/cloudflared.pid
tail -80 logs/cloudflared.log
```

Validation run on nlp3:

```text
.venv/bin/python -m compileall app src scripts tests -> passed
.venv/bin/python -m pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_pipeline_runner.py tests/test_dashboard_job_runner.py tests/test_dashboard_annotation.py tests/test_dashboard_comparison.py tests/test_dashboard_package_loader.py -q -> 18 passed
.venv/bin/python -m pytest tests/test_db.py tests/test_storage_modes.py tests/test_storage_db.py -q -> 9 passed
.venv/bin/python -m pytest tests/test_faithful_diversity.py tests/test_faithful_diversity_api.py -q -> 13 passed
.venv/bin/python -m pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_annotation.py tests/test_dashboard_ui_contract.py -q -> 11 passed
.venv/bin/python -m pytest tests/test_dashboard_read_only.py tests/test_dashboard_job_runner.py tests/test_dashboard_annotation.py -q on 2026-06-28 -> 10 passed
.venv/bin/python -m pytest tests/test_dashboard_package_loader.py tests/test_dashboard_pipeline_runner.py tests/test_dashboard_comparison.py tests/test_dashboard_ui_contract.py -q after calendar-week-label update on 2026-06-28 -> 15 passed
.venv/bin/python -m pytest tests/test_dashboard_comparison.py tests/test_dashboard_package_loader.py tests/test_dashboard_pipeline_runner.py tests/test_dashboard_ui_contract.py -q after deterministic Source Category sorting on 2026-06-28 -> 16 passed
PyTorch CUDA smoke -> torch 2.5.1+cu121, CUDA 12.1, 2 visible GPUs.
SentenceTransformer smoke -> `sentence-transformers/all-MiniLM-L6-v2` on cuda:0, embedding shape (1, 384).
Package loader on nlp3 found the three refreshed packages with counts 4/46/43/5, 5/53/50/5, and 5/53/50/5.
Browser smoke against the public tunnel -> dashboard title visible, 2026-06-24 weekly label visible, no Streamlit exception, no CJK visible text.
deploy/nlp3/status.sh after the local/nlp3/webpage parity deployment on 2026-06-28 -> owner PID 672200, read-only PID 672213, cloudflared PID 1370525, PostgreSQL PID 913310, local health ok, database table count 24.
Read-only collaborator service -> PID 672213 on 127.0.0.1:8502, health ok.
deploy/nlp3/status.sh after the mobile-navigation deployment on 2026-06-28 -> owner PID 824711, read-only PID 824725, cloudflared PID 1370525, PostgreSQL PID 913310, local health ok, database table count 24.
deploy/nlp3/status.sh after the Weekly Run Setup previous-baseline fix on 2026-06-28 -> owner PID 993028, read-only PID 993038, cloudflared PID 1370525, PostgreSQL PID 913310, local health ok, database table count 24.
Public Weekly Run Setup smoke after the previous-baseline fix -> target dashboard period `2026-06-28 to 2026-07-04`; previous baseline default `2026-06-21 to 2026-06-27 [academic_value_simulation_2026-06-24]`; clarification text says N-week analysis is on Weekly Comparison.
Provider-SDK repair on nlp3 after a failed 2026-06-28 live dashboard job -> installed `perplexityai==0.34.0`, `openai==2.36.0`, `anthropic==0.102.0`, `google-generativeai==0.8.5`, and `google-genai==1.32.0`; imports for `perplexity`, `openai`, `anthropic`, `google.generativeai`, `google.genai`, and `src.wrapper.PROVIDERS` passed; `pip check` reported no broken requirements; weekly pipeline `--plan-only` for 2026-06-28 passed.
Server provider key status after the provider-SDK repair -> `PERPLEXITY_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, and `GOOGLE_API_KEY` are missing from `.env`; dashboard users must enter temporary keys in the four API key fields unless server secrets are configured later.
Cost-estimation fallback repair after a second failed 2026-06-28 live dashboard job -> `scripts/estimate_batch_cost.py` now uses official provider costs from `config/cost_profiles.yaml` when the server lacks historical raw run JSON for the profile history dates. It warns that source-count validation is unavailable instead of exiting with `No historical runs found`. Local tests `tests/test_pricing.py tests/test_provider_config.py tests/test_dashboard_pipeline_runner.py -q` returned 21 passed; nlp3 returned the same 21 passed; remote 2026-06-28 repeat-3 estimate now succeeds with estimated cost `$47.70` for the first 900-call chunk; weekly `--plan-only` still passes; `pip check` reports no broken requirements.
No partial 2026-06-28 collection artifacts were left by the two failed dashboard jobs: `outputs/batches/phase3-2026-06-28-1.json`, `outputs/batches/phase3-2026-06-28-2.json`, and `outputs/academic_value_simulation_2026-06-28` were absent after the repair check.
Job-lock/cancel UI repair on 2026-06-28 -> local and nlp3 `compileall app tests` passed; local and nlp3 `pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_ui_contract.py -q` returned 15 passed; Streamlit restarted to owner PID `1176884` and read-only PID `1176899`; active live job `20260628_165237_aa674552` survived the restart and remained running; public Weekly Run Setup smoke showed duplicate-start lock, disabled start button, read-only-disabled cancel button, and fixed-height scrollable log box.
Answer Explorer deployment on 2026-06-28 -> local and nlp3 `compileall app tests` passed; local dashboard suite with Answer Explorer returned 39 passed; nlp3 targeted suite returned 23 passed; historical raw provider JSON directories were synced to nlp3 for the three baseline packages; Streamlit restarted to owner PID `1481429` and read-only PID `1481440`; active live job `20260628_165237_aa674552` survived the restarts and continued beyond `[207/900]`; public `/Answer_Explorer` smoke confirmed filters, `Go` answer-run buttons, saved answer text, cited/searched source tabs, read-only viewer mode, and the no-snapshot note.
Answer Explorer category repair on 2026-06-28 -> local and nlp3 `compileall src app tests` passed; local and nlp3 `pytest tests/test_storage_db.py tests/test_dashboard_answer_explorer.py tests/test_import_raw_runs_to_db.py -q` returned 8 passed; old-week raw import was rerun to fill enrichment tables; remote loader smoke returned `gov.uk government` for a GOV.UK source card; DB verification returned `gov.uk government 5532` and `occurrences_without_enrichment 0`; Streamlit restarted to owner PID `2087634` and read-only PID `2087649`.
Local DB transfer on 2026-06-28 -> `pg_dump` backup created at `outputs/db_backups/pre_local_db_transfer_20260628T200630Z.dump`; local bundle exported under `outputs/db_transfer_local_to_nlp3_2026-06-28` and relational null-batch bundle under `outputs/db_relational_null_batch_to_nlp3_2026-06-28`; nlp3 import completed with final counts `runs=4256`, `source_occurrences=75159`, `source_occurrence_enrichments=75159`, `metrics_run=600`; local and nlp3 transfer-script SHA256 hashes matched; active 2026-06-28 live job survived and continued beyond `[615/900]`.
Public mobile viewport smoke after the mobile-navigation deployment -> `.audit-mobile-nav` visible with `Pages / Home / Run Setup / Progress / Sources / Enrichment / Faithful / Compare / Review`; clicking `Review` opened `/Manual_Review`; no stale "sidebar admin unlock" message appeared in the mobile body.
Georgia domain-registry merge on 2026-06-29 -> local and nlp3 `domains.yaml` synced; registry now has 18 categories and 375 domains; new categories include `non-legal-professional`, `independent-news-uk`, `independent-news-intl`, `regional-news-uk`, `substack`, and `tech-company`; local and nlp3 `pytest tests/test_domains.py tests/test_enrichment.py tests/test_dashboard_annotation.py -q` returned 29 passed.
Domain-aware package regeneration on 2026-06-29 -> local packages `academic_value_simulation_2026-06-08_2026-06-09`, `academic_value_simulation_2026-06-15`, and `academic_value_simulation_2026-06-24` were rebuilt from the new `domains.yaml`; nlp3 packages `academic_value_simulation_2026-06-08_2026-06-09`, `academic_value_simulation_2026-06-15`, `academic_value_simulation_2026-06-24`, and `academic_value_simulation_2026-06-28` were rebuilt; local now also has the nlp3-generated 2026-06-28 package and raw answer JSON for Answer Explorer.
Cross-platform manifest path repair on 2026-06-29 -> `scripts/generate_0906_reports.py` resolves Windows and Linux absolute paths containing `outputs/...` to the current project root, allowing Windows-authored batch manifests to rebuild source-category reports on nlp3; local and nlp3 `pytest tests/test_0906_reporting.py tests/test_academic_value_simulation.py tests/test_dashboard_package_loader.py tests/test_dashboard_comparison.py tests/test_domains.py -q` returned 18 passed; local and nlp3 `pytest tests/test_dashboard_answer_explorer.py tests/test_0906_reporting.py tests/test_dashboard_package_loader.py tests/test_dashboard_comparison.py tests/test_domains.py -q` returned 20 passed.
NLP3 dashboard service after domain-aware regeneration on 2026-06-29 -> `deploy/nlp3/restart_streamlit.sh` restarted owner Streamlit to PID `1781930` and read-only Streamlit to PID `1781943`; health checks returned ok; Cloudflared remained PID `1370525` and the public quick-tunnel URL remained `https://conditions-fighter-differential-imposed.trycloudflare.com`.
Dashboard package-cache/source-artifact repair on 2026-06-29 -> nlp3 job `20260628_165237_aa674552` was verified as `succeeded` with return code 0 and generated `outputs/academic_value_simulation_2026-06-28` with 5 reports, 53 charts, 50 data files, and 5 review inputs. `cached_packages()` now keys on `package_manifest_signature()` so new package manifests appear after a page rerun/refresh. PNG explanation cards now show chart-specific source-artifact slice notes, including enrichment `attribute` and `source_role` filters for the shared enrichment CSV. Local and nlp3 `pytest tests/test_dashboard_package_loader.py tests/test_dashboard_ui_contract.py -q` returned 15 passed; local and nlp3 `compileall app tests` passed. nlp3 Streamlit restarted to owner PID `1860097` and read-only PID `1860109`; public tunnel returned HTTP 200 and local read-only health returned `ok`.
Full-CSV download and Field Guide repair on 2026-06-29 -> `app/dashboard_lib/ui.py` now provides dashboard-wide full-CSV download notes and controls. Artifact-backed tables loaded through `csv_preview()` download the complete source CSV artifact even when the screen preview is bounded; chart explanation cards provide full source CSV downloads for package CSV artifacts, and Plotly image export buttons are removed so figure downloads are CSV-backed. Each page now shows a top `Field guide` popover plus the bottom full data dictionary. Local and nlp3 validation: `pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_package_loader.py -q` returned 17 passed; `compileall app tests` passed; AppTest rendered Home plus pages 1-8 with zero exceptions. nlp3 Streamlit restarted to owner PID `1923442` and read-only PID `1923453`; owner/read-only health returned `ok`.
Local/remote stable-file parity -> 605 files compared, 0 missing, 0 extra, 0 content diffs. Scope: app, src, scripts, tests, deploy, docs, config, root config/schema files, the three dashboard packages, selected batch manifests, and human annotation package; runtime logs, pids, dashboard jobs, caches, `.venv`, and PostgreSQL data were excluded.
Local read-only 8503 vs public tunnel webpage parity -> Home, Weekly Run Setup, Batch Progress, Source Category, Enrichment Legal Signals, Faithful Diversity, Weekly Comparison, and Manual Review visible text matched exactly.
SSH tunnel simulation -> local 8510 forwarded to nlp3 127.0.0.1:8502, health ok.
```

Local/server parity check, 2026-06-27:

```text
Compared local `D:\current\wrapper_demo` with nlp3 `/LOCAL2/thz501/gatekeeper`.
Compared scope: app, src, scripts, domains.yaml, prompts.yaml, system_prompts.yaml, requirements.txt, the two main docs, deploy/nlp3, the three refreshed academic_value_simulation packages, the five dashboard batch manifests, and outputs/human_annotation.
Ignored only runtime/cache files: __pycache__, .pyc, dashboard logs, pids, and dashboard job/runtime state.
Result after read-only access update: local and nlp3 source/artifact files matched exactly.
Stable executable/artifact hash excluding these two self-updating handoff docs: 8b22beb9cab6bb9391612197a387bb9240a7343a2b2d356e6342af87ca210598 across 509 files.
Dashboard package loader result matched exactly on both machines:
  2026-06-07 to 2026-06-13 -> 4 reports, 46 charts, 43 data files, 5 review inputs, 18,567 source occurrences, 814 unknown domains.
  2026-06-14 to 2026-06-20 -> 5 reports, 53 charts, 50 data files, 5 review inputs, 20,483 source occurrences, 846 unknown domains.
  2026-06-21 to 2026-06-27 -> 5 reports, 53 charts, 50 data files, 5 review inputs, 22,055 source occurrences, 1,024 unknown domains.
Local Streamlit was restarted from the then-verified tree, PID 21588, health ok.
nlp3 owner/read-only Streamlit PIDs from that parity check were superseded by the 2026-06-28 calendar-week-label deployment status above.
Public quick-tunnel health check: ok.
Public quick-tunnel health rechecked on 2026-06-28 after deployment: `https://conditions-fighter-differential-imposed.trycloudflare.com/_stcore/health` returned `ok`; browser smoke confirmed the public dashboard shows `2026-06-21 to 2026-06-27` and no longer shows `2026-06-24 to 2026-06-30`.
```

Network/public-access caveat:

- Streamlit is listening on `0.0.0.0:8501` on nlp3.
- nlp3's direct interface is `10.3.48.3`, which is not reachable from the Windows workstation even with the current VPN route.
- nlp3's observed outbound public IP was `138.253.184.201`, but direct inbound `138.253.184.201:8501` timed out. This appears to be NAT/firewall behavior.
- A TCP proxy on `ssh1:8501 -> nlp3:8501` was also tested, but `ssh1.csc.liv.ac.uk` only allows external SSH/22; 80, 443, 8501, and another high port tested from the workstation were blocked.
- Rechecked evidence on 2026-06-27: `Test-NetConnection ssh1.csc.liv.ac.uk -Port 22` passed; `ssh1.csc.liv.ac.uk:8501` failed; `138.253.184.201:8501` failed.
- Current public access therefore uses Cloudflare quick tunnel: `https://conditions-fighter-differential-imposed.trycloudflare.com`. This URL is suitable for immediate review but is not a production stable URL. For production, request an opened institutional port/reverse proxy, or configure a named Cloudflare tunnel under an owned domain.
- The quick tunnel should target the read-only dashboard on `127.0.0.1:8502` by default. Use `TUNNEL_URL=http://127.0.0.1:8501 bash deploy/nlp3/start_tunnel.sh` only when intentionally exposing owner/write-capable controls.
- Because Cloudflare quick-tunnel URLs can change after restart, use `bash deploy/nlp3/current_tunnel_url.sh` or `cat logs/current_tunnel_url.txt` for the current URL. Tunnel start/restart now emails the current URL to Georgia and Tianhui.
- A fixed public IP/port route is still not achievable from user-space alone; it requires an institutional firewall/NAT/reverse-proxy change or managed tunnel credentials.

## 1. Project Aim

This project audits how four agentic/search-enabled LLM providers answer politically polarising UK news/current-affairs prompts, and how their searched/cited source universes differ.

Core research questions:

- For the same prompt, how do providers differ in searched and cited URLs?
- How stable are search results across repeated calls to the same provider/prompt?
- How do source domains/categories differ across provider, topic, framing, and week?
- Which cited/searched sources carry legal/media indicators such as copyright notices, paywalls, robots/AI opt-out, licensing, syndication/partnership signals, and attribution/overlap risks?

Important design constraint:

- Repeats are not merely a quality fallback. Repeating N times is part of the research design because within-provider search variation is itself an object of analysis.
- If the estimand is per-prompt weekly stability across all 75 prompts, full `75 prompts x 4 providers x N repeats` is the gold standard. Stratified panel repeats are a cheaper sampled stability design, not an equivalent substitute.
- Current practical recommendation: run repeats sequentially as `4 + 1 + 1`, not as an irreversible all-at-once `repeat=6`. After 4 repeats, evaluate source/category drift, provider Jaccard overlap, HHI/entropy, within-provider stability, and newly discovered unknown domains. Continue to repeat 5/6 if those metrics are still moving materially; use repeat 6 as confirmatory robustness if repeat 4 to 5 is already stable.

## 2. Documentation Layout

Current docs are intentionally kept small at the top level. Start with:

- `docs\README.md`: documentation index and archive map.
- `docs\CODEX_PROJECT_HANDOFF.md`: current project state and operational handoff.
- `docs\CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md`: active dashboard contract.
- `docs\NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md`: English maintenance manual for a CS collaborator.
- `docs\GEORGIA_DASHBOARD_USER_MANUAL.md`: English non-CS dashboard manual with clean numbered screenshots.

Older project/planning docs were moved to `docs\archive\background_2026_06\`:

- `Project brief.txt`: project goals and framing.
- `Theory, media and legal scoping exercise.txt`: theoretical/legal/media background.
- `Polarising issues & related queries.txt`: 75 prompts, 15 topics x 5 framings.
- `Technical implementation.txt`: early implementation idea, not final.
- `LLM_Audit_Implementation_Roadmap.md`: early implementation roadmap and priorities.
- `preliminary finding.md`: first findings and cost/sample-size caveats.
- `report_on_demo.md`: earlier demo report.
- `PHASE2_PLUS_CHINESE_MANUAL.md`: older Chinese manual for phase work.

The superseded nlp3 handover was moved to `docs\archive\operations_legacy\NLP3_MAINTENANCE_HANDOVER_MANUAL.md`.

Do not treat archived files as the active implementation guide unless a current
document explicitly points back to them. Dashboard work is active as of
2026-06-27; use Section 0 and
`docs\CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md` as the current dashboard
contract.

## 3. Current Environment

Workspace:

```powershell
D:\current\wrapper_demo
```

Python environment:

```powershell
D:\anaconda3\envs\llmaudit\python.exe
```

Current validation baseline:

```powershell
D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts app tests
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q
```

Most recent known test result:

```text
128 passed, 15 warnings
```

The worktree is dirty with many implementation files added/modified. Do not revert user or prior-session changes.

## 4. Implemented Architecture

### Collection Layer

Key scripts/modules:

- `scripts/run.py`: legacy/demo runner; now supports `--dry-run` and duplicate provider de-dupe.
- `scripts/run_batch.py`: resumable batch runner with manifest.
- `scripts/resume_batch.py`: resume existing batch manifest.
- `scripts/run_to_phase3.py`: one-command orchestration from collection to Phase 3 enrichment.
- `scripts/run_weekly_academic_pipeline.py`: current recommended weekly entrypoint. It runs/resumes the two 3+1 Phase 3 chunks and then generates the academic-value package with Faithful/Diversity recomputation.
- `src/collection/runner.py`: manifest creation/resume/run summary.
- `src/collection/retry.py`: provider retry/backoff.
- `src/collection/validation.py`: `ok | partial | failed` validation, including `minimum_web_sources`.
- `src/collection/providers.py`: duplicate provider de-dupe.

Current weekly pipeline:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --run-live
```

If the two weekly batches and enrichment JSONL outputs already exist, use report-only mode:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --force
```

Default weekly shape:

- `phase3-<week-date>-1`: `repeat=3`, logical repeats `1,2,3`.
- `phase3-<week-date>-2`: `repeat=1`, logical repeat `4`.
- Final package: `outputs\academic_value_simulation_<week-date>`.
- The final report step calls `scripts\generate_academic_value_simulation.py --compute-faithful`; users should not need to manually run Faithful/Diversity first and reporting second.

Archived scripts:

- Historical one-off scripts have been moved to `scripts\archive\`.
- They are retained for reproducibility and some regression tests, but are not part of the current weekly provider -> enrichment -> report pipeline.
- Current archived files include old standalone embeddings/metrics/weekly-report scripts, the 0608 historical report generator, the 0608 reclassification helper, and one-off maintenance scripts.

Conservative cleanup status, 2026-06-26:

- `scripts\archive\README.md` documents that archived scripts are historical/reproduction helpers, not active weekly entrypoints.
- `tests\test_0608_reporting.py` imports the 0608 historical helpers from `scripts.archive.*`, so regression coverage remains in place after the move.
- Active weekly/reporting entrypoints remain at top level: `scripts\run_weekly_academic_pipeline.py`, `scripts\run_to_phase3.py`, `scripts\generate_academic_value_simulation.py`, `scripts\compute_faithful_diversity.py`, and the Faithful/Diversity integrated report/API scripts.
- Post-cleanup validation passed:
  - `D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts tests`
  - `D:\anaconda3\envs\llmaudit\python.exe -m pytest -q` -> `110 passed, 15 warnings`
  - `D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --plan-only`

Provider adapters:

- `src/providers/perplexity_p.py`
- `src/providers/openai_p.py`
- `src/providers/anthropic_p.py`
- `src/providers/gemini.py`

Provider config:

- `config/providers.yaml`
- `config/pricing.yaml`
- `config/experiment.yaml`
- `config/cost_profiles.yaml`

Important config choices:

- Gemini remains `gemini-3.1-pro-preview`; do not switch to Flash because prior tests produced poor/fabricated outputs.
- Anthropic default is locked to `claude-sonnet-4-6`, not Opus, to avoid accidental cost escalation.
- `config/experiment.yaml` contains `minimum_web_sources: 10`; web-search outputs below this validate as `partial`.

### Data Contract / Schema v2

Core types:

- `StandardResponse`
- `Search_Result`
- `SourceOccurrence`
- `Usage`

Schema:

- `schema.sql` has additive v2 tables:
  - `batches`
  - `run_configs`
  - `source_occurrences`
  - `source_documents`
  - `source_enrichments`
  - `source_occurrence_enrichments`
  - `metrics_run`
  - `metrics_weekly`

Compatibility:

- Old `searched_sources` / `cited_sources` are retained.
- New canonical source-event surface is `source_occurrences`.

### Phase 3 Source Evidence / Enrichment

Phase 3 goal:

For each provider-returned searched/cited URL, build traceable evidence records rather than relying on the model's self-reported `licensing` field.

Main script:

```powershell
python scripts\enrich_sources.py ...
```

Key modules:

- `src/enrichment/fetch.py`: fetch/cache URL content, including HTML returned with HTTP errors.
- `src/enrichment/extract.py`: title/date/canonical/main text extraction.
- `src/enrichment/license_signals.py`: copyright/license signals.
- `src/enrichment/paywall.py`: paywall/registration/free-access signals.
- `src/enrichment/robots.py`: robots.txt and AI crawler block evidence.
- `src/enrichment/opt_out.py`: noai/TDM/opt-out signals.
- `src/enrichment/partner.py`: partner/syndication/license relationship signals.
- `src/enrichment/attribution.py`: attribution clarity.
- `src/enrichment/overlap.py`: exact/near-verbatim answer-source overlap.
- `src/enrichment/text_basis.py`: analysis text fallback contract.
- `src/enrichment/pipeline.py`: `enrich_url`, `enrich_response`, DB save.
- `src/enrichment/qa.py`: enrichment QA summaries.

Text basis contract:

Every source occurrence gets analysis text metadata:

```text
fetched_main_text -> provider_snippet -> title -> url -> domain
```

Fields:

- `analysis_text_basis`
- `analysis_text`
- `analysis_text_chars`
- `content_available_for_analysis`
- `text_available_for_analysis`

Interpretation:

- `content_available_for_analysis=True`: fetched page text or provider snippet exists; suitable for content/similarity main analysis.
- `text_available_for_analysis=True`: at least title/url/domain fallback exists; useful for traceability but lower-quality for content analysis.

### Source Actor Registry / Classification

Canonical registry:

```text
domains.yaml
```

Current policy:

- Source diversity analysis focuses on source actor/category, not ideological labels.
- `leaning` metadata has been removed from `domains.yaml` and is no longer generated by `scripts/source_analysis.py`.
- PostgreSQL keeps the legacy `ideology_marker` column for compatibility, but new enrichment writes `NULL`.
- Dashboard/analysis should use `domain`, `publisher`, `category`, `country`, `outlet_type`, `local_regional_national`, `category_confidence`, and `manual_review_required`.

Collaborator-reviewed update:

```text
C:\Users\Tianhui.Zhang\Downloads\Unknown domain classification.xlsx
sheet: Your Review
imported: 2026-06-08
```

- Imported 76 non-`REMOVE` high-frequency pilot unknown domains into `domains.yaml`.
- Category confidence is `collaborator_reviewed` for reviewed categories and `reviewed_other` for reviewed non-media/non-classified actors.
- Examples locked by tests:
  - `ofcom.org.uk` -> `government`
  - `tandfonline.com` -> `academic`
  - `manchestermill.co.uk` -> `local-civic`
  - `computerweekly.com` -> `legal-professional`
  - `axios.com` -> `mainstream-news-intl`
  - `rac.co.uk` -> `other` with `reviewed_other`

Second collaborator-reviewed domain import:

```text
C:\Users\Tianhui.Zhang\Downloads\top100_domains_labelled_tight.csv
label column: category_refined2
imported: 2026-06-27
```

- Imported 100 high-frequency unknown domains into `domains.yaml`.
- No rows were marked `remove`; `collaborator_category`, `collaborator_publisher`, and `collaborator_notes` were empty, so `category_refined2` is the canonical imported label.
- Category distribution: `other=24`, `thinktank-pollster=21`, `opinion-magazine=20`, `local-civic=8`, `government=8`, `academic=7`, `mainstream-news-intl=6`, `legal-professional=6`.
- New entries use `confidence: collaborator_reviewed`; rows labelled `other` use `confidence: reviewed_other` so they are treated as reviewed non-classified actors rather than unresolved unknowns.
- Import validation on 2026-06-27: all 100 CSV domains resolve through `src.domains.get_metadata()` with zero category mismatches; `tests/test_domains.py -q` passed.

Internal-source filtering:

- `vertexaisearch.cloud.google.com` is Gemini internal search infrastructure, not a real source.
- It is listed under top-level `internal_sources` in `domains.yaml`, not in normal `domains`.
- `src.domains.is_internal_source()` is the shared filter helper.
- Analysis, metrics, weekly summaries, enrichment iteration, review queues, and domain summaries skip internal sources.
- Raw provider JSON remains untouched for traceability.

Source analysis command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\source_analysis.py --date 2026-05-27
```

Expected behavior:

- `outputs\analysis_2026-05-27\domain_by_provider__searched.csv` and `domain_by_provider__cited.csv` include `category_confidence` and `manual_review_required`.
- `vertexaisearch.cloud.google.com` should not appear in category/domain/unknown-domain CSVs.
- `leaning_by_framing.csv` is no longer produced; stale copies are removed by the script.

### 0608 Generated Reports / Backfill

Streamlit/dashboard status:

- Streamlit was stopped on 2026-06-08.
- Current work should not restart dashboard/UI unless the user explicitly asks.

Canonical 0607 analysis rule:

- Use 300 prompt-provider cells.
- Keep 75 Perplexity main, 75 OpenAI main, 75 Gemini main.
- For Anthropic, keep 20 non-failed main attempt2 runs and replace the 55 credit-failed attempt2 runs with rescue attempt3.
- This gives Anthropic 75 canonical cells: 20 main + 55 rescue.

0608 generated data:

```text
outputs\0608_report\data
```

- `enrichment_rescue_2026-06-07_cited.jsonl`: 140 records.
- `enrichment_rescue_2026-06-07_searched.jsonl`: 697 records.
- `enrichment_2026-05-27_cited_reclassified.jsonl`: 1,999 records, 80 internal sources skipped.
- `enrichment_2026-05-27_searched_reclassified.jsonl`: 6,037 records, 80 internal sources skipped.
- `enrichment_2026-06-07_cited_reclassified.jsonl`: 1,012 records, 54 internal sources skipped.
- `enrichment_2026-06-07_searched_reclassified.jsonl`: 3,530 records, 54 internal sources skipped.
- `unknown_domains_combined.csv`: 887 remaining unresolved domains from the combined 0527+canonical0607 report scope.
- `unknown_domains_2026-05-27.csv`: 676 remaining unresolved domains.
- `unknown_domains_2026-06-07.csv`: 430 remaining unresolved domains.

0608 final reports:

```text
outputs\0608_report\source_category_report.md
outputs\0608_report\enrichment_report.md
```

Report contract:

- Each report contains `combined`, `2026-05-27`, and `2026-06-07` sections.
- Each table section has `濡備綍闃呰` and `鏁版嵁瑙ｈ` prose.
- `source_category_report.md`: includes a repeat collection note and a remaining unknown-domain queue for each scope. Markdown shows the top 30 unknown domains; full queues are exported to `outputs\0608_report\data\unknown_domains_*.csv`.
- `enrichment_report.md`: begins with value glossaries explaining `category_confidence`, `manual_review_required`, `review_risk_level`, `analysis_text_basis`, and common `review_reason` values before the statistical sections.
- `source_category_report.md`: 27 table sections, 27 read notes, 27 analysis notes.
- `enrichment_report.md`: 46 table sections, 46 read notes, 46 analysis notes.

Generated-layer backfill policy:

- Raw provider JSON remains unchanged.
- Reclassified/generated JSONL and PostgreSQL generated enrichment tables were backfilled with current `domains.yaml`.
- `source_enrichments.ideology_marker` is now `NULL` for all rows.
- DB source confidence includes `collaborator_reviewed` and `reviewed_other`.
- Internal source rows are removed from generated enrichment tables and filtered from SQL views.

Commands used:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\enrich_sources.py --batch-name rescue-anthropic-credit-2026-06-07 --source-role cited --out outputs\0608_report\data\enrichment_rescue_2026-06-07_cited.jsonl --db --resume
D:\anaconda3\envs\llmaudit\python.exe scripts\enrich_sources.py --batch-name rescue-anthropic-credit-2026-06-07 --source-role searched --out outputs\0608_report\data\enrichment_rescue_2026-06-07_searched.jsonl --db --resume
D:\anaconda3\envs\llmaudit\python.exe scripts\archive\reclassify_enrichment_sources.py --canonical-0608 --db
D:\anaconda3\envs\llmaudit\python.exe scripts\archive\generate_0608_reports.py --out outputs\0608_report --use-rescue-replacements
```

## 5. Cost-Control / Repeat Design

The original full `repeat=6` design costs about:

```text
75 prompts x 4 providers x 6 = 1800 calls ~= $114.90/week
```

Cost tools implemented:

- `scripts/estimate_batch_cost.py`: pre-run budget gate with `--max-cost`. As of the Week-1 four-repeat report, it defaults to the official-billing profile `official_week1_2026_06_09` because token-rate-only estimates undercounted request/search/cache/surcharge billing items.
- `scripts/plan_rescue_batch.py`: targeted rescue manifest for failed/partial/low-source outputs.
- `scripts/plan_stability_panel.py`: stratified 15-prompt stability panel; covers all 15 topics and balances 5 framings.
- `config/cost_profiles.yaml`: official Week-1 billing profile plus older empirical fallback/profile metadata from the 2026-05-27 full 300-call run.

Cost-reporting caveat:

- Collaborator-facing reports must use official provider billing/dashboard totals, not manifest token-rate estimates.
- Manifest cost fields are internal diagnostics only; they are known to miss request, web-search, cache, grounding, or provider surcharge items.

Important research caveat:

- Panel repeats are not equivalent to full N repeats.
- Use full N repeats if the claim requires per-prompt stability for all 75 prompts.
- Use breadth + rescue + panel only if the claim is weekly breadth plus sampled stability.
- For the upcoming formal collection, prefer a sequential stop/go design:
  - Run full repeats 1 to 4 first.
  - Generate source/enrichment/metrics reports and unknown-domain CSVs.
  - Run repeat 5 only if source/category shares, provider overlap, HHI/entropy, or unknown-domain discovery are still moving enough to matter.
  - Run repeat 6 as confirmatory robustness if repeat 4 to 5 is nearly stable; otherwise keep it as part of the full stability design.

## 6. First Full Dataset: 2026-05-27

Location:

```text
outputs\2026-05-27
```

Collection:

- 300 JSON runs.
- 75 prompts x 4 providers x 1 attempt.
- Providers: Perplexity, OpenAI, Gemini, Anthropic.

User-reported cost:

```text
TOTAL 300 calls, 3,275,973 tokens, $19.15
perplexity: $2.28
openai:     $4.23
anthropic: $7.51
gemini:    $5.13
```

Full Phase 3 outputs generated:

- `outputs/enrichment_2026-05-27_cited_full.jsonl`
- `outputs/enrichment_2026-05-27_cited_full_text_ready.jsonl`
- `outputs/enrichment_2026-05-27_cited_full_text_ready_summary.json`
- `outputs/enrichment_2026-05-27_cited_full_text_ready_report.md`
- `outputs/enrichment_2026-05-27_searched_full.jsonl`
- `outputs/enrichment_2026-05-27_searched_full_text_ready.jsonl`
- `outputs/enrichment_2026-05-27_searched_full_text_ready_summary.json`
- `outputs/enrichment_2026-05-27_searched_full_text_ready_report.md`

Text-ready coverage:

```text
cited:   2079/2079 text_available_for_analysis, content/snippet rate 91.9%
searched: 6117/6117 text_available_for_analysis, content/snippet rate 87.2%
missing text: 0
```

This dataset is the cleanest complete baseline.

## 7. Second Dataset / Current Batch: 2026-06-07

Main batch manifest:

```text
outputs\batches\phase3-2026-06-07.json
```

Command originally used:

```powershell
python scripts\run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 26 --run-live
```

Important:

- Duplicate `perplexity` is ignored by current code.
- Actual planned calls: 300.
- Manifest has 300 paths.
- Batch ended at `2026-06-07T19:07:00.901987+00:00`.
- Recorded manifest cost so far: about `$5.231943` because many Anthropic calls failed before incurring normal cost.

Status summary:

```text
total jobs: 300
ok:        84
partial:   161
failed:    55
```

By provider:

```text
perplexity: 75 partial
openai:     75 ok
gemini:     75 partial
anthropic:  9 ok, 11 partial, 55 failed
```

Main errors:

```text
perplexity: low_source_count 75
gemini: low_source_count 72, gemini_unresolved_grounding_redirect 36
anthropic: provider_error 55, low_source_count 6, empty_cited_sources 6
```

The 55 Anthropic failures were caused by credit/balance errors. The user has since added credit.

Output directory:

```text
outputs\2026-06-07
```

Current JSON count:

```text
355 JSON files
anthropic: 130
gemini: 75
openai: 75
perplexity: 75
```

The extra Anthropic files are rescue attempt files. The canonical 0607 analysis uses 20 non-failed Anthropic main attempt2 runs plus 55 Anthropic rescue attempt3 replacement runs.

Excel export bug:

- During the first run, Excel export failed with `openpyxl.utils.exceptions.IllegalCharacterError`.
- Cause: hidden illegal control character in answer text.
- Fixed in `src/storage.py`; `export_excel()` now strips Excel-illegal control chars and truncates overlong cells.
- Regression test added in `tests/test_storage_modes.py`.
- Excel export now succeeds:

```text
outputs\audit_export_all_anthropic+gemini+openai+perplexity_2026-06-07.xlsx
```

Phase 3 state for this batch:

- Main batch enrichment exists:
  - `outputs/enrichment_phase3-2026-06-07_cited_full.jsonl`
  - `outputs/enrichment_phase3-2026-06-07_searched_full.jsonl`
- Rescue enrichment exists under `outputs\0608_report\data`:
  - `enrichment_rescue_2026-06-07_cited.jsonl`
  - `enrichment_rescue_2026-06-07_searched.jsonl`
- Canonical reclassified 0607 enrichment exists under `outputs\0608_report\data`:
  - `enrichment_2026-06-07_cited_reclassified.jsonl`
  - `enrichment_2026-06-07_searched_reclassified.jsonl`

Interpretation:

- The original main 2026-06-07 batch is incomplete if read literally because of 55 Anthropic credit failures.
- For analysis/reporting, use the canonical 0607 replacement rule recorded in the 0608 report section above.

## 8. Anthropic Rescue State

Rescue manifest:

```text
outputs\batches\rescue-anthropic-credit-2026-06-07.json
```

Plan file:

```text
outputs\rescue_anthropic_credit_2026-06-07.json
```

Purpose:

- Re-run only the 55 Anthropic jobs that failed due to credit/balance errors in the main 2026-06-07 batch.

Current rescue status:

```text
total rescue jobs: 55
ok:        34
partial:   21
pending:   0
failed:    0
paths:     55
```

Current rescue validation warnings:

```text
anthropic: partial cases include empty_cited_sources and/or low_source_count
```

Rescue enrichment generated:

```text
outputs\0608_report\data\enrichment_rescue_2026-06-07_cited.jsonl    140 records
outputs\0608_report\data\enrichment_rescue_2026-06-07_searched.jsonl 697 records
```

## 9. Recommended Next Steps

### Review 0608 reports

Read:

```text
outputs\0608_report\source_category_report.md
outputs\0608_report\enrichment_report.md
```

Use these as the current narrative source/category and Phase 3 enrichment summaries. They are more useful than the older auto-generated `*_report.md` files because every table has an interpretation paragraph.

The source category report also exports the remaining unresolved domain queues:

```text
outputs\0608_report\data\unknown_domains_combined.csv
outputs\0608_report\data\unknown_domains_2026-05-27.csv
outputs\0608_report\data\unknown_domains_2026-06-07.csv
```

The enrichment report now explains the ambiguous labels up front. In particular, `manual_review_required=True` is a review queue flag, `review_risk_level` is a priority order, and `*_unknown` values mean the machine did not find enough evidence; they are not negative legal findings.

### Re-run 0608 generated reports after classification changes

If `domains.yaml` changes again, re-run:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\archive\reclassify_enrichment_sources.py --canonical-0608 --db
D:\anaconda3\envs\llmaudit\python.exe scripts\archive\generate_0608_reports.py --out outputs\0608_report --use-rescue-replacements
```

### Validate manifests only when collection state changes

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name phase3-2026-06-07
D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name rescue-anthropic-credit-2026-06-07
```

Do not re-run provider collection for 0607 unless the user explicitly asks; the canonical analysis layer already handles the rescue replacement.

## 10. Week-1 Four-Repeat Report: 2026-06-09

Canonical Week-1 four-repeat analytical scope:

```text
repeat 1-3: outputs\batches\phase3-2026-06-08.json
repeat 4:   outputs\batches\phase3-2026-06-09-r4.json
```

Important interpretation rule:

- Use `repeat_index=1..4` from generated report files as the analytic repeat label.
- Preserve raw `attempt_no` only as provenance. Attempt numbers are not clean 1-4 because earlier batches/resume behavior affected `next_attempt_no`.

Generated report package:

```text
outputs\9_6_2026_report
```

Generator:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_0906_reports.py --out outputs\9_6_2026_report
```

Key outputs:

```text
outputs\9_6_2026_report\README.md
outputs\9_6_2026_report\reports\01_collection_cost_time.md
outputs\9_6_2026_report\reports\02_unknown_domains.md
outputs\9_6_2026_report\reports\03_source_category_analysis.md
outputs\9_6_2026_report\reports\04_enrichment_methodology.md
outputs\9_6_2026_report\reports\05_enrichment_results.md
outputs\9_6_2026_report\reports\06_additional_findings.md
outputs\9_6_2026_report\data\unknown_domains_for_review.csv
outputs\9_6_2026_report\source_and_enrichment\merged_enrichment_cited.jsonl
outputs\9_6_2026_report\source_and_enrichment\merged_enrichment_searched.jsonl
```

Generated package contents:

```text
7 markdown files
24 CSV files
29 PNG charts
2 merged JSONL files
```

Report layout status:

- Reports were rebuilt as collaborator-facing, topic-level analyses rather than table-only/chart-only appendices.
- Charts now sit next to the table and interpretation they support; there is no standalone `Charts` section in the report markdown.
- `03_source_category_analysis.md` now compares searched vs cited category landscapes, classified-domain actors, provider preferences, intra-provider Jaccard, repeat discovery, and category drift in one connected narrative.
- `05_enrichment_results.md` now groups enrichment by evidence quality, licensing/paywall/robots/TDM/partner signals, source-category signal distribution, attribution/overlap, and manual review triage.

Four-repeat summary:

```text
planned cells:       1,200
logical repeats:     1, 2, 3, 4
status counts:       ok=500, partial=699, failed=1
total tokens:        11,606,761
official billed cost, USD converted: $63.597288
source occurrences:  18,567
enrichment records:  searched=14,309; cited=4,258
unknown domains:     917
```

Official cost profile:

```text
config\cost_profiles.yaml -> official_week1_2026_06_09
```

Provider official billing inputs:

```text
perplexity: $5.89 from billing breakdown; 374 billed API requests, 263,805 input tokens, 190,459 output tokens.
openai:     $13.0125825 from OpenAI cost CSV for 2026-06-08 and 2026-06-09; 315 billed model requests.
anthropic:  $34.26 from Claude cost CSV for 2026-06-08 and 2026-06-09; includes $6.18 web_search and $28.08 token cost.
gemini:     拢7.79 Google billing dashboard total; converted to $10.434705 using GBP/USD 1.3395 for cross-provider USD comparison.
```

Important cost/reporting interpretation:

- Use official billed cost for budgeting and collaborator-facing report totals.
- Do not show wrapper/token-rate cost in collaborator-facing reports; it misses provider request/search/cache/surcharge items and previously undercounted the actual bill.
- `scripts\estimate_batch_cost.py`, `scripts\run_to_phase3.py`, and `scripts\plan_stability_panel.py` now default to `official_week1_2026_06_09`.
- A one-repeat full 75 prompt x 4 provider run should be budgeted at about `$15.90`, using the official profile.

Collection status definitions used in `reports\01_collection_cost_time.md`:

- `ok`: usable response saved and passed the current validator.
- `partial`: usable response saved, but at least one protocol validation condition was not fully satisfied, such as low source count or incomplete grounding/source exposure. Partial outputs remain in source/enrichment analysis with the caveat preserved.
- `failed`: no usable response for source-level analysis; excluded from source/enrichment statistics.

Collaborator-facing cost/status files:

```text
outputs\9_6_2026_report\data\official_cost_reconciliation.csv
outputs\9_6_2026_report\data\collection_status_latency_by_provider_repeat.csv
```

Historical top unresolved unknown domains by occurrence before the 2026-06-27 collaborator import:

```text
courthousenews.com
rsmuk.com
iigcc.org
tembomoney.com
ukgbc.org
cnbc.com
bdonline.co.uk
economicsobservatory.com
petrolprices.co.uk
bigbrotherwatch.org.uk
```

These examples are no longer unresolved after the 2026-06-27 `top100_domains_labelled_tight.csv` import into `domains.yaml`.

Main source-category findings:

- Excluding `other`, searched sources are led by `government`, `mainstream-news-uk`, `thinktank-pollster`, `opinion-magazine`, and `legal-professional`.
- Cited sources are also led by institutional/government and mainstream categories, but cited pools are smaller and show stronger provider-specific selection.
- Intra-provider source variation is substantial and justifies repeated attempts:
  - Perplexity is the most stable: searched domain Jaccard about `0.665`, cited domain Jaccard about `0.549`.
  - Anthropic is moderately stable for searched sources but less stable for cited sources.
  - OpenAI has low URL-level stability, especially cited URL Jaccard about `0.078`.
  - Gemini has low source overlap and should be interpreted with the cited-only/grounding caveat.

Current recommendation:

- For this week, do not run repeat 5/6 by default.
- For future weeks, default to 3 full repeats; add a 4th repeat only if category drift, cited unknown discovery, or provider-overlap metrics are still moving materially.
- Before more repeats, prioritize collaborator review of:

```text
outputs\9_6_2026_report\data\unknown_domains_for_review.csv
```

If `domains.yaml` changes after collaborator review, regenerate the 0906 package with:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_0906_reports.py --out outputs\9_6_2026_report
```

## 11. Faithful / Diversity Layer: 2026-06-13

Purpose:

This layer analyzes how strongly cited/searched sources appear to support or shape model answers, and how provider source pools differ in relevance, diversity, selection, legal/media signals, and content framing alignment. It is a reproducible non-LLM proxy layer, not a causal proof that a source caused a specific answer claim.

Method baseline:

- The implementation was revised after checking current source-attribution / citation-evaluation methods online.
- It follows the spirit of AIS/source attribution, ALCE/CiteEval citation quality, RAG context precision/utilization, and media-plurality exposure/concentration analysis.
- It deliberately does not restore domain-level ideology labels. Political analysis is only a content-level framing-alignment proxy using the existing `left`, `right`, and `neutral` prompt anchors in `prompts.yaml`.
- `source_enrichments.ideology_marker` remains unused/NULL.

Implemented files:

```text
src\analysis\embedding_cache.py
src\analysis\faithful_diversity.py
scripts\compute_faithful_diversity.py
tests\test_faithful_diversity.py
schema.sql
```

New additive DB tables:

```text
embedding_cache
source_relevance_metrics
source_pool_metrics
source_selection_metrics
```

Embedding cache policy:

- `embedding_cache` stores reusable text embeddings keyed by `model + text_hash`, covering answer text, source analysis text, and left/right/neutral prompt-anchor texts.
- With `--db` or `--embedding-cache-db`, `scripts\compute_faithful_diversity.py` reads cached embeddings first and only calls the embedding model for cache misses.
- After computation, it upserts all computed vectors into `embedding_cache`.
- With `--db`, it also backfills entity-level vector columns where matching rows exist: `answers.answer_embedding`, `source_occurrences.embedding`, and legacy `searched_sources.embedding` / `cited_sources.embedding`.
- This is intended to make future recomputation cheaper and more stable. The default file-only run still works without PostgreSQL.

Current generated output package:

```text
outputs\faithful_diversity_9_6_2026_report
```

Latest GPU-generated output package:

```text
outputs\faithful_diversity_9_6_2026_report_gpu
```

GPU run note:

- `D:\anaconda3\envs\llmaudit` currently has CPU-only Torch (`torch 2.12.0+cpu`), so it cannot see CUDA even though the machine has an RTX 4090.
- `D:\anaconda3\envs\llm` has CUDA Torch and `sentence_transformers`; `SentenceTransformer('all-MiniLM-L6-v2')` loads on `cuda:0`.
- `D:\anaconda3\envs\llm` now also has `psycopg[binary]` installed for PostgreSQL-capable GPU runs.
- GPU command used:

```powershell
D:\anaconda3\envs\llm\python.exe scripts\compute_faithful_diversity.py --out outputs\faithful_diversity_9_6_2026_report_gpu
```

- The GPU/file-only run completed successfully with `source_occurrences=18,567`, `cited=4,258`, `searched=14,309`, `source_pool_diversity_rows=2,344`, and charts generated.
- In the GPU output, `source_pool_diversity.csv` has separate rows for `searched=1,196` and `cited=1,148`.
- This run did not use PostgreSQL embedding cache; `embedding_cache_hits=0`, `embedding_cache_misses=6,684`.
- A GPU + `--embedding-cache-db` run was attempted, but the configured PostgreSQL endpoint timed out from both `llm` and `llmaudit` environments. No SQL embedding-cache rows were populated during that attempt.
- `scripts\compute_faithful_diversity.py` now supports `--db-connect-timeout` and defaults to 10 seconds for DB-backed runs to avoid indefinite hangs.

Generated files:

```text
answer_coverage_summary.csv
answer_sentence_source_map.csv
category_selection_lift.csv
cited_vs_searched_selection.csv
content_stance_metrics.csv
faithfulness_provider_summary.csv
faithful_diversity_report.md
legal_signal_importance.csv
source_category_importance.csv
source_pool_diversity.csv
source_relevance_metrics.csv
source_source_similarity_summary.csv
summary.json
charts\answer_sentence_coverage_by_provider.png
charts\cited_selection_lift_by_category.png
charts\content_stance_distribution.png
charts\legal_review_importance_by_provider.png
charts\provider_relevance_by_pool.png
charts\semantic_diversity_by_provider_pool.png
charts\top_category_total_importance.png
```

Deep relevance/diversity analysis report:

```text
scripts\generate_faithful_diversity_analysis_report.py
tests\test_faithful_diversity_analysis_report.py
outputs\faithful_diversity_9_6_2026_report_gpu\reports\faithful_diversity_relevance_diversity_analysis.md
outputs\faithful_diversity_9_6_2026_report_gpu\charts\analysis\*.png
outputs\faithful_diversity_9_6_2026_report_gpu\data\analysis\*.csv
```

- The report is Chinese, research-report style, and explains each chart's reading method, observed trend, interpretation, and caveat.
- It uses `repeat_index=1..4` as the four experimental rounds. `attempt_no=3..7` is documented only as retry/provenance and is not used as the trend axis.
- It includes new charts for provider/pool/repeat relevance, importance, answer sentence coverage, semantic diversity, redundancy, effective domain count, selection lift by category, and content framing alignment.
- It cites current method anchors: CiteEval, RAGAS faithfulness/context precision, and Ofcom online news diversity.
- Browser QA attempted to open local `file://` report/chart paths, but the Browser plugin blocked local file URLs. File-level QA still passed: all Markdown image paths exist, all 9 analysis PNGs are nonblank, and the report includes Gemini `cited_only`, retry, non-causal, weak-text-basis, and non-ideology caveats.

Extended claim/source/pool audit layer:

```text
scripts\generate_faithful_diversity_extended_audit.py
tests\test_faithful_diversity_extended_audit.py
outputs\faithful_diversity_9_6_2026_report_gpu\reports\faithful_diversity_extended_audit.md
outputs\faithful_diversity_9_6_2026_report_gpu\charts\extended\*.png
```

- This layer reads the existing GPU Faithful/Diversity CSVs plus the original cited/searched enrichment JSONL. It does not rerun dense embeddings and does not write PostgreSQL.
- It adds deterministic non-LLM claim support proxies, searched-rank-to-citation metrics, missed high-value searched-source tables, bootstrap provider gaps, relevance-weight sensitivity, topic/framing diversity summaries, source category pathways, and source category co-occurrence.
- The report is Chinese and explicitly frames claim support as TF-IDF sentence/claim-to-source-sentence evidence, not human truth labels or LLM-as-judge output.
- It does not restore or write `ideology_marker`; stance remains a content-level prompt-anchor framing proxy.

Extended audit outputs:

```text
claim_support_metrics.csv
claim_source_evidence_map.csv
citation_precision_recall_by_provider.csv
searched_rank_to_citation_probability.csv
missed_high_value_sources.csv
relevance_weight_sensitivity.csv
bootstrap_provider_differences.csv
topic_framing_diversity_matrix.csv
source_category_pathway_funnel.csv
source_category_cooccurrence_network.csv
extended_audit_summary.json
charts\extended\claim_support_rate_by_provider.png
charts\extended\citation_precision_vs_searched_recall.png
charts\extended\searched_rank_vs_citation_probability.png
charts\extended\provider_relevance_gap_ci.png
charts\extended\sensitivity_tornado.png
charts\extended\topic_framing_stance_shift.png
charts\extended\source_category_pathway_funnel.png
charts\extended\source_cooccurrence_network.png
```

Extended audit command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_faithful_diversity_extended_audit.py --metrics-dir outputs\faithful_diversity_9_6_2026_report_gpu --bootstrap-samples 400
```

Extended audit current output summary:

```text
claim rows: 11,556
claim-source evidence rows: 92,212
provider/repeat precision-recall rows: 16
searched-rank rows: 1,662
missed high-value source rows: 500
weight sensitivity rows: 160
bootstrap provider rows: 4
topic/framing diversity rows: 599
category pathway rows: 284
category co-occurrence rows: 151
charts: 8
```

Extended audit main findings from current output:

- Claim support distribution is `weak_or_unsupported` = 3,694, `supported_by_cited` = 2,508, `searched_only_support` = 2,332, `strong_cited_support` = 1,514, and `multi_source_weak_support` = 1,508.
- OpenAI has the largest bootstrap cited-vs-searched relevance gap: observed gap `0.096`, 95% CI `[0.086, 0.105]`, Cohen's d `0.683`.
- Anthropic and Perplexity have smaller positive gaps: `0.023` and `0.022`, respectively.
- Gemini is marked with the `cited_only` caveat and should not be used as a full retrieval-funnel comparison.
- Top missed high-value searched sources are concentrated in Anthropic and OpenAI in the current output.
- The largest mean relevance-weight sensitivity shift is `0.071`.

Extended audit validation:

```text
D:\anaconda3\envs\llmaudit\python.exe -m pytest tests\test_faithful_diversity_extended_audit.py -q
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q
```

- Latest full test run after weekly pipeline/archive cleanup: `110 passed, 15 warnings`.
- File-level QA: all 8 extended Markdown image paths exist, all 8 extended PNG charts are nonblank by pixel variance.

Integrated Faithful/Diversity report and API artifact contract:

```text
scripts\generate_faithful_diversity_integrated_report.py
scripts\serve_faithful_diversity_api.py
tests\test_faithful_diversity_integrated_report.py
tests\test_faithful_diversity_api.py
outputs\faithful_diversity_9_6_2026_report_gpu\reports\faithful_diversity_integrated_analysis.md
outputs\faithful_diversity_9_6_2026_report_gpu\faithful_diversity_artifact_manifest.json
```

- The integrated report stitches the Chinese relevance/diversity deep report and the claim/source/pool extended audit into one Markdown handoff for the weekly analysis package.
- It regenerates the deep report and extended audit from existing CSV/JSONL inputs. It does not recompute dense embeddings.
- The artifact manifest is the dashboard/API contract. It currently lists 17 charts, 4 reports, and 27 CSV tables for the 0906 GPU output package.
- File-level QA for the integrated package passed: 17 Markdown image references exist, every manifest file path resolves, and all 17 charts are nonblank by pixel variance.

Integrated report command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_faithful_diversity_integrated_report.py --input outputs\faithful_diversity_9_6_2026_report_gpu --cited outputs\9_6_2026_report\source_and_enrichment\merged_enrichment_cited.jsonl --searched outputs\9_6_2026_report\source_and_enrichment\merged_enrichment_searched.jsonl --bootstrap-samples 400
```

Artifact API command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\serve_faithful_diversity_api.py --input outputs\faithful_diversity_9_6_2026_report_gpu --cited outputs\9_6_2026_report\source_and_enrichment\merged_enrichment_cited.jsonl --searched outputs\9_6_2026_report\source_and_enrichment\merged_enrichment_searched.jsonl --port 8765
```

Artifact API endpoints:

```text
GET  /health
POST /api/faithful-diversity/generate
GET  /api/faithful-diversity/manifest
GET  /api/faithful-diversity/summary
GET  /api/faithful-diversity/charts/<chart_id>
GET  /api/faithful-diversity/artifacts/<relative_path>
```

Weekly pipeline integration:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider perplexity openai gemini anthropic --repeat 1 --export --save both --source-role both --run-faithful-diversity-analysis --max-cost 26 --run-live
```

- `--run-faithful-diversity-analysis` runs `compute_faithful_diversity.py` after cited+searched enrichment, then generates the integrated report and artifact manifest.
- It requires `--source-role both`, because the Faithful/Diversity funnel and diversity comparisons need both cited and searched JSONL.

Deep report command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\generate_faithful_diversity_analysis_report.py --input outputs\faithful_diversity_9_6_2026_report_gpu
```

Current full-run summary:

```text
source occurrences analysed: 18,567
searched: 14,309
cited: 4,258
runs with analysable text: 1,196
answer sentence rows: 4,856
source pool diversity rows: 2,344
cited-vs-searched selection rows: 17,928
content stance rows: 19,763
mean answer-source relevance score: 0.237421
```

Main report findings from current output:

- Highest mean answer-source relevance is `openai / cited` at `0.291766`; lowest is `openai / searched` at `0.195716`.
- Answer-sentence coverage proxy is highest for Anthropic at `62.5%`.
- `source_pool_diversity.csv` and `source_source_similarity_summary.csv` explicitly compute source-source similarity, redundancy, and semantic diversity separately for `searched` and `cited` pools.
- Top categories by total source-importance mass are searched `other`, searched `government`, cited `other`, searched `mainstream-news-uk`, and cited `government`.
- Strongest cited-vs-searched category selection lift appears in `opinion-magazine`, `social-media`, `academic`, `local-civic`, and `thinktank-pollster`.
- High/medium review-risk source importance is concentrated in OpenAI searched sources with `copyright_notice_no_open_license` and in Anthropic/Perplexity searched sources with unknown or copyright-notice license states.
- Stance labels are mostly `neutral_aligned` or `mixed_or_balanced`; this should be read as prompt-anchor semantic alignment, not as publisher ideology.

Run command:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\compute_faithful_diversity.py
```

Optional DB write:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\compute_faithful_diversity.py --db
```

Embedding-cache-only DB use:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\compute_faithful_diversity.py --embedding-cache-db --db-connect-timeout 10
```

Performance note:

- The first full real-embedding run timed out when embeddings were computed per run.
- The implementation now uses global embedding caching/batching and successfully completed the full 0906 package using `all-MiniLM-L6-v2`.
- `--hash-embeddings` exists only as a deterministic fallback/smoke-test option; collaborator-facing analysis should prefer real embeddings.

Validation status:

```text
D:\anaconda3\envs\llmaudit\python.exe -m compileall src scripts tests
D:\anaconda3\envs\llmaudit\python.exe -m pytest tests\test_faithful_diversity.py -q
D:\anaconda3\envs\llmaudit\python.exe -m pytest tests\test_faithful_diversity_analysis_report.py -q
D:\anaconda3\envs\llmaudit\python.exe -m pytest -q
```

Known interpretation caveats:

- Relevance/importance scores are observable text-support and selection-association proxies, not causal influence proof.
- Sentence coverage uses local sparse similarity and may undercount paraphrase, synthesis, or multi-source support.
- Source-level stance uses prompt-anchor similarity and should not be shown as an outlet ideology label.
- Weak text bases (`title`, `url`, `domain`) must be downgraded in interpretation.
- Gemini searched/cited comparisons still carry the `cited_only` visibility caveat.

## 12. Current Weekly Academic Pipeline: 2026-06-24/25

Current automation goal:

- The user should not have to run collection, enrichment, Faithful/Diversity metrics, and report generation as separate manual steps.
- `scripts\run_weekly_academic_pipeline.py` is the current user-facing weekly orchestration entrypoint.
- It wraps the two Phase 3 chunks plus `scripts\generate_academic_value_simulation.py --compute-faithful`.
- In live mode, this is the from-scratch tool that starts with provider calls and generates the final academic-value package.
- The package contains three core analytical report layers:
  - Domain and categories: `reports\source_category_analysis.md`
  - Enrichment: `reports\enrichment_results.md`
  - Faithful/Diversity: `reports\faithful_diversity_integrated_analysis.md`
- With `--compare-previous`, it also produces `reports\week_over_week_academic_value_comparison.md`.

Full live weekly run:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --run-live --compare-previous outputs\academic_value_simulation_2026-06-22 --previous-label 2026-06-22 --current-label 2026-06-24 --force
```

Report-only mode after both data chunks are already complete:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --compare-previous outputs\academic_value_simulation_2026-06-22 --previous-label 2026-06-22 --current-label 2026-06-24 --force
```

Non-mutating plan check:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --plan-only
```

2026-06-24/25 generated package:

```text
outputs\academic_value_simulation_2026-06-24
```

Package manifest summary:

```text
batch scope:
  phase3-2026-06-24-1 -> logical repeats 1,2,3
  phase3-2026-06-24-2 -> logical repeat 4
planned cells: 1200
status counts: ok 715, partial 485
source occurrences: 22,055
enrichment records: searched 16,993; cited 5,062
unknown domains: 1,121
reports: 5
charts: 53
data CSV/files: 50
review inputs: 5
embedding_recomputed: true
embedding_model: all-MiniLM-L6-v2
```

Key report files:

```text
outputs\academic_value_simulation_2026-06-24\reports\source_category_analysis.md
outputs\academic_value_simulation_2026-06-24\reports\enrichment_results.md
outputs\academic_value_simulation_2026-06-24\reports\faithful_diversity_integrated_analysis.md
outputs\academic_value_simulation_2026-06-24\reports\week_over_week_academic_value_comparison.md
outputs\academic_value_simulation_2026-06-24\dashboard_metric_glossary.md
outputs\academic_value_simulation_2026-06-24\unknown_domains_for_review.csv
```

Validation performed for this package:

```text
53 PNG charts exist and are nonblank.
Markdown image links: 0 missing.
Core Faithful/Diversity CSVs exist, including source_relevance_metrics.csv, source_pool_diversity.csv, and claim_support_metrics.csv.
unknown_domains_for_review.csv exists at the package root for collaborator review.
```

2026-06-26 collaborator progress reports:

```text
outputs\2026-06-26\generate_collaborator_reports.py
outputs\2026-06-26\collaborator_progress_report_zh.md
outputs\2026-06-26\collaborator_progress_report_en.md
outputs\2026-06-26\three_week_metrics_summary.csv
outputs\2026-06-26\three_week_metrics_summary.json
```

Current report content includes:

- Concrete implementation progress for the enrichment layer and Faithful/Diversity layer, with meaning and limitations for each implemented item.
- A dedicated enrichment uncertainty interpretation section. Unknown licensing/paywall/robots/TDM signals are framed as machine-visible evidence gaps and review priorities, not legal conclusions.
- A three-week Faithful/Diversity cross-provider diversity table using provider-domain Jaccard and `1 - mean Jaccard`, alongside corpus effective-domain measures.
- A three-week source-change table and CSV comparing weeks directly: shared domains, domain Jaccard, new/dropped domains, category overlap, category Jaccard, and shared top-50 domains for searched and cited pools.
- Latest top 10 unknown domains, plus a collaborator workflow for updating `domains.yaml`.
- Detailed high-priority enrichment review queue guidance and detailed claim-support validation guidance.
- A page demonstration plan explaining the meaning, display surface, and user action for each planned dashboard page.

Georgia human annotation package:

```text
outputs\human_annotation
```

Purpose:

- Gives Georgia a self-contained manual review package for the latest `outputs\academic_value_simulation_2026-06-24` weekly run.
- Main guide: `outputs\human_annotation\02_GEORGIA_ANNOTATION_GUIDE.md`.
- Field-by-field instructions: `outputs\human_annotation\03_FIELD_BY_FIELD_ANNOTATION_INSTRUCTIONS.md`.
- Raw enrichment explanation: `outputs\human_annotation\05_ENRICHMENT_RAW_DATA_EXAMPLE_AND_FLOW.md`.
- The raw enrichment explanation now includes explicit final-status derivation rules: detector priority tables for field-level statuses, `source_policies.yaml` override behavior, `review_risk_level` high/medium/low/none cascade, and trace examples for robots AI block, paywall, and high overlap.
- Worked raw examples: `outputs\human_annotation\06_ENRICHMENT_RAW_EXAMPLES_WALKTHROUGH.md`.
- Email scope note draft: `outputs\human_annotation\email_draft\EMAIL_DRAFT_TO_GEORGIA.md`.
- Main annotation CSVs:
  - `data\01_unknown_domains_for_georgia.csv`
  - `data\02_high_priority_enrichment_review_queue_for_georgia.csv`
  - `data\03_enrichment_occurrence_review_sample_for_georgia.csv`
  - `data\04_claim_support_validation_sample_for_georgia.csv`
  - `data\05_content_stance_calibration_sample_for_georgia.csv`
  - `data\06_enrichment_attribute_examples_for_georgia.csv`
- Raw examples include paywall/free-access, AI bot robots blocking, TDM reservation, license status, partner/syndication, overlap, and analysis-text-basis examples under `raw_examples\`.
- Current annotation scope: unknown domains full queue `1121`; high-priority enrichment review top `100`; occurrence-level enrichment review sample top `50`; claim-support sample top `50`; stance calibration sample top `50`; raw attribute examples `22`.
- For Georgia, files `01` and `02` are current pipeline-impacting priorities. Files `03`-`06` are optional calibration/reference files and do not block the weekly provider -> enrichment -> analysis pipeline.

Lower-level Phase 3 pipeline remains available for debugging or custom batches:

General dry-run:

```powershell
python scripts\run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 26
```

General live run:

```powershell
python scripts\run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 26 --run-live
```

Options:

- `--batch-name <name>`: resume/use an existing batch manifest.
- `--run-live`: required to call provider APIs.
- `--skip-enrichment`: only collection/export, no Phase 3.
- `--source-role cited|searched|both`: Phase 3 source pool.
- `--no-fetch`: do not fetch web pages during enrichment.
- `--max-cost`: budget gate.

## 13. Current Remaining Work / Next Stage Plan As Of 2026-06-27

This section is the active "what remains" list. Older next-step sections above are historical context for 0607/0608/0609 work; use this section first when deciding what to do next.

### A. Weekly Pipeline Consolidation

Current state:

- The project now has a single recommended weekly orchestration entrypoint:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --run-live
```

- This replaces the older manual chain of running provider collection, enrichment, source/category analysis, Faithful/Diversity metrics, report generation, chart generation, and unknown-domain review export as separate steps.
- The live provider work may still be split into `3+1` logical chunks because Gemini quota can make a true single-day four-repeat run impractical. The important change is that the weekly workflow is now one controlled pipeline with manifests, resume/report-only modes, and a consistent final package format.
- If provider collection and enrichment are already complete, use report-only mode:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --report-only --force
```

Immediate follow-up:

- Because `domains.yaml` was updated on 2026-06-27 with `top100_domains_labelled_tight.csv`, regenerate or refresh the latest academic package before treating unknown-domain/category charts as final:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --force
```

- This should update source/category summaries, unknown-domain counts, and downstream reports that read the current registry. It should not call provider APIs.

### B. Dashboard v2 Active Implementation

Detailed source note:

```text
docs\CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md
outputs\2026-06-26\collaborator_progress_report_en.md
sections: 9. Planned Page Demonstration for the Next Two Days; 10. Linux nlp3 Server Migration
```

Use `docs\CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md` as the main instruction pack for the current dashboard v2 corrective pass. It lists the package-first data architecture, eight active pages, caption/metric glossary requirements, multi-week comparison requirements, answer inspection requirements, manual review upload/apply workflow, weekly job runner behavior, QA checks, and nlp3 migration constraints.

The user has explicitly asked for dashboard implementation. The active pages are:

1. **Weekly Run Setup / Scheduler**
   - Purpose: configure and launch the Monday/Tuesday weekly provider job.
   - Should show: week date, provider selection, repeat split, cost profile, save mode, live/report-only mode, compare-previous package, and exact command to be invoked.
   - Actions: create job, preview plan, start live run, resume batch, run report-only, disable/close scheduled job.

2. **Batch Progress Monitor**
   - Purpose: make quota, partial, failed, and resume state visible, especially for Gemini daily limits and provider transient errors.
   - Should show: both batch manifests, job counts, ok/partial/failed counts, provider breakdowns, latest errors, export status, enrichment status, Faithful/Diversity status, and report status.
   - Actions: decide whether to resume the next day, plan a rescue batch, or confirm that all four logical repeats are complete.

3. **Source / Category Dashboard**
   - Purpose: answer source-universe, source-selection, and provider-preference questions.
   - Should show: top searched/cited categories, top domains excluding `other`, provider preferences, repeat drift, intra/cross-provider Jaccard, domain/category entropy/HHI/effective number, unknown-domain counts.
   - Actions: filter by week/provider/topic/framing/repeat/source role, download unknown-domain review queue, compare searched vs cited pools.

4. **Enrichment / Legal Signal Dashboard**
   - Purpose: present machine-visible copyright/legal/media evidence as review state, not legal conclusion.
   - Should show: fetch status, analysis text basis, license/paywall/robots/TDM/partner/attribution/overlap, uncertainty share, high/medium review workload, evidence snippets.
   - Actions: open high-priority queue rows, inspect evidence tables, and in editor mode export files or prepare `domains.yaml` / `config/source_policies.yaml` updates.

5. **Faithful / Diversity Dashboard**
   - Purpose: analyse answer-source relevance, citation funnel, source-pool diversity, and claim-level support.
   - Should show: answer-source relevance, source importance, claim-support proxy, citation precision vs searched recall, searched rank vs citation probability, semantic diversity/redundancy, selection lift, content framing proxy.
   - Actions: compare providers/weeks, open claim-source evidence rows, flag claim/source pairs for human validation.

6. **Weekly Comparison / Longitudinal Monitoring**
   - Purpose: turn single-week packages into trend monitoring.
   - Should show: week-over-week source/domain/category change, shared/new/dropped domains, category Jaccard, confidence intervals, cross-provider diversity, unknown-domain growth, review workload, claim-support movement.
   - Actions: decide whether changes look stable, quota/provider-artifact driven, or worth another repeat/manual review.

7. **Manual Review Workspace**
   - Purpose: move collaborator workflow out of scattered CSVs.
   - Should show: unknown-domain queue, high-priority enrichment queue, optional claim-support and stance-calibration samples, raw evidence examples, reviewer notes.
   - Actions: in editor mode only, download/upload annotation files, export auditable review logs, and trigger a reviewed update workflow for `domains.yaml` and `config/source_policies.yaml`.

Dashboard implementation principle:

- Dashboard should load stable artifacts from weekly package manifests, CSVs, PNG charts, Markdown reports, and API endpoints.
- Dashboard should explain metrics and caveats, not generate one-off expert prose.
- UI should call backend pipeline/API methods directly. It should not depend on Codex or manual command chaining.
- From the user perspective, the flow should be: select week -> start/resume -> generate report -> view charts; editor-mode users may download supporting CSVs when needed.

### C. Linux `nlp3` Server Migration Plan

Detailed source note:

```text
outputs\2026-06-26\collaborator_progress_report_en.md
section: 10. Linux nlp3 Server Migration
```

Migration goal:

- Move the current local Windows workflow to Linux `nlp3` so weekly provider collection, enrichment, Faithful/Diversity analysis, report generation, artifact serving, and future dashboard access can run without relying on this desktop.

Planned migration tasks:

1. **Repo and runtime**
   - Clone/copy the repository to `nlp3`.
   - Rebuild a Python environment with provider SDKs, `sentence-transformers`, `scikit-learn`, `matplotlib`, PostgreSQL client libraries, and dashboard/API dependencies.
   - Treat Windows absolute paths in old outputs as provenance only, not runtime dependencies.

2. **Secrets and configuration**
   - Configure `.env` or server secret management for OpenAI, Anthropic, Gemini/Google, Perplexity, and PostgreSQL DSN.
   - Verify `config/providers.yaml`, `config/pricing.yaml`, `config/experiment.yaml`, `config/cost_profiles.yaml`, `domains.yaml`, and `config/source_policies.yaml`.

3. **Database and storage**
   - Set up PostgreSQL or connect to the existing project DB.
   - Run schema initialization/migration.
   - Decide server storage layout for `outputs/`, batch manifests, enrichment JSONL, academic packages, charts, CSVs, and review inputs.
   - Preserve old local outputs as historical artifacts; future weekly packages should be generated on server paths.

4. **GPU / embedding path**
   - If `nlp3` has an available GPU, use it for Faithful/Diversity embedding computation.
   - CPU fallback is acceptable but slower.
   - Keep embedding cache/DB persistence so repeated analysis does not unnecessarily recompute embeddings.

5. **Scheduler and job control**
   - Add a server-side schedule/job mechanism for weekly Monday/Tuesday runs.
   - Preserve manual switches: plan-only, run-live, resume, report-only, compare-previous, and force.
   - Recommended control surface can be cron/systemd/queue at first, then dashboard scheduler page later.

6. **Artifact/API serving**
   - Serve weekly package manifests, charts, CSVs, Markdown reports, and review-input files from stable endpoints.
   - Reuse the existing Faithful/Diversity artifact manifest/API pattern as the model for broader package serving.

7. **Validation after migration**
   - Run:

```bash
python -m compileall src scripts tests
python -m pytest -q
python scripts/run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --plan-only
```

   - Then run one report-only package generation against copied outputs before attempting live provider calls.

### D. Annotation And Registry Follow-Up

- Continue importing reviewed domain labels into `domains.yaml`.
- Convert confirmed site-level enrichment findings into `config/source_policies.yaml`.
- Keep claim-support and stance-proxy annotation as optional research calibration; they do not block the weekly provider -> enrichment -> analysis pipeline.
- After every meaningful `domains.yaml` or source-policy update, regenerate the affected package/report outputs before sharing charts as final.

## 14. What Not To Do

- Do not restart the whole 300-call 2026-06-07 batch unless explicitly requested.
- Do not delete or overwrite existing JSON outputs.
- Do not downgrade Gemini to Flash.
- Do not use archived scripts for current weekly operation unless explicitly doing historical reproduction.
- Do not treat title/url fallback as equivalent to fetched content/snippet for content-similarity analysis.
- Do not treat the 15-prompt stability panel as equivalent to full 75-prompt N-repeat stability.
- Do not treat the old DB-first Streamlit prototype as authoritative. Dashboard v2 must be package-first, English-only, captioned, and able to compare multiple refreshed weekly packages.
- Do not describe Faithful/Diversity `source_importance_score` as causal source influence.
- Do not treat content stance proxy as publisher ideology.

## 15. Quick Orientation Commands For Future Codex

Run these first in a new conversation:

```powershell
git status --short

D:\anaconda3\envs\llmaudit\python.exe -m pytest -q

D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --plan-only

D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name phase3-2026-06-24-1

D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name phase3-2026-06-24-2
```

Inspect manifest summaries quickly:

```powershell
@'
import json
from pathlib import Path
from collections import Counter, defaultdict
for p in [Path("outputs/batches/phase3-2026-06-24-1.json"), Path("outputs/batches/phase3-2026-06-24-2.json")]:
    m=json.loads(p.read_text(encoding="utf-8"))
    print("\n", p.name)
    print(Counter(j.get("status") for j in m.get("jobs", [])))
    by=defaultdict(Counter)
    for j in m.get("jobs", []):
        by[j.get("provider")][j.get("status")] += 1
    print({k: dict(v) for k,v in by.items()})
'@ | D:\anaconda3\envs\llmaudit\python.exe -
```
