# nlp3 Gatekeeper CS Collaborator Maintenance Manual

Last updated: 2026-06-27

Audience: a technical collaborator who can log in to `nlp3`, can access
`/LOCAL2/thz501/gatekeeper`, and may need to restart services, rerun weekly
jobs, inspect logs, or maintain the database.

Treat this document as private. It contains operational details and database
credentials.

## 1. Current System Summary

Project path on `nlp3`:

```text
/LOCAL2/thz501/gatekeeper
```

Active services:

```text
Owner/write-capable Streamlit: 127.0.0.1:8501
Read-only Streamlit:          127.0.0.1:8502
Cloudflare quick tunnel:      points to 127.0.0.1:8502
PostgreSQL:                   127.0.0.1:55432
```

Current temporary public review URL:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

The public URL is a Cloudflare quick tunnel, not a permanent production URL. If
the tunnel process restarts, the URL may change. The owner dashboard on port
`8501` should remain local or SSH-only because it can start jobs and apply
manual review changes.

After any tunnel restart, read the current URL with:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/current_tunnel_url.sh
```

The same value is cached in:

```text
logs/current_tunnel_url.txt
```

Tunnel starts/restarts also email the current public dashboard URL to
`Georgia.Jenkins@liverpool.ac.uk` and `thz501@liverpool.ac.uk`. The email is
written as a short collaborator-facing note and does not include local-only
addresses such as `127.0.0.1:8502`. To send the current URL manually:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/notify_tunnel_url.sh --force
```

Keep both Streamlit services running unless code, `.env`, Python dependencies,
or dashboard packages change in a way that requires a restart.

## 2. Access And Credentials

### 2.1 Linux Login

No Linux account password is stored in this repository.

Use your own approved `nlp3` account or the approved project owner account
access method.

Typical login:

```bash
ssh nlp3
```

If the institutional jump host is required:

```bash
ssh -J YOUR_USER@ssh1.csc.liv.ac.uk YOUR_USER@nlp3
```

After login:

```bash
cd /LOCAL2/thz501/gatekeeper
```

### 2.2 PostgreSQL

PostgreSQL runs as a user-space local service. It is not exposed through the
public dashboard URL.

```text
host:     127.0.0.1
port:     55432
database: gatekeeper
user:     thz501
password: <stored in /LOCAL2/thz501/gatekeeper/.env; do not commit plaintext>
```

Connection test:

```bash
cd /LOCAL2/thz501/gatekeeper
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env> .venv/bin/psql -h 127.0.0.1 -p 55432 -U thz501 -d gatekeeper -c "select current_user, current_database();"
```

List tables and views:

```bash
PGPASSWORD=<read-from-/LOCAL2/thz501/gatekeeper/.env> .venv/bin/psql -h 127.0.0.1 -p 55432 -U thz501 -d gatekeeper -c "\dt+"
```

The current deployment check reported 24 public database objects.

The old baseline provider response JSON has also been imported into the
database. Current content counts after the 2026-06-28 backfill:

```text
runs:                         4256
answers:                      4256
raw_responses:                4256
searched_sources:             57680
cited_sources:                17486
source_occurrences:           75159
source_documents:             17646
source_enrichments:           17646
source_occurrence_enrichments: 75159
metrics_run:                  600
```

Use this command to check those counts:

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python -c "exec('from src.db import get_conn\nconn=get_conn()\ncur=conn.cursor()\nfor table in [\"runs\",\"answers\",\"raw_responses\",\"source_occurrences\"]:\n    cur.execute(\"select count(1) from \" + table)\n    print(table, cur.fetchone()[0])\nconn.close()')"
```

Use `scripts/import_raw_runs_to_db.py` for future raw-response imports. It only
imports provider response files matching `*__*__attempt*.json`, so it avoids
report or summary JSON files in the same `outputs/YYYY-MM-DD` folders. It also
fills source category enrichment tables from `domains.yaml` without fetching
webpages or calling provider APIs. For example, `gov.uk` should verify as
category `government`.

The local historical PostgreSQL database was also transferred to nlp3 with
JSONL/GZip transfer bundles. A safety backup was created first:

```text
outputs/db_backups/pre_local_db_transfer_20260628T200630Z.dump
```

The transfer found no populated embedding cache rows and no populated
Faithful/Diversity DB metric rows. Those dashboard views still read the
generated package CSV/Markdown artifacts unless DB persistence is explicitly
added later.

Do not import the active 2026-06-28 run until the background provider job has
finished writing all raw JSON files and package artifacts.

Note: the local PostgreSQL configuration may allow trusted loopback
authentication. The role password is still set, and it is the password to use
if password enforcement is enabled later.

### 2.3 Provider API Keys

Provider API keys are not committed to Git.

The Weekly Run Setup dashboard page has four optional password fields:

```text
OPENAI_API_KEY
ANTHROPIC_API_KEY
GEMINI_API_KEY / GOOGLE_API_KEY
PERPLEXITY_API_KEY
```

Behavior:

- If a field is filled, that key is passed only to the selected background job.
- If a field is blank, the job inherits the server-side key from the Streamlit
  process environment or `.env`.
- UI-entered keys are not written to `.env`, job JSON, or job logs.

To change permanent server defaults:

```bash
cd /LOCAL2/thz501/gatekeeper
nano .env
```

Then restart Streamlit:

```bash
bash deploy/nlp3/restart_streamlit.sh
```

## 3. Daily Status Check

Run:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
```

Healthy output should include:

```text
Owner Streamlit health: ok
Read-only Streamlit health: ok
Database table count: 24
```

It should also print the current Cloudflare quick-tunnel URL.

## 4. Start, Stop, Restart

Start services after a machine reboot:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_dashboard.sh
bash deploy/nlp3/start_readonly_dashboard.sh
bash deploy/nlp3/start_tunnel.sh
bash deploy/nlp3/status.sh
```

Restart both Streamlit dashboards after code, `.env`, or dependency changes:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
```

Stop Streamlit only:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/stop_streamlit.sh
```

Restart only the public tunnel:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_tunnel.sh
```

Use this when local Streamlit health is fine but the public URL is no longer
reachable.

Then copy the new URL from the final status output, or run:

```bash
bash deploy/nlp3/current_tunnel_url.sh
```

The restart also sends an email notification by default. To disable email for a
single restart:

```bash
TUNNEL_NOTIFY=0 bash deploy/nlp3/restart_tunnel.sh
```

## 5. Log Files

Streamlit runtime logs:

```text
outputs/dashboard_runtime/streamlit_8501.out.log
outputs/dashboard_runtime/streamlit_8501.err.log
outputs/dashboard_runtime/streamlit_readonly_8502.out.log
outputs/dashboard_runtime/streamlit_readonly_8502.err.log
```

Cloudflare tunnel log:

```text
logs/cloudflared.log
```

PostgreSQL log:

```text
logs/postgres.log
```

Weekly dashboard job records:

```text
outputs/dashboard_jobs/<job_id>.json
outputs/dashboard_jobs/<job_id>.log
```

Common log commands:

```bash
tail -80 outputs/dashboard_runtime/streamlit_8501.err.log
tail -80 outputs/dashboard_runtime/streamlit_readonly_8502.err.log
tail -80 logs/cloudflared.log
tail -80 logs/postgres.log
```

## 6. Directory Map

```text
app/
```

Streamlit dashboard. `app/Home.py` is the entry point. Active pages are under
`app/pages/`. Package-first dashboard helpers are under `app/dashboard_lib/`.

```text
src/
```

Core implementation for providers, storage, source parsing, enrichment, and
metrics.

```text
scripts/
```

Command-line runners for weekly jobs, academic-value packages, reports,
enrichment, and validation.

```text
outputs/academic_value_simulation_2026-06-08_2026-06-09/
outputs/academic_value_simulation_2026-06-15/
outputs/academic_value_simulation_2026-06-24/
```

Refreshed dashboard packages. Each package is a self-contained artifact bundle:

```text
manifest.json     package contract read by the dashboard
reports/          generated Markdown reports
charts/           generated PNG charts
data/             generated CSV tables
*.csv             package-level review/input files
```

```text
outputs/batches/
```

Batch manifests and raw batch output references.

```text
outputs/dashboard_jobs/
```

Background jobs started from Weekly Run Setup. Contains status JSON and logs.
Provider API key values must never be stored here.

```text
outputs/dashboard_runtime/
```

Streamlit process IDs and runtime logs.

```text
outputs/human_annotation/
```

Manual annotation support files and examples.

```text
db/postgres/
```

PostgreSQL data directory. Do not delete this directory.

```text
deploy/nlp3/
```

Deployment scripts, access matrix, public access notes, and PostgreSQL
connection notes.

```text
docs/
```

Project handoff, dashboard requirements, maintenance manuals, and screenshot
guides.

## 7. Rerun A Weekly Package

Preferred method: use the owner dashboard at `127.0.0.1:8501` through SSH/local
access and open the `Weekly Run Setup` page.

Fields:

```text
Week date
```

The target week to build, for example `2026/06/24`.

```text
Run mode
```

`plan-only` validates the plan and command chain without provider collection.
`report-only` rebuilds reports, charts, CSVs, comparisons, and dashboard
packages from existing batch outputs. `run-live` collects fresh provider
responses and can spend provider credits.

```text
Previous baseline package
```

One earlier weekly package used as the baseline for week-over-week outputs
generated for the new package. The list is based on `Week date`, not on the
package selected in the sidebar. Choose `None` only when building a standalone
package. N-week analysis is on the `Weekly Comparison` page, not in this setup
control.

```text
Provider API keys
```

Optional per-job overrides. Leave blank to use server-side defaults.

Do not run `run-live` unless the provider keys, budget, and weekly run plan are
ready.

Weekly Run Setup prevents duplicate starts. If any dashboard job is `queued` or
`running`, the setup controls and `Start weekly job` button are disabled. Use
`Cancel running job` only when the active job is clearly stuck or was submitted
by mistake; it attempts to terminate the recorded background process tree and
marks the job `cancelled`. Long terminal output is shown inside a fixed-height
scrollable log box.

### Manual Commands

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

### Do You Need To Restart Streamlit After A Weekly Run?

Usually no. The job runs in the background while Streamlit remains online.

After the job finishes:

1. Refresh the browser page.
2. If the new package does not appear, restart Streamlit because package
   discovery may be cached:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
```

## 8. Manual Review And `domains.yaml`

Georgia or another reviewer should normally work with:

```text
unknown_domains_for_review.csv
```

The `Manual Review` page also shows an example annotation table and, in editor
mode, provides an example annotation CSV. A valid upload must contain:

```text
domain
```

and at least one action column:

```text
collaborator_category
suggested_category
collaborator_publisher
collaborator_notes
remove
```

Validation happens before any write. Applying changes requires explicit
confirmation and creates a timestamped backup of `domains.yaml`.

The read-only dashboard blocks downloads, uploads, upload validation, and
`domains.yaml` writes until Admin unlock succeeds for that browser session. Use
the owner dashboard or a supervised Admin unlock for authorized file-transfer,
validation, and apply actions.

### Admin Unlock On The Read-Only Public Dashboard

The public quick tunnel can continue pointing to the read-only dashboard on
`127.0.0.1:8502`. The page defaults to viewer mode, but an authorized maintainer
can unlock editor controls in the sidebar:

```text
Admin unlock -> enter admin password -> Unlock editor mode
```

This unlocks write controls only for the current browser session. It enables
weekly job starts and `domains.yaml` apply actions without restarting Streamlit
or changing the public tunnel target.

The server stores only:

```text
LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD_SHA256
```

in `.env`. Do not put the plaintext admin password in Git or docs. To reset the
password, replace that SHA256 value in `.env`, then restart Streamlit:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
```

## 9. Public Access Options

Current option:

```text
Cloudflare quick tunnel -> read-only Streamlit on 127.0.0.1:8502
```

Pros: works from user-space and does not require firewall changes.

Cons: temporary URL can change after restart.

The quick-tunnel URL is not chosen by the Streamlit app. It is assigned by
Cloudflare when `bin/cloudflared tunnel --url http://127.0.0.1:8502` starts.
The deployment scripts save the latest URL to:

```text
logs/current_tunnel_url.txt
```

They also send a notification email by default. Override the recipients for one
restart:

```bash
TUNNEL_NOTIFY_EMAILS="person1@example.com person2@example.com" bash deploy/nlp3/restart_tunnel.sh
```

For collaborators who can log in to `nlp3` but are not the owner account:

1. Ask them to use their own `nlp3` account.
2. Grant or request read permission to `/LOCAL2/thz501/gatekeeper`.
3. Use SSH port forwarding to the read-only dashboard:

```bash
ssh -L 8502:127.0.0.1:8502 YOUR_USER@nlp3
```

Then open:

```text
http://127.0.0.1:8502
```

If a jump host is required:

```bash
ssh -J YOUR_USER@ssh1.csc.liv.ac.uk -L 8502:127.0.0.1:8502 YOUR_USER@nlp3
```

For stable production public access, request one of:

- an institutional reverse proxy to `127.0.0.1:8502`;
- an approved firewall route to the read-only dashboard;
- a managed named Cloudflare tunnel with institution-approved credentials.

Named-tunnel setup notes are in:

```text
deploy/nlp3/NAMED_TUNNEL_SETUP.md
```

## 10. Troubleshooting

### Public URL Down, But Local Service May Be Healthy

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
curl http://127.0.0.1:8502/_stcore/health
bash deploy/nlp3/restart_tunnel.sh
```

### Owner Dashboard Down

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/restart_streamlit.sh
tail -80 outputs/dashboard_runtime/streamlit_8501.err.log
```

### Database Down

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_dashboard.sh
tail -80 logs/postgres.log
```

### Package Not Visible

```bash
cd /LOCAL2/thz501/gatekeeper
find outputs -maxdepth 2 -name manifest.json | sort
bash deploy/nlp3/restart_streamlit.sh
```

### Python Dependency Problem

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python -m compileall src scripts app tests
.venv/bin/python -m pytest tests/test_dashboard_package_loader.py tests/test_dashboard_pipeline_runner.py -q
```

### Embedding Or PyTorch Problem

The remote `.venv` has PyTorch and sentence-transformers installed. Smoke test:

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python - <<'PY'
import torch
from sentence_transformers import SentenceTransformer
print(torch.__version__)
print(torch.cuda.is_available())
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cuda" if torch.cuda.is_available() else "cpu")
print(model.encode(["smoke test"]).shape)
PY
```

## 11. Validation Commands

Run before handing off code changes:

```bash
cd /LOCAL2/thz501/gatekeeper
.venv/bin/python -m compileall src scripts app tests
.venv/bin/python -m pytest -q
bash deploy/nlp3/status.sh
```

Expected baseline from the latest local validation:

```text
compileall passed
pytest: 128 passed, 15 warnings
owner/read-only Streamlit health: ok
database table count: 24
```

## 12. Documentation Index

Main project handoff:

```text
docs/CODEX_PROJECT_HANDOFF.md
```

Dashboard development contract:

```text
docs/CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md
```

Codex operations runbook:

```text
docs/CODEX_NLP3_OPERATIONS_RUNBOOK.md
```

Non-CS dashboard user guide for Georgia:

```text
docs/GEORGIA_DASHBOARD_USER_MANUAL.md
```
