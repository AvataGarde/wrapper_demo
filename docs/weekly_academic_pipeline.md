# Weekly Academic Pipeline

This project now has one weekly orchestration entry point:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --run-live
```

This is the from-scratch weekly tool. In live mode it can start from provider calls and produce the final academic-value package without manually chaining separate scripts.

It produces three main analytical report layers:

1. Domain and categories report:
   `outputs\academic_value_simulation_<week-date>\reports\source_category_analysis.md`
2. Enrichment report:
   `outputs\academic_value_simulation_<week-date>\reports\enrichment_results.md`
3. Faithful/Diversity report:
   `outputs\academic_value_simulation_<week-date>\reports\faithful_diversity_integrated_analysis.md`

If `--compare-previous` is provided, it also produces:

```text
outputs\academic_value_simulation_<week-date>\reports\week_over_week_academic_value_comparison.md
```

The default weekly shape is:

- `phase3-<week-date>-1`: first chunk, `repeat=3`, logical repeats `1,2,3`
- `phase3-<week-date>-2`: second chunk, `repeat=1`, logical repeat `4`
- report package: `outputs\academic_value_simulation_<week-date>`

The script runs, in order:

1. `scripts\run_to_phase3.py` for the first provider/enrichment chunk.
2. `scripts\run_to_phase3.py` for the second provider/enrichment chunk.
3. `scripts\generate_academic_value_simulation.py --compute-faithful` for the final source/category, enrichment, Faithful/Diversity, charts, CSVs, Markdown reports, dashboard glossary, and review-input package.

For a completed week where both batch manifests and enrichment JSONL files already exist, use report-only mode:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py `
  --week-date 2026-06-24 `
  --report-only `
  --compare-previous outputs\academic_value_simulation_2026-06-22 `
  --previous-label 2026-06-22 `
  --current-label 2026-06-24 `
  --force
```

For a full live run plus report generation:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py `
  --week-date 2026-06-24 `
  --run-live `
  --compare-previous outputs\academic_value_simulation_2026-06-22 `
  --previous-label 2026-06-22 `
  --current-label 2026-06-24 `
  --force
```

Use `--plan-only` to print the exact underlying commands without running provider calls, enrichment, embeddings, or report generation.
