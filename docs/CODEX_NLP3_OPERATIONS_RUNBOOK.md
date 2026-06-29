# Codex nlp3 Operations Runbook

Last updated: 2026-06-28

Audience: future Codex sessions maintaining the `wrapper_demo` / Gatekeeper
dashboard deployment.

Read this after `docs/CODEX_PROJECT_HANDOFF.md`. The CS collaborator maintenance
manual is `docs/NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md`; the non-CS
dashboard user manual for Georgia is `docs/GEORGIA_DASHBOARD_USER_MANUAL.md`.
This file is the Codex-facing operator runbook with current state, exact
maintenance method, known traps, and verification expectations.

## 1. Current Deployment State

Local workspace:

```text
D:\current\wrapper_demo
```

Remote workspace:

```text
/LOCAL2/thz501/gatekeeper
```

SSH target:

```text
Host: nlp3
User: thZ501 / thz501
Jump host: ssh1
```

Current services on nlp3:

```text
Owner/write-capable Streamlit: 127.0.0.1:8501
Read-only Streamlit:          127.0.0.1:8502
Cloudflare quick tunnel:      points to 127.0.0.1:8502
PostgreSQL:                   127.0.0.1:55432
```

Current public temporary URL:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

Most recent checked status:

```text
Owner Streamlit PID: 1481429, health ok
Read-only Streamlit PID: 1481440, health ok
Cloudflared PID: 1370525, target http://127.0.0.1:8502
PostgreSQL PID: 913310, table count 24
```

Important: keep Streamlit services running unless code, `.env`, or dependency
changes require a restart.

## 2. Goal Status

Completed:

- SSH access to `nlp3` confirmed.
- Project migrated to `/LOCAL2/thz501/gatekeeper`.
- Python conda environment created at `.venv`.
- Dashboard dependencies installed.
- PyTorch and sentence-transformers installed and smoke-tested on CUDA.
- PostgreSQL 17.9 user-space database initialized locally.
- Three weekly dashboard packages migrated and verified.
- Streamlit dashboard deployed.
- Read-only collaborator dashboard implemented.
- Answer Explorer implemented locally. It reads batch manifests and raw provider
  answer JSON files, filters by topic/framing/question/provider/repeat/status,
  displays saved answer text plus cited/searched source metadata, and disables
  metadata downloads in read-only viewer mode.
- Sidebar Admin unlock implemented for the read-only dashboard. It enables editor
  controls for the current browser session only when the configured admin
  password/hash succeeds.
- Streamlit's default top header/toolbar/status chrome is hidden by shared CSS
  in `app/dashboard_lib/ui.py`.
- A custom sticky mobile `Pages` navigation row is rendered by
  `app/dashboard_lib/ui.py` so phone users can move between pages even though
  the default Streamlit mobile menu is hidden.
- Cloudflare quick tunnel provides temporary public access to read-only
  dashboard.
- Quick-tunnel URL discovery is scripted through
  `deploy/nlp3/current_tunnel_url.sh`, and tunnel start/restart can email the
  current public URL to Georgia and Tianhui.
- Georgia's non-CS manual now uses clean numbered screenshots from
  `docs/manual_assets/georgia_dashboard/numbered/`; old connector-line
  annotations are archived.
- Local and remote source/artifact parity verified.

Blocked externally:

- A stable fixed public IP/port route cannot be opened from user-space.
- Direct inbound routes to `nlp3:8501`, `ssh1:8501`, and observed public IP
  `138.253.184.201:8501` were tested and failed.
- Stable production public access requires institutional reverse proxy, opened
  approved port, or managed named tunnel credentials.

Do not mark the original migration goal "complete" unless the stable public
access requirement is truly satisfied by an external network change. Temporary
Cloudflare quick tunnel is useful and working, but not the same as fixed
production public access.

## 3. Secrets And Credentials

Known PostgreSQL values on nlp3:

```text
PGHOST=127.0.0.1
PGPORT=55432
PGUSER=thz501
PGDATABASE=gatekeeper
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env>
```

Database connection file:

```text
deploy/nlp3/POSTGRES_CONNECTION.md
```

Server `.env` is server-specific. Do not copy local desktop API keys into docs
or logs.

Provider API key behavior:

- Weekly Run Setup has four password fields: OpenAI, Anthropic, Gemini/Google,
  and Perplexity.
- Nonblank UI values are passed as temporary process environment variables for
  the submitted dashboard job only.
- Blank values inherit the running server environment / `.env`.
- As of 2026-06-28, the server `.env` does not contain
  `PERPLEXITY_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
  `GEMINI_API_KEY`, or `GOOGLE_API_KEY`. Leave the UI fields blank only after
  those server secrets have been configured; otherwise enter temporary keys in
  the Weekly Run Setup form.
- Job JSON records persist only `env_override_keys`, not secret values.
- Do not add API key values to test logs, job logs, status JSON, or committed
  files.

Admin unlock behavior:

- Read-only mode is enabled by `LLM_AUDIT_DASHBOARD_READ_ONLY=1`.
- The unlock password is configured through
  `LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD_SHA256` or
  `LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD` in `/LOCAL2/thz501/gatekeeper/.env`.
- Prefer the SHA256 variable. Do not add the plaintext admin password to Git,
  Georgia's manual, notification emails, or public docs.
- Unlock state is stored only in Streamlit session state:
  `llm_audit_editor_unlocked`.
- A successful unlock makes `dashboard_read_only()` return `False` for that
  browser session, so Weekly Run Setup and Manual Review apply controls become
  available where the page allows them.

## 4. Core Commands

Check status:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
```

Start/reuse owner dashboard:

```bash
bash deploy/nlp3/start_dashboard.sh
```

Start/reuse read-only dashboard:

```bash
bash deploy/nlp3/start_readonly_dashboard.sh
```

Restart both Streamlit services after code or `.env` changes:

```bash
bash deploy/nlp3/restart_streamlit.sh
```

Start/reuse public quick tunnel:

```bash
bash deploy/nlp3/start_tunnel.sh
```

Restart public quick tunnel:

```bash
bash deploy/nlp3/restart_tunnel.sh
```

Restart public quick tunnel without sending an email:

```bash
TUNNEL_NOTIFY=0 bash deploy/nlp3/restart_tunnel.sh
```

Print the current quick-tunnel URL after any restart:

```bash
bash deploy/nlp3/current_tunnel_url.sh
cat logs/current_tunnel_url.txt
```

Send the current quick-tunnel URL email manually:

```bash
bash deploy/nlp3/notify_tunnel_url.sh --force
```

By default, the message goes to:

```text
Georgia.Jenkins@liverpool.ac.uk
thz501@liverpool.ac.uk
```

For a test-only email to Tianhui:

```bash
TUNNEL_NOTIFY_EMAILS=thz501@liverpool.ac.uk bash deploy/nlp3/notify_tunnel_url.sh --force
```

The URL is assigned by Cloudflare quick tunnel and may change whenever
`cloudflared tunnel --url ...` is restarted. A stable hostname requires a named
Cloudflare Tunnel or institutional reverse proxy; see
`deploy/nlp3/NAMED_TUNNEL_SETUP.md`.

Run relevant dashboard tests:

```bash
.venv/bin/python -m compileall app tests
.venv/bin/python -m pytest tests/test_dashboard_answer_explorer.py tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_annotation.py tests/test_dashboard_ui_contract.py -q
```

Latest targeted server test on 2026-06-28:

```text
.venv/bin/python -m pytest tests/test_dashboard_read_only.py tests/test_dashboard_job_runner.py tests/test_dashboard_annotation.py -q -> 10 passed
.venv/bin/python -m compileall app tests after mobile-navigation fix -> passed
.venv/bin/python -m pytest tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py -q after mobile-navigation fix -> 9 passed
.venv/bin/python -m compileall app tests after Weekly Run Setup previous-baseline fix -> passed
.venv/bin/python -m pytest tests/test_dashboard_pipeline_runner.py tests/test_dashboard_ui_contract.py -q after Weekly Run Setup previous-baseline fix -> 11 passed
.venv/bin/python provider import smoke after provider-SDK repair -> `perplexity`, `openai`, `anthropic`, `google.generativeai`, `google.genai`, and `src.wrapper.PROVIDERS` imported successfully
.venv/bin/python -m pytest tests/test_provider_config.py tests/test_dashboard_pipeline_runner.py -q after provider-SDK repair -> 14 passed, 1 warning
.venv/bin/python scripts/run_weekly_academic_pipeline.py --week-date 2026-06-28 --plan-only --compare-previous outputs/academic_value_simulation_2026-06-24 --previous-label 2026-06-24 --current-label 2026-06-28 --force after provider-SDK repair -> passed
.venv/bin/python -m pip check after provider-SDK repair -> no broken requirements
.venv/bin/python -m compileall src scripts tests after cost-estimation fallback repair -> passed
.venv/bin/python -m pytest tests/test_pricing.py tests/test_provider_config.py tests/test_dashboard_pipeline_runner.py -q after cost-estimation fallback repair -> 21 passed, 1 warning
.venv/bin/python scripts/estimate_batch_cost.py --all --provider perplexity openai gemini anthropic --repeat 3 --profile official_week1_2026_06_09 --max-cost 1000 after cost-estimation fallback repair -> passed, estimated `$47.70`, warned that historical raw runs were unavailable and official profile costs were used
.venv/bin/python scripts/run_weekly_academic_pipeline.py --week-date 2026-06-28 --plan-only --compare-previous outputs/academic_value_simulation_2026-06-24 --previous-label 2026-06-24 --current-label 2026-06-28 --force after cost-estimation fallback repair -> passed
.venv/bin/python -m compileall app tests after job-lock/cancel UI repair -> passed
.venv/bin/python -m pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_ui_contract.py -q after job-lock/cancel UI repair -> 15 passed
Local Answer Explorer validation before nlp3 deployment -> `python -m compileall app tests` passed; `python -m pytest tests/test_dashboard_answer_explorer.py tests/test_dashboard_ui_contract.py -q` returned 11 passed; 2026-06-24 package load smoke returned 1200 answer runs and repeats 1-4
Remote Answer Explorer deployment -> `.venv/bin/python -m compileall app tests` passed; `.venv/bin/python -m pytest tests/test_dashboard_answer_explorer.py tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py tests/test_dashboard_job_runner.py -q` returned 23 passed; public `/Answer_Explorer` smoke confirmed filters, answer runs, saved answer text, cited/searched source tabs, and no-snapshot note
PostgreSQL old-week raw import -> local and nlp3 `compileall src scripts tests` passed; local and nlp3 `pytest tests/test_import_raw_runs_to_db.py tests/test_storage_db.py -q` returned 4 passed. `scripts/import_raw_runs_to_db.py --dry-run` found 4001 old-week provider response JSON files; the actual import completed with `imported=4001 failed=0`. DB counts after import: `runs=3955`, `answers=3955`, `raw_responses=3955`, `source_occurrences=66963`, provider counts Anthropic 1030, Gemini 975, OpenAI 975, Perplexity 975.
Source-category backfill repair -> Answer Explorer and DB raw import now use `domains.yaml` fallback classification for raw source rows missing category fields. Local and nlp3 `compileall src app tests` passed; local and nlp3 `pytest tests/test_storage_db.py tests/test_dashboard_answer_explorer.py tests/test_import_raw_runs_to_db.py -q` returned 8 passed. Old-week raw import was rerun on nlp3 and now reports `source_documents=15679`, `source_enrichments=15679`, `source_occurrence_enrichments=66963`, `occurrences_without_enrichment=0`; `gov.uk` verifies as `government` for 5532 source occurrences. Streamlit restarted to owner PID `2087634` and read-only PID `2087649`; active live job `20260628_165237_aa674552` survived.
Local PostgreSQL transfer -> remote backup created at `outputs/db_backups/pre_local_db_transfer_20260628T200630Z.dump`; local DB exported through JSONL/GZip bundles because local uses pgvector `vector` columns while nlp3 uses `double precision[]` arrays and run IDs differ. Transfer scripts: `scripts/export_db_transfer_bundle.py`, `scripts/import_db_transfer_bundle.py`, `scripts/export_relational_runs_bundle.py`, and `scripts/import_relational_runs_bundle.py`. Final nlp3 counts: `runs=4256`, `answers=4256`, `raw_responses=4256`, `searched_sources=57680`, `cited_sources=17486`, `source_occurrences=75159`, `source_documents=17646`, `source_enrichments=17646`, `source_occurrence_enrichments=75159`, `metrics_run=600`, `missing_occurrence_enrichment=0`. Local and nlp3 transfer-script SHA256 hashes matched. Local DB had no populated embeddings/Faithful-Diversity DB rows (`embedding_cache=0`, `source_relevance_metrics=0`, `source_pool_metrics=0`, `source_selection_metrics=0`).
```

Check public URL from Windows:

```powershell
Invoke-WebRequest -UseBasicParsing https://conditions-fighter-differential-imposed.trycloudflare.com/_stcore/health -TimeoutSec 20
```

## 5. Deployment Method For Future Code Changes

Preferred flow:

1. Edit local files in `D:\current\wrapper_demo`.
2. Run local compile/tests.
3. Copy only changed files to the exact remote target path.
4. Run remote compile/tests.
5. Restart Streamlit only if app code, `.env`, or dependencies changed.
6. Leave services running.
7. Verify health and public URL.
8. Update handoff docs if state changed.

Example for dashboard Python changes:

```powershell
scp app/dashboard_lib/job_runner.py nlp3:/LOCAL2/thz501/gatekeeper/app/dashboard_lib/job_runner.py
scp app/pages/1_Weekly_Run_Setup.py app/pages/7_Manual_Review.py nlp3:/LOCAL2/thz501/gatekeeper/app/pages/
ssh nlp3 "cd /LOCAL2/thz501/gatekeeper && .venv/bin/python -m compileall app tests"
ssh nlp3 "cd /LOCAL2/thz501/gatekeeper && .venv/bin/python -m pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_annotation.py tests/test_dashboard_ui_contract.py -q"
ssh nlp3 "cd /LOCAL2/thz501/gatekeeper && bash deploy/nlp3/restart_streamlit.sh"
```

Example for docs only:

```powershell
scp docs/CODEX_PROJECT_HANDOFF.md docs/CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md docs/CODEX_NLP3_OPERATIONS_RUNBOOK.md docs/GEORGIA_DASHBOARD_USER_MANUAL.md nlp3:/LOCAL2/thz501/gatekeeper/docs/
```

Important scp trap:

- Do not use a made-up remote directory like `_sync_tmp...` as the target unless
  you intentionally want a temporary folder.
- Several earlier commands accidentally copied files into `_sync_tmp...`.
  The fix was to copy files again to their exact target directories and remove
  the temporary folder.

## 6. Read-Only Versus Owner Dashboard

Owner dashboard:

```text
port 8501
can start jobs
can apply domains.yaml updates
should remain SSH/local-only
```

Read-only dashboard:

```text
port 8502
LLM_AUDIT_DASHBOARD_READ_ONLY=1
can browse packages, filters, and charts
cannot download files, upload files, or export Plotly chart images until Admin unlock succeeds
cannot start jobs until Admin unlock succeeds for the current browser session
cannot write domains.yaml until Admin unlock succeeds for the current browser session
public quick tunnel should point here
```

Backend guards:

- `app/dashboard_lib/access_mode.py`
- `app/dashboard_lib/job_runner.py`
- `app/dashboard_lib/annotation.py`

Admin unlock is intentionally session-scoped. If the user wants editor controls
through the public link, use the sidebar unlock on the `8502` dashboard instead
of retargeting the public tunnel to `8501`.

Do not expose port 8501 publicly unless explicit authentication is added later
or the user intentionally accepts the risk.

## 7. Dashboard UI State

Weekly Run Setup now includes:

- Clear run mode explanation:
  - `plan-only`: validate setup and show planned commands.
  - `report-only`: rebuild artifacts from existing outputs.
  - `run-live`: collect fresh provider responses and spend provider credits.
- Clear previous-baseline package explanation:
  - one earlier weekly package used as baseline for week-over-week package-generation outputs.
  - this is not the N-week analysis selector; N-week comparison remains on the Weekly Comparison page.
  - candidates are based on the target Week date, not on the sidebar-selected package.
- Four API key password inputs:
  - OpenAI -> `OPENAI_API_KEY`
  - Anthropic -> `ANTHROPIC_API_KEY`
  - Gemini / Google -> `GEMINI_API_KEY` and `GOOGLE_API_KEY`
  - Perplexity -> `PERPLEXITY_API_KEY`
- Running-job lock:
  - If any dashboard job is `queued` or `running`, all run setup controls and
    the `Start weekly job` button are disabled.
  - New jobs are started in a separate process group.
  - `Cancel running job` terminates the recorded wrapper/child process tree
    where possible and marks the job `cancelled`.
  - In read-only viewer mode the cancel button stays disabled until Admin
    unlock succeeds for that browser session.
- Terminal-style job logs render in the fixed-height `.audit-log-box` scroll
  area so long logs do not expand the page indefinitely.
- `app/dashboard_lib/ui.py::format_log_text()` splits wrapped provider progress
  markers such as `[42/900]`, `Warning:`, `PARTIAL (...)`, and `FAILED (...)`
  before rendering, so the browser log box should not collapse the job stream
  into one unreadable line.
- Read-only warning plus sidebar Admin unlock. Before unlock, job buttons and
  write paths remain disabled. After unlock, editor controls are enabled only
  for that browser session.

Global UI notes:

- The large Streamlit top white header is hidden in shared CSS in
  `app/dashboard_lib/ui.py`.
- Do not reintroduce the default header by moving page setup out of
  `configure_page()`.
- Phone-width views must show the custom `Pages` navigation row near the top of
  each page. If a mobile screenshot lacks page navigation, inspect
  `.audit-mobile-nav` in `app/dashboard_lib/ui.py` before changing individual
  Streamlit page files.

Answer Explorer now includes:

- topic, framing, question, provider, repeat, and status filters;
- one row per saved provider answer run with an `Open` action;
- selected answer text exactly as stored in the raw JSON artifact;
- cited and searched source cards with title, website/domain, URL, snippet or
  cited text, role, rank, category/publisher where available;
- an explicit "no captured snapshot image" message for current packages,
  because source webpage screenshot artifacts are not currently generated;
- editor-mode metadata CSV and answer/source JSONL downloads through
  `render_download_button`, disabled automatically in viewer mode.

Answer Explorer data dependency:

- The page opens raw provider JSON files referenced by `outputs/batches/*.json`.
- The historical raw directories needed by the three baseline packages are now
  present on nlp3: `outputs/2026-06-07`, `outputs/2026-06-08`,
  `outputs/2026-06-09`, `outputs/2026-06-15`, `outputs/2026-06-16`,
  `outputs/2026-06-17`, `outputs/2026-06-24`, `outputs/2026-06-25`, and
  `outputs/2026-06-26`.
- Do not delete those directories during cleanup unless Answer Explorer is
  changed to read answer text from packaged artifacts instead.

PostgreSQL raw-response import:

- Use `scripts/import_raw_runs_to_db.py` for response backfills. It imports
  only files matching `*__*__attempt*.json`, so report or summary JSON files in
  date folders are skipped.
- Old baseline weeks are already imported into PostgreSQL from
  2026-06-07/08/09, 2026-06-15/16/17, and 2026-06-24/25.
- Current counts after the local PostgreSQL transfer are `runs=4256`,
  `answers=4256`, `raw_responses=4256`, `searched_sources=57680`,
  `cited_sources=17486`, and `source_occurrences=75159`.
- Current enrichment counts after local transfer are
  `source_documents=17646`, `source_enrichments=17646`, and
  `source_occurrence_enrichments=75159`; every source occurrence has a matching
  occurrence enrichment row.
- Current run-level source diversity metrics count is `metrics_run=600`.
- Local DB inspection showed no populated embedding cache or Faithful/Diversity
  DB metric rows: `embedding_cache=0`, `source_relevance_metrics=0`,
  `source_pool_metrics=0`, `source_selection_metrics=0`.
- The import uses local registry classification only. It does not fetch webpages
  and does not call provider APIs. `gov.uk` is verified as category
  `government`.
- The 4001 candidate response files produced 3955 DB runs because duplicate or
  continued files that share `(query_id, provider, attempt_no)` update the same
  run instead of creating duplicate rows.
- Do not import the active 2026-06-28 live run until it finishes writing its
  raw JSON and package artifacts.

Command used for old-week import:

```bash
.venv/bin/python scripts/import_raw_runs_to_db.py \
  --date 2026-06-07 --date 2026-06-08 --date 2026-06-09 \
  --date 2026-06-15 --date 2026-06-16 --date 2026-06-17 \
  --date 2026-06-24 --date 2026-06-25 --date 2026-06-26 \
  --progress-every 250
```

Manual Review now includes:

- primary combined `unknown_domains_for_review.csv` workflow;
- visible example annotation rows;
- editor-mode downloadable `example_unknown_domains_annotation.csv`;
- upload instructions near the validator;
- validation and preview before any apply;
- timestamped `domains.yaml` backup before writes;
- read-only viewer mode blocks downloads, uploads, validation-by-upload, and apply until Admin unlock succeeds.

## 8. Important Directories

```text
app/
```

Streamlit app and dashboard helpers.

```text
src/
```

Core provider, storage, parsing, database, and metrics code.

```text
scripts/
```

Batch, package, report, and weekly pipeline commands.

```text
outputs/academic_value_simulation_2026-06-08_2026-06-09/
outputs/academic_value_simulation_2026-06-15/
outputs/academic_value_simulation_2026-06-24/
```

Dashboard-ready weekly packages.

```text
outputs/batches/
```

Batch manifests and provider output references.

```text
outputs/dashboard_jobs/
```

Dashboard-started background job JSON/log records.

```text
outputs/dashboard_runtime/
```

Streamlit PID/log files.

```text
outputs/human_annotation/
```

Manual review guides and examples.

```text
deploy/nlp3/
```

Deployment scripts and server access docs.

```text
db/postgres/
```

PostgreSQL data directory. Do not delete.

## 9. Package And Parity Verification

The dashboard is package-first. It should not require PostgreSQL to view the
three weekly packages.

Current refreshed packages:

```text
outputs/academic_value_simulation_2026-06-08_2026-06-09
outputs/academic_value_simulation_2026-06-15
outputs/academic_value_simulation_2026-06-24
```

Recent package loader counts:

```text
2026-06-07 to 2026-06-13 -> 4 reports, 46 charts, 43 data files, 5 review inputs
2026-06-14 to 2026-06-20 -> 5 reports, 53 charts, 50 data files, 5 review inputs
2026-06-21 to 2026-06-27 -> 5 reports, 53 charts, 50 data files, 5 review inputs
```

The dashboard labels packages by the Sunday-to-Saturday calendar week
containing the package anchor date. `2026-06-24` belongs to `2026-06-21 to
2026-06-27`; `2026-06-28` starts `2026-06-28 to 2026-07-04`.
Pipeline commands still use the anchor date for `--week-date`, so rerunning the
existing 2026-06-24 package should use `--week-date 2026-06-24`, not
`--week-date 2026-06-21`. A new run for 2026-06-28 starts the next displayed
period.

Latest local/remote parity check, 2026-06-28:

```text
Stable files compared: 605
Missing/extra/content diffs: 0/0/0
Webpage parity before Answer Explorer: local read-only 8503 and public tunnel visible text matched on Home plus the original seven page files
After mobile-navigation deployment: owner PID 824711, read-only PID 824725, cloudflared PID 1370525, PostgreSQL PID 913310
Public phone-width smoke: `.audit-mobile-nav` visible; `Review` opened `/Manual_Review`; stale sidebar-only unlock wording absent
After Weekly Run Setup previous-baseline deployment: owner PID 993028, read-only PID 993038, cloudflared PID 1370525, PostgreSQL PID 913310
Public Weekly Run Setup smoke: target period `2026-06-28 to 2026-07-04`; previous baseline default `2026-06-21 to 2026-06-27 [academic_value_simulation_2026-06-24]`; N-week clarification visible
After provider-SDK repair: Streamlit owner PID 993028 and read-only PID 993038 still healthy; cloudflared PID 1370525 still targets 127.0.0.1:8502; PostgreSQL PID 913310 still healthy
After cost-estimation fallback repair: no partial 2026-06-28 artifacts were present at `outputs/batches/phase3-2026-06-28-1.json`, `outputs/batches/phase3-2026-06-28-2.json`, or `outputs/academic_value_simulation_2026-06-28`; the next dashboard live submission can start cleanly
After job-lock/cancel UI deployment: Streamlit owner PID 1176884 and read-only PID 1176899 are healthy; active live job `20260628_165237_aa674552` survived the Streamlit restart and remained running; public Weekly Run Setup smoke showed duplicate-start lock, disabled start button, read-only-disabled cancel button, and fixed-height scrollable log box
After Answer Explorer deployment: Streamlit owner PID 1481429 and read-only PID 1481440 are healthy; active live job `20260628_165237_aa674552` survived Streamlit restarts and continued beyond `[207/900]`; public `/Answer_Explorer` showed filters, `Go` answer-run buttons, saved answer text, cited/searched source tabs, read-only viewer mode, and no-snapshot note after historical raw JSON directories were synced
After Answer Explorer category repair: Streamlit owner PID 2087634 and read-only PID 2087649 are healthy; active live job `20260628_165237_aa674552` survived and continued beyond `[508/900]`; Answer Explorer loader returned a GOV.UK source card as `gov.uk government`; PostgreSQL verification returned `gov.uk government 5532` and `occurrences_without_enrichment 0`
After local PostgreSQL transfer: Streamlit owner PID 2087634 and read-only PID 2087649 remained healthy; active live job `20260628_165237_aa674552` survived and continued beyond `[615/900]`; nlp3 DB has `runs=4256`, `source_occurrences=75159`, `source_occurrence_enrichments=75159`, `metrics_run=600`, `missing_occurrence_enrichment=0`
```

The file scope covers app, src, scripts, tests, deploy, docs, config, root
config/schema files, the three dashboard packages, selected batch manifests,
and the human annotation package. Runtime logs, pid files, dashboard job state,
caches, `.venv`, and PostgreSQL data are intentionally excluded. If you edit
code or deploy files, recompute the manifest before claiming the server matches
local.

## 10. PostgreSQL Caveats

PostgreSQL is installed in user space under `.venv`.

The conda PostgreSQL build does not include pgvector. The active local and
remote schema is the compatibility version:

```text
vector(384) -> double precision[]
```

Original schema is preserved as:

```text
schema_pgvector_original.sql
```

Ordinary tables work. DB embedding-cache write paths that explicitly cast to
`::vector` still need pgvector or a compatibility patch before full DB vector
cache use.

Dashboard v2 remains file/package-first and does not need PostgreSQL just to
view packages.

## 11. Public Access State

Working now:

- Cloudflare quick tunnel -> read-only Streamlit `127.0.0.1:8502`.
- Collaborator SSH local tunnel to `127.0.0.1:8502`.
- Quick-tunnel URL helper -> `bash deploy/nlp3/current_tunnel_url.sh`.
- Quick-tunnel email notification -> `bash deploy/nlp3/notify_tunnel_url.sh --force`.

Not working from user-space:

- fixed direct inbound public IP/port;
- `ssh1.csc.liv.ac.uk:8501`;
- observed public IP `138.253.184.201:8501`.

Docs for access work:

```text
deploy/nlp3/ACCESS_MATRIX.md
deploy/nlp3/SSH_TUNNEL_ACCESS.md
deploy/nlp3/PUBLIC_ACCESS_REQUEST.md
```

Use `PUBLIC_ACCESS_REQUEST.md` when asking IT/admins for stable production
public access.

## 12. Troubleshooting Checklist

If public URL fails:

1. Check `bash deploy/nlp3/status.sh`.
2. If 8501/8502 are healthy but public URL fails, run:

```bash
bash deploy/nlp3/restart_tunnel.sh
```

3. Copy the new quick-tunnel URL from status output, or print it with:

```bash
bash deploy/nlp3/current_tunnel_url.sh
```

4. If the restart produced a new URL and notification did not send, run:

```bash
bash deploy/nlp3/notify_tunnel_url.sh --force
```

If Streamlit fails:

```bash
tail -100 outputs/dashboard_runtime/streamlit_8501.err.log
tail -100 outputs/dashboard_runtime/streamlit_readonly_8502.err.log
bash deploy/nlp3/restart_streamlit.sh
```

If the UI is visible but action buttons are disabled:

- Check whether the sidebar says "Read-only viewer mode".
- Use the sidebar Admin unlock if editor controls are needed.
- If unlock is unavailable, check that an admin password/hash is configured in
  `.env` and restart Streamlit.

If PostgreSQL fails:

```bash
.venv/bin/pg_ctl -D db/postgres status
.venv/bin/pg_ctl -D db/postgres -l logs/postgres.log start
tail -100 logs/postgres.log
```

If a dashboard job fails:

```bash
ls -lt outputs/dashboard_jobs | head -20
tail -100 outputs/dashboard_jobs/JOB_ID.log
cat outputs/dashboard_jobs/JOB_ID.json
```

If a refreshed package does not appear:

- Refresh browser first.
- Then restart Streamlit because package discovery is cached:

```bash
bash deploy/nlp3/restart_streamlit.sh
```

## 13. Git And Docs Notes

The repo ignores `docs/`:

```text
.gitignore: docs/
```

So important handoff docs may not appear in `git status`, even when changed.
Always verify actual file existence and sync to nlp3.

Useful local checks:

```powershell
Test-Path docs\CODEX_PROJECT_HANDOFF.md
Test-Path docs\CODEX_NLP3_OPERATIONS_RUNBOOK.md
Get-FileHash docs\CODEX_PROJECT_HANDOFF.md -Algorithm SHA256
```

Remote checks:

```bash
cd /LOCAL2/thz501/gatekeeper
ls -l docs/CODEX_NLP3_OPERATIONS_RUNBOOK.md
sha256sum docs/CODEX_NLP3_OPERATIONS_RUNBOOK.md
```

## 14. Things Future Codex Should Not Do Casually

- Do not stop Streamlit unless code/config/dependency changes require it.
- Do not expose 8501 publicly by default.
- Do not copy API key values into docs or logs.
- Do not delete `db/postgres/`.
- Do not delete weekly package directories without a backup.
- Do not claim fixed public access is complete unless direct evidence proves it.
- Do not run `git reset --hard` or revert user changes.
- Do not rely on `git status` for docs, because `docs/` is ignored.

## 15. Final Known Good Commands

### 15.1 Latest Viewer-Mode Export-Lock Validation

Run completed on 2026-06-28 after changing read-only viewer mode to browse-only:

```text
Local Windows compileall app/tests -> passed
Local Windows dashboard suite -> 34 passed
nlp3 compileall app/tests -> passed
nlp3 dashboard suite -> 34 passed
```

Dashboard suite command:

```bash
.venv/bin/python -m pytest tests/test_dashboard_read_only.py tests/test_dashboard_ui_contract.py tests/test_dashboard_job_runner.py tests/test_dashboard_annotation.py tests/test_dashboard_comparison.py tests/test_dashboard_package_loader.py tests/test_dashboard_pipeline_runner.py -q
```

Public read-only smoke through the current trycloudflare URL:

```text
Manual Review displayed read-only/export-disabled notices, rendered no file input, and all dashboard Download buttons were disabled.
Weekly Comparison Plotly modebars had no Download/PNG/Image export button.
Weekly Run Setup kept Start weekly job and Cancel running job disabled while the active job was running in viewer mode.
```

### 15.2 Latest Log-Wrapping Validation

Run completed on 2026-06-28 after improving the Weekly Run Setup log box:

```text
Local Windows compileall app/tests -> passed
Local Windows tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py -> 14 passed
nlp3 compileall app/tests -> passed
nlp3 tests/test_dashboard_ui_contract.py tests/test_dashboard_read_only.py -> 14 passed
Public Weekly Run Setup smoke -> `.audit-log-box` contained real line breaks before `[n/900]`, `Warning:`, and `PARTIAL (...)`; active job survived Streamlit restart
```

From nlp3:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
bash deploy/nlp3/current_tunnel_url.sh
.venv/bin/python -m compileall app tests
.venv/bin/python -m pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_annotation.py tests/test_dashboard_ui_contract.py -q
```

From Windows:

```powershell
Invoke-WebRequest -UseBasicParsing https://conditions-fighter-differential-imposed.trycloudflare.com/_stcore/health -TimeoutSec 20
```

Expected:

```text
ok
```
