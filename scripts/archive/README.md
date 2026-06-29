# Archived Scripts

These scripts are retained for historical reproduction, one-off maintenance, or audit traceability.
They are not part of the current weekly provider -> enrichment -> academic-value report pipeline.

Current weekly work should use:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date YYYY-MM-DD --run-live
```

Archived scripts may still be imported by regression tests when they preserve old report behavior.
If an archived script is needed again for regular operations, move its behavior into the active pipeline
or document it explicitly before promoting it back to `scripts/`.

`test_providers_legacy.py` is an early manual smoke script that calls live
provider APIs. Do not run it as a normal test; use the formal weekly pipeline or
unit tests instead.
