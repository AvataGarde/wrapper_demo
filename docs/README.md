# Documentation Index

Last updated: 2026-06-27

This folder is now organized around active handoff documents first, with older
research/demo notes preserved under `archive/`.

## Start Here

```text
CODEX_PROJECT_HANDOFF.md
```

Current project state, dashboard status, package baseline, validation results,
and next-maintainer notes. Read this first in any new Codex session.

```text
CODEX_DASHBOARD_DEVELOPMENT_INSTRUCTIONS.md
```

Current Streamlit dashboard contract: page behavior, metric explanations,
weekly comparison requirements, manual review workflow, and nlp3 deployment
expectations.

```text
weekly_academic_pipeline.md
```

Short description of the formal weekly orchestration command.

## Operations Manuals

```text
NLP3_CS_COLLABORATOR_MAINTENANCE_MANUAL.md
```

English maintenance manual for a CS collaborator: credentials, PostgreSQL,
service commands, logs, weekly reruns, public-access alternatives, and
troubleshooting.

```text
CODEX_NLP3_OPERATIONS_RUNBOOK.md
```

Codex-facing operations runbook with exact maintenance state, known traps, and
verification expectations.

## Non-CS Dashboard Manual

```text
GEORGIA_DASHBOARD_USER_MANUAL.md
```

English page-by-page dashboard guide for Georgia, including clean numbered
screenshots and explanations of every dashboard page.

Screenshot assets for that guide are stored here:

```text
manual_assets/georgia_dashboard/
manual_assets/georgia_dashboard/numbered/
```

Regenerate the numbered screenshots after recapturing raw dashboard screenshots
with:

```powershell
D:\anaconda3\envs\llmaudit\python.exe docs\manual_assets\georgia_dashboard\annotate_screenshots.py
```

## Archive

```text
archive/background_2026_06/
```

Early project brief, scoping notes, preliminary demo findings, Chinese phase
manual, and roadmap material. These are preserved for reference but are no
longer the active dashboard/operations entry points.

```text
archive/operations_legacy/
```

Superseded operational handover documents kept for historical context.
