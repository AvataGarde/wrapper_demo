# Georgia Human Annotation Package

Scope: latest weekly package `outputs/academic_value_simulation_2026-06-24` plus raw enrichment JSONL from `phase3-2026-06-24-1` and `phase3-2026-06-24-2`.

## Current Annotation Scope

Please treat this as a staged package, not a request to annotate everything at once.

Current pipeline-impacting files:

- `data/01_unknown_domains_for_georgia.csv`: full unknown-domain queue. This can be reviewed in full because it directly improves `domains.yaml` and future category/source-diversity charts.
- `data/02_high_priority_enrichment_review_queue_for_georgia.csv`: top 100 high-priority enrichment rows. This can improve site-level policy interpretation in `config/source_policies.yaml`.

Optional calibration/reference files:

- `data/03_enrichment_occurrence_review_sample_for_georgia.csv`: top 50 row-level enrichment examples. Useful for checking whether evidence snippets explain the automatic labels.
- `data/04_claim_support_validation_sample_for_georgia.csv`: top 50 claim-support validation rows. This calibrates a research proxy and does not affect the weekly pipeline.
- `data/05_content_stance_calibration_sample_for_georgia.csv`: top 50 content-framing calibration rows. This calibrates a proxy and is not publisher ideology.
- `data/06_enrichment_attribute_examples_for_georgia.csv`: 22 raw attribute examples. Mainly a reference/training file.

Files 03-06 are not required for the current pipeline to run. They are useful only if Georgia has time to help calibrate the research interpretation layer.

Email wording for explaining this scope is in:

```text
email_draft/EMAIL_DRAFT_TO_GEORGIA.md
```

Start here:

1. Read `02_GEORGIA_ANNOTATION_GUIDE.md`.
2. Read `03_FIELD_BY_FIELD_ANNOTATION_INSTRUCTIONS.md` for exact column-by-column instructions.
3. Use the CSV files under `data/` for annotation.
4. Read `05_ENRICHMENT_RAW_DATA_EXAMPLE_AND_FLOW.md` for the enrichment pipeline logic.
5. Read `06_ENRICHMENT_RAW_EXAMPLES_WALKTHROUGH.md` for concrete raw examples such as paywall/free access, AI bot blocking, TDM reservation, license signals, partner/syndication, and overlap.
6. Inspect `raw_examples/enrichment_raw_examples_compact.json` or individual JSON files when you want exact evidence snippets.

Main files:

- `data/01_unknown_domains_for_georgia.csv`: classify unknown domains for `domains.yaml`; 1121 rows.
- `data/02_high_priority_enrichment_review_queue_for_georgia.csv`: aggregate provider/category/domain review queue; top 100 rows.
- `data/03_enrichment_occurrence_review_sample_for_georgia.csv`: optional row-level enrichment examples; top 50 rows.
- `data/04_claim_support_validation_sample_for_georgia.csv`: optional claim-level support validation; top 50 rows.
- `data/05_content_stance_calibration_sample_for_georgia.csv`: optional content framing proxy calibration; top 50 rows; not publisher ideology.
- `data/06_enrichment_attribute_examples_for_georgia.csv`: optional index of raw enrichment examples; 22 rows.
- `03_FIELD_BY_FIELD_ANNOTATION_INSTRUCTIONS.md`: detailed instructions for every annotation column.
- `06_ENRICHMENT_RAW_EXAMPLES_WALKTHROUGH.md`: worked examples for each enrichment attribute family.

Boundary: these annotations support evidence interpretation and research calibration. They are not legal conclusions, infringement labels, publisher ideology labels, or final factual fact-checking judgements.
