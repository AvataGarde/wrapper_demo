# nlp3 Gatekeeper Maintenance Handover Manual

Last updated: 2026-06-27

Supersession note: this general handover is kept for historical context. For
active use, prefer `docs/NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md` for a CS
collaborator and `docs/GEORGIA_DASHBOARD_USER_MANUAL.md` for Georgia's non-CS
dashboard guide.

This is the first maintenance manual for a collaborator who can log in to
`nlp3` and can access the `thz501` project files. It is written for someone who
does not normally maintain servers.

Treat this document as private. It contains database credentials and operational
access details.

## 1. What Is Running

Project path on nlp3:

```text
/LOCAL2/thz501/gatekeeper
```

There are two Streamlit dashboard services:

```text
Owner/write-capable dashboard: 127.0.0.1:8501
Read-only collaborator dashboard: 127.0.0.1:8502
```

The public temporary URL points to the read-only dashboard:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

Important: the public URL is a Cloudflare quick tunnel. It is useful for review,
but it is not a stable production URL. If the tunnel is restarted, the URL can
change.

## 2. Passwords And Credentials

### 2.1 Linux Login

No Linux password is stored in this project.

Current owner access uses SSH:

```text
host: nlp3
user: thZ501 / thz501
project path: /LOCAL2/thz501/gatekeeper
```

If you have your own nlp3 account, log in with your own institutional
credentials or SSH key. Do not share the owner's SSH private key unless this is
approved by the institution.

Typical login:

```bash
ssh nlp3
```

If a jump host is required:

```bash
ssh -J YOUR_USER@ssh1.csc.liv.ac.uk YOUR_USER@nlp3
```

After login, go to the project:

```bash
cd /LOCAL2/thz501/gatekeeper
```

### 2.2 PostgreSQL Database

PostgreSQL runs locally on nlp3. It is not exposed to the public dashboard URL.

```text
host: 127.0.0.1
port: 55432
database: gatekeeper
user: thz501
password: <stored in /LOCAL2/thz501/gatekeeper/.env; do not commit plaintext>
```

The same values are stored in:

```text
/LOCAL2/thz501/gatekeeper/.env
```

Connect to PostgreSQL:

```bash
cd /LOCAL2/thz501/gatekeeper
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env> .venv/bin/psql -h 127.0.0.1 -p 55432 -U thz501 -d gatekeeper
```

Run one simple check:

```bash
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env> .venv/bin/psql -h 127.0.0.1 -p 55432 -U thz501 -d gatekeeper -c "select current_user, current_database();"
```

List tables:

```bash
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env> .venv/bin/psql -h 127.0.0.1 -p 55432 -U thz501 -d gatekeeper -c "\dt"
```

Note: `db/postgres/pg_hba.conf` currently uses local `trust` authentication for
loopback connections. The role password is set, but local password enforcement
would require changing `pg_hba.conf` to `scram-sha-256` or `md5` and reloading
PostgreSQL.

### 2.3 Provider API Keys

Provider API keys are not stored in Git.

The dashboard supports four provider API key fields in Weekly Run Setup:

```text
OPENAI_API_KEY
ANTHROPIC_API_KEY
GEMINI_API_KEY / GOOGLE_API_KEY
PERPLEXITY_API_KEY
```

How the dashboard uses them:

- If a user fills an API key field, that value is used only for that one
  background job.
- If a field is blank, the job uses the server-side default from the running
  environment or `.env`.
- Entered keys are not written to `.env`, dashboard job JSON, or job logs.

If you need permanent server-side default keys, edit `.env` carefully:

```bash
cd /LOCAL2/thz501/gatekeeper
nano .env
```

Add or edit lines like:

```text
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
GEMINI_API_KEY=...
GOOGLE_API_KEY=...
PERPLEXITY_API_KEY=...
```

After changing `.env`, restart Streamlit:

```bash
bash deploy/nlp3/restart_streamlit.sh
```

## 3. Daily Status Check

Most days, this is the only command you need:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
```

Good output should include:

```text
Owner Streamlit health: ok
Read-only Streamlit health: ok
Database table count: 24
```

It should also show the current public quick-tunnel URL.

## 4. Start, Stop, Restart

### 4.1 Start Everything Needed For The Dashboard

Use these if the machine rebooted or the services are not running:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_dashboard.sh
bash deploy/nlp3/start_readonly_dashboard.sh
bash deploy/nlp3/start_tunnel.sh
bash deploy/nlp3/status.sh
```

`start_dashboard.sh` also starts PostgreSQL if it is installed and not running.

### 4.2 Stop Streamlit Only

Use this only for maintenance:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/stop_streamlit.sh
```

This stops both Streamlit dashboards:

```text
8501 owner dashboard
8502 read-only dashboard
```

It does not stop PostgreSQL.

### 4.3 Restart Streamlit After Code Changes

Use this after changing dashboard code, `.env`, or Python dependencies:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
```

This restarts both the owner and read-only dashboards and then prints status.

### 4.4 Restart The Public Tunnel

Use this if the public URL stops working, or if you need a new quick-tunnel URL:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_tunnel.sh
```

Then read the new URL from the status output.

The tunnel should point to the read-only dashboard by default:

```text
http://127.0.0.1:8502
```

Do not expose the owner dashboard publicly unless you intentionally want public
users to have access to job-start and domain-update controls.

## 5. If Streamlit Goes Down

First check status:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
```

If health is not `ok`, restart Streamlit:

```bash
bash deploy/nlp3/restart_streamlit.sh
```

If the public URL is down but local Streamlit health is ok, restart only the
tunnel:

```bash
bash deploy/nlp3/restart_tunnel.sh
```

If it still fails, check logs:

```bash
tail -80 outputs/dashboard_runtime/streamlit_8501.err.log
tail -80 outputs/dashboard_runtime/streamlit_readonly_8502.err.log
tail -80 logs/cloudflared.log
```

## 6. Where Files Are Stored

The important project folders are:

```text
app/
```

Streamlit app code. `app/Home.py` is the entry point. Page files are in
`app/pages/`. Shared dashboard helpers are in `app/dashboard_lib/`.

```text
src/
```

Core Python code for providers, database, source parsing, storage, and metrics.

```text
scripts/
```

Command-line scripts for running batches, refreshing weekly packages, computing
reports, and rebuilding outputs.

```text
outputs/academic_value_simulation_2026-06-08_2026-06-09/
outputs/academic_value_simulation_2026-06-15/
outputs/academic_value_simulation_2026-06-24/
```

The three refreshed weekly dashboard packages. Each package contains:

```text
manifest.json     package contract used by the dashboard
reports/          Markdown reports
charts/           generated PNG charts
data/             generated CSV tables
*.csv             selected package-level review/input files
```

```text
outputs/batches/
```

Batch manifest JSON files and raw batch output references for each collection
run.

```text
outputs/dashboard_jobs/
```

Server-side jobs started from Weekly Run Setup. Each job normally has:

```text
<job_id>.json     status, progress, command metadata, PID, return code
<job_id>.log      terminal-style stdout/stderr log
```

API key values are not stored here.

```text
outputs/dashboard_runtime/
```

Runtime files for Streamlit:

```text
*.pid             process IDs
*.out.log         normal Streamlit output
*.err.log         Streamlit errors and startup messages
```

```text
outputs/human_annotation/
```

Human annotation guides, examples, and support data for manual review.

```text
db/postgres/
```

PostgreSQL data directory. Do not delete this folder.

```text
logs/
```

Server-side logs, especially:

```text
logs/postgres.log
logs/cloudflared.log
logs/cloudflared.pid
```

```text
deploy/nlp3/
```

Deployment scripts and access notes for nlp3.

## 7. Re-Running One Week

You can rerun a week from the dashboard page:

```text
Weekly Run Setup
```

Choose:

```text
Week date              the week to run
Run mode               plan-only / report-only / run-live
Comparison package     previous week used for week-over-week comparison
```

Run modes:

```text
plan-only
```

Checks the plan and command chain. It should not call provider APIs.

```text
report-only
```

Rebuilds reports, charts, CSVs, and package files from existing batch outputs.
It should not collect fresh provider responses.

```text
run-live
```

Collects fresh provider responses. This can spend money or provider credits.
Use this only when API keys and budget are ready.

### Do You Need To Restart Streamlit After Rerunning A Week?

Usually, no restart is needed before starting the weekly job. The job runs in
the background while Streamlit stays up.

After the job finishes:

1. Refresh the browser page.
2. If a new package does not appear, or old counts still appear, restart
   Streamlit because the dashboard package list is cached:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
```

Restart Streamlit after code changes, `.env` changes, dependency changes, or
when refreshed package metadata does not appear in the UI.

## 8. Running Weekly Commands Manually

Prefer the dashboard UI when possible. If you need the terminal, use these
templates.

Plan only:

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python scripts/run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --plan-only --force
```

Report only with previous-week comparison:

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python scripts/run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --report-only --compare-previous outputs/PREVIOUS_PACKAGE_DIRECTORY --previous-label PREVIOUS_LABEL --current-label CURRENT_LABEL --force
```

Example:

```bash
.venv/bin/python scripts/run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --compare-previous outputs/academic_value_simulation_2026-06-15 --previous-label 2026-06-15 --current-label 2026-06-24 --force
```

Live run:

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python scripts/run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --run-live --force
```

Use live run only when provider API keys are configured and the budget is
approved.

## 9. Manual Review Workflow

Open:

```text
Manual Review Workspace
```

Use the primary file:

```text
unknown_domains_for_review.csv
```

The page also provides:

```text
Download example annotation CSV
```

Required upload format:

```text
domain
```

At least one action column is also required:

```text
collaborator_category
suggested_category
collaborator_publisher
collaborator_notes
remove
```

Meaning:

```text
domain                    domain to review
collaborator_category     source category to import into domains.yaml
collaborator_publisher    readable publisher/source name
collaborator_notes        reviewer note
remove                    yes means skip this row from import
```

After upload:

1. Check the validation messages.
2. Preview proposed `domains.yaml` changes.
3. Tick the confirmation checkbox.
4. Click apply.

The dashboard creates a timestamped backup of `domains.yaml` before writing.

Read-only dashboard users can validate and preview, but cannot apply changes.

## 10. Common Problems

### Problem: Public URL Does Not Open

Check local services:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
```

If owner/read-only health is ok but the public URL fails:

```bash
bash deploy/nlp3/restart_tunnel.sh
```

Then copy the new URL from status output.

### Problem: Streamlit Shows An Error Page

Check the error logs:

```bash
tail -100 outputs/dashboard_runtime/streamlit_8501.err.log
tail -100 outputs/dashboard_runtime/streamlit_readonly_8502.err.log
```

Then restart Streamlit:

```bash
bash deploy/nlp3/restart_streamlit.sh
```

### Problem: Database Is Down

Check:

```bash
.venv/bin/pg_ctl -D db/postgres status
```

Start:

```bash
.venv/bin/pg_ctl -D db/postgres -l logs/postgres.log start
```

Stop safely:

```bash
.venv/bin/pg_ctl -D db/postgres stop -m fast
```

### Problem: A Dashboard Job Is Stuck

List latest jobs:

```bash
ls -lt outputs/dashboard_jobs | head -20
```

Open the newest status JSON:

```bash
ls -t outputs/dashboard_jobs/*.json | head -1
```

Then read it:

```bash
cat outputs/dashboard_jobs/JOB_ID.json
```

Read the matching log:

```bash
tail -100 outputs/dashboard_jobs/JOB_ID.log
```

Replace `JOB_ID` with the actual file name before `.json` or `.log`.

If a process is clearly stuck and you understand the risk, find the PID inside
the JSON and stop it:

```bash
kill PID_NUMBER
```

### Problem: New Weekly Package Does Not Show Up

Refresh the browser first.

If it still does not appear:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
```

The dashboard caches package discovery, so a restart is the simplest fix.

## 11. Useful Checks For Administrators

Show current Git/worktree status:

```bash
git status --short
```

Check Python:

```bash
.venv/bin/python --version
```

Check PyTorch/GPU:

```bash
.venv/bin/python - <<'PY'
import torch
print(torch.__version__)
print(torch.cuda.is_available())
print(torch.cuda.device_count())
PY
```

Run dashboard tests:

```bash
.venv/bin/python -m pytest tests/test_dashboard_job_runner.py tests/test_dashboard_read_only.py tests/test_dashboard_annotation.py tests/test_dashboard_ui_contract.py -q
```

Compile app code:

```bash
.venv/bin/python -m compileall app tests
```

Show disk usage:

```bash
du -sh outputs db logs
```

Show the current public quick-tunnel URL:

```bash
grep -aEo 'https://[-a-z0-9]+\.trycloudflare\.com' logs/cloudflared.log | tail -1
```

## 12. What Not To Delete

Do not delete these unless you have a backup and know exactly why:

```text
.env
db/postgres/
outputs/batches/
outputs/academic_value_simulation_*/
outputs/human_annotation/
domains.yaml
schema.sql
schema_pgvector_original.sql
```

Safe-to-regenerate or runtime-only folders:

```text
outputs/dashboard_runtime/
outputs/dashboard_jobs/
logs/cloudflared.log
```

Even for runtime folders, prefer moving or backing up rather than deleting if
you are unsure.

## 13. When To Ask For Help

Ask for help if:

- PostgreSQL will not start.
- A live provider run starts spending unexpectedly.
- `domains.yaml` was updated incorrectly.
- The public URL must become stable under an institutional domain.
- You need to rotate API keys or the PostgreSQL password.
- You see permission errors accessing `/LOCAL2/thz501/gatekeeper`.

For a stable production public URL, use:

```text
deploy/nlp3/PUBLIC_ACCESS_REQUEST.md
```

That file asks IT/admins for a reverse proxy, approved port, or managed named
tunnel to the read-only dashboard.
