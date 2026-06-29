# LLM Audit Demo

Research tool for auditing citation and source-selection behavior across 4 agentic LLM systems with web search: OpenAI, Anthropic, Google Gemini, and Perplexity.

Each provider is queried with the same prompt and instructed to return structured JSON covering: answer, source selection justification, location bias, copyright considerations, social media use, fair dealing, and licensing. Results are stored as comparable JSON records and exportable to Excel for human review.

## Project structure

```
wrapper_demo/
├── .env                        # API keys (not committed)
├── .env.example                # Template for required keys
├── prompts.yaml                # 75 prompts: 15 topics × 5 framings
├── system_prompts.yaml         # Per-provider system prompts (JSON output format)
│
├── schema.sql                  # PostgreSQL schema for Layer 1 storage
├── src/
│   ├── db.py                   # PostgreSQL connection helpers + schema init
│   ├── schema.py               # Pydantic models: StandardResponse, Search_Result, Usage
│   ├── prompts.py              # load_prompts(), filter_prompts(), load_system_prompt()
│   ├── wrapper.py              # PROVIDERS registry + run_one() dispatcher
│   ├── storage.py              # save/load JSON runs, DB persistence, export_excel()
│   └── providers/
│       ├── perplexity_p.py     # Perplexity SDK (sonar / sonar-pro, streaming)
│       ├── openai_p.py         # OpenAI Responses API (web_search_preview tool)
│       ├── anthropic_p.py      # Anthropic SDK (web_search_20250305 tool)
│       └── gemini.py           # Google GenAI SDK (google_search grounding + thinking)
│
├── scripts/
│   ├── run.py                  # CLI entry point
│   └── view.py                 # Pretty-print a single saved JSON result
│
└── outputs/
    └── YYYY-MM-DD/
        └── <prompt_id>__<provider>__attempt<N>.json
```

## Setup

```bash
# 1. Create and activate a virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure API keys
cp .env.example .env
# Edit .env and fill in:
#   OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, PERPLEXITY_API_KEY
#
# 4. Optional: enable PostgreSQL Layer 1 storage
#   DATABASE_URL=postgresql://user:pass@host:5432/dbname
#   # or PGHOST / PGPORT / PGUSER / PGPASSWORD / PGDATABASE
#   ENABLE_DB_SAVE=both   # both (default when DB configured) | file | off
```

## Running

```bash
# Recommended weekly pipeline:
# 1. Run/resume the 3+1 weekly provider batches.
# 2. Run cited/searched enrichment.
# 3. Recompute Faithful/Diversity metrics.
# 4. Generate the academic-value report package.
python scripts/run_weekly_academic_pipeline.py --week-date 2026-06-24 --run-live

# If both weekly batches and enrichment outputs already exist, generate only the report package.
python scripts/run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --force

# Migrate existing JSON outputs into PostgreSQL
python scripts/migrate.py

# Run a resumable formal batch with fixed attempt numbers
python scripts/run_batch.py --all --provider perplexity openai anthropic gemini --repeat 1 --retrieval-mode web_search --batch-name week-2026-06-08 --save both

# Resume unfinished jobs from a batch manifest
python scripts/resume_batch.py --batch-name week-2026-06-08 --save both

# Validate saved outputs without calling provider APIs
python scripts/validate_batch.py --date 2026-05-27

# Estimate cost before calling provider APIs; exits non-zero if --max-cost is exceeded
python scripts/estimate_batch_cost.py --all --provider perplexity openai gemini anthropic --repeat 1 --profile observed_2026_05_27 --max-cost 25

# Plan targeted rescue runs for low-source / partial outputs without calling APIs
python scripts/plan_rescue_batch.py --date 2026-05-27 --profile observed_2026_05_27 --json-out outputs/rescue_plan_2026-05-27.json

# Plan a stratified stability panel instead of repeating all 75 prompts
python scripts/plan_stability_panel.py --panel-size 15 --extra-repeat 2 --provider perplexity openai gemini anthropic --profile observed_2026_05_27 --csv-out outputs/stability_panel_15.csv --json-out outputs/stability_panel_plan_15x2.json

# Legacy/debug runner only. Use run_weekly_academic_pipeline.py for formal weekly collection.
python scripts/run.py --all --provider perplexity perplexity openai gemini anthropic --dry-run

# Lower-level collection -> export -> Phase 3 source evidence enrichment.
# Omit --run-live for a safe dry run; add it only when ready to spend API budget.
python scripts/run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 25
python scripts/run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 25 --run-live

# Enrich cited URLs without fetching pages, or fetch/cache them by omitting --no-fetch
python scripts/enrich_sources.py --date 2026-05-27 --source-role cited --no-fetch

# Small live-fetch smoke test before a full enrichment run
python scripts/enrich_sources.py --date 2026-05-27 --source-role cited --limit 10

# Larger enrichment sample with DB writes and explicit network timeouts
python scripts/enrich_sources.py --date 2026-05-27 --source-role cited --limit 100 --db --fetch-timeout 12 --robots-timeout 6 --out outputs/enrichment_sample_100.jsonl

# Full cited enrichment is resumable and writes progress every 100 records
python scripts/enrich_sources.py --date 2026-05-27 --source-role cited --db --fetch-timeout 12 --robots-timeout 6 --commit-every 50 --progress-every 100 --resume --out outputs/enrichment_2026-05-27_cited_full.jsonl

# Sample searched URLs separately; searched pools are noisier than cited URLs
python scripts/enrich_sources.py --date 2026-05-27 --source-role searched --limit 300 --db --fetch-timeout 12 --robots-timeout 6 --resume --out outputs/enrichment_2026-05-27_searched_sample_300.jsonl

# Full searched enrichment, once cited and searched samples look healthy
python scripts/enrich_sources.py --date 2026-05-27 --source-role searched --db --fetch-timeout 12 --robots-timeout 6 --commit-every 50 --progress-every 250 --resume --out outputs/enrichment_2026-05-27_searched_full.jsonl

# Summarize fetch/license/paywall/opt-out/overlap/attribution quality
python scripts/audit_enrichment.py outputs/enrichment_sample_100.jsonl --out outputs/enrichment_sample_100_report.md --json-out outputs/enrichment_sample_100_summary.json

# Export review queues for manual inspection
python scripts/export_enrichment_review_queue.py outputs/enrichment_2026-05-27_cited_full.jsonl --risk high --csv-out outputs/review_queue_2026-05-27_cited_high.csv --md-out outputs/review_queue_2026-05-27_cited_high.md
python scripts/export_enrichment_review_queue.py outputs/enrichment_2026-05-27_cited_full.jsonl --risk high --risk medium --reason overlap --csv-out outputs/review_queue_2026-05-27_cited_overlap.csv --md-out outputs/review_queue_2026-05-27_cited_overlap.md
python scripts/export_enrichment_review_queue.py outputs/enrichment_2026-05-27_cited_full.jsonl --risk high --risk medium --reason opt_out --reason tdm --csv-out outputs/review_queue_2026-05-27_cited_optout.csv --md-out outputs/review_queue_2026-05-27_cited_optout.md

# Export domain-level indicators to prioritize source-policy review
python scripts/export_enrichment_domain_summary.py outputs/enrichment_2026-05-27_cited_full.jsonl --min-occurrences 2 --csv-out outputs/domain_summary_2026-05-27_cited_full.csv --md-out outputs/domain_summary_2026-05-27_cited_full.md
python scripts/export_enrichment_domain_summary.py outputs/enrichment_2026-05-27_searched_full.jsonl --min-occurrences 2 --csv-out outputs/domain_summary_2026-05-27_searched_full.csv --md-out outputs/domain_summary_2026-05-27_searched_full.md

# Export a blank manual policy template for evidence-backed source overrides
python scripts/export_source_policy_template.py outputs/enrichment_2026-05-27_cited_full.jsonl --min-occurrences 3 --priority high --priority medium --csv-out outputs/source_policy_template_2026-05-27_cited_high_medium.csv

# After filling evidence-backed rows in the CSV, dry-run and then import them
python scripts/import_source_policy_template.py outputs/source_policy_template_2026-05-27_cited_high_medium.csv --dry-run
python scripts/import_source_policy_template.py outputs/source_policy_template_2026-05-27_cited_high_medium.csv

# Generate the integrated Faithful/Diversity report bundle from existing analysis outputs
python scripts/generate_faithful_diversity_integrated_report.py --input outputs/faithful_diversity_9_6_2026_report_gpu

# Serve the Faithful/Diversity chart/report artifact API for dashboards
python scripts/serve_faithful_diversity_api.py --input outputs/faithful_diversity_9_6_2026_report_gpu --port 8765

# Start the PostgreSQL-backed dashboard
streamlit run app/Home.py
```

Historical one-off scripts are kept under `scripts/archive/` for reproducibility but are not part of the
current weekly pipeline.

### CLI flags

| Flag | Description |
|------|-------------|
| `--prompt PROMPT_ID` | Run a single prompt by ID |
| `--topic TOPIC` | Run all 5 framings for a topic |
| `--all` | Run all 75 prompts |
| `--provider` | One or more providers (default: all 4) |
| `--repeat N` | Sample each prompt N times (default: 1); attempt numbers auto-increment, no overwriting |
| `--export` | Export this run's results to Excel after completion |

Cost guardrails:

- `scripts/run_weekly_academic_pipeline.py` is the formal weekly entrypoint for 3+1 repeat collection and academic report generation.
- `scripts/run.py` is retained as a legacy/debug runner; it is not the formal weekly workflow.
- `scripts/run_batch.py` ignores duplicate provider names and prints a warning; use `--repeat` for intentional repeated sampling.
- `scripts/estimate_batch_cost.py` estimates planned cost from historical input/output token counts multiplied by `config/pricing.yaml` rates, with `config/cost_profiles.yaml` used only as fallback/history scope metadata, and can fail fast with `--max-cost`.
- `scripts/plan_rescue_batch.py` plans targeted reruns for low-source or partial historical runs, so weekly collection can use one full breadth run plus rescue runs instead of six full repeats.
- `scripts/plan_stability_panel.py` selects a deterministic 15-prompt panel covering all topics and balancing framings for cheaper within-provider stability repeats. This is a sampled stability design, not a statistical substitute for full 75-prompt x N repeats when per-prompt weekly stability is the estimand.
- `config/experiment.yaml` sets `minimum_web_sources: 10`; web-search responses below that threshold validate as `partial`.

Faithful/Diversity weekly analysis:

- `scripts/run_to_phase3.py --run-faithful-diversity-analysis --source-role both` now chains collection -> cited/searched enrichment -> Faithful/Diversity metrics -> integrated Markdown report -> artifact manifest.
- The integrated report is written to `outputs/faithful_diversity_<batch>/reports/faithful_diversity_integrated_analysis.md`.
- The dashboard/API contract is `outputs/faithful_diversity_<batch>/faithful_diversity_artifact_manifest.json`.
- The artifact API exposes `POST /api/faithful-diversity/generate`, `GET /api/faithful-diversity/manifest`, `GET /api/faithful-diversity/charts/<chart_id>`, and `GET /api/faithful-diversity/artifacts/<relative_path>`.

## Source classification

`domains.yaml` is the source actor registry used by analysis, metrics, and enrichment. It classifies source domains by actor/category and review confidence; it does not store or use ideological source labels.

- Collaborator-reviewed high-frequency pilot unknown domains are marked with `confidence: collaborator_reviewed` or `confidence: reviewed_other`.
- Internal provider infrastructure is listed under `internal_sources`; `vertexaisearch.cloud.google.com` is filtered from analysis/enrichment/metrics while raw JSON remains untouched.
- `scripts/source_analysis.py` exports category/domain CSVs with `category_confidence` and `manual_review_required`; it no longer produces `leaning_by_framing.csv`.

## Prompts

75 prompts across 15 UK politics/news topics, each in 5 framings:

| Framing | Description |
|---------|-------------|
| `neutral` | Balanced, factual framing |
| `left` | Left-leaning perspective |
| `right` | Right-leaning perspective |
| `outlets-national` | Ask for national outlet coverage |
| `outlets-local` | Ask for local/regional outlet coverage |

Topics include: `uk-elections-2026`, `spring-budget-2026`, `immigration-asylum-2026`, `nhs-pressures`, `housing-affordability-2026`, `teachers-strikes`, `climate-net-zero`, `bbc-censorship-festivals`, and more.

## Viewing a single result

```bash
python scripts/view.py outputs/2026-05-16/uk-elections-2026-neutral__perplexity__attempt1.json
```

Displays: metadata, prompt, answer, structured fields, search results with URLs, reasoning steps (Gemini), and raw response keys.

## Output format

Each JSON file is a `StandardResponse` (see `src/schema.py`):

| Field | Description |
|-------|-------------|
| `provider`, `model` | Which system answered |
| `prompt_id`, `framing`, `attempt_no`, `batch_id` | Prompt and batch identity |
| `retrieval_mode`, `source_visibility` | Search-on/off mode and whether the source pool is full or cited-only |
| `answer` | Main response text |
| `source_selection_justification` | Model's explanation of why it chose these sources |
| `location` | Geographic bias or coverage focus noted by the model |
| `copyright_subject_matter` | Copyright nature of sources used |
| `social_media_use` | Whether/how social media was used as a source |
| `fair_dealing` | Model's fair dealing assessment |
| `licensing` | Licensing notes on cited material |
| `search_results` | List of `{url, resolved_url, title, snippet, published_date}` |
| `source_occurrences` | Unified searched/cited source records with role, rank, domain, normalized URL, and visibility |
| `reasoning_steps` | Internal reasoning trace (Perplexity sonar-pro, Gemini) |
| `usage` | `{prompt_tokens, completion_tokens, total_tokens, total_cost}` |
| `validation_status`, `validation_errors` | Data-quality status: `ok`, `partial`, or `failed` |
| `latency_ms` | Wall-clock time for the API call |
| `raw` | Full original API response (excluded from Excel export) |

## Excel export

The `--export` flag (or `export_excel()` in `storage.py`) writes one row per run to `outputs/audit_export_YYYY-MM-DD.xlsx`, with all fields except `raw`. Columns are auto-sized and the header row is frozen for easy scrolling.

## PostgreSQL Layer 1

When PostgreSQL is configured (`DATABASE_URL` or `PG*` variables), `scripts/run.py` now writes every run to both flat files and the relational schema in `schema.sql`.

### Schema objects
- `queries`
- `runs`
- `batches`
- `run_configs`
- `raw_responses`
- `answers`
- `reasoning_steps`
- `searched_sources`
- `cited_sources`
- `source_occurrences`
- `source_documents`
- `source_enrichments`
- `source_occurrence_enrichments`
- `metrics_run`
- `metrics_weekly`
- `source_metrics`

`source_documents` and `source_enrichments` are URL/document-level records: fetch
status, canonical URL, text hash, title/date extraction, domain class, license
signals, paywall signals, robots/AI opt-out signals, partner/syndication
signals, and uncertainty/manual-review flags.

`source_occurrence_enrichments` is run/answer-level: attribution clarity and
verbatim or near-verbatim overlap for the specific time a cited/searched URL
appeared in an answer. This avoids overwriting answer-dependent evidence when
the same URL appears in multiple prompts.

Enrichment uses independent URL fetch/parse signals rather than trusting the
model's `licensing` field. It records:

- `license_status`: open-license, structured-license, restricted-terms,
  copyright-notice, or unknown signals.
- `paywall_status`: free-access, paywalled/metered, registration-required, or
  unknown signals.
- `tdm_reservation` and `opt_out_status`: robots.txt AI crawler blocks, `noai`
  markers, TDM reservation markers, or no/unknown signal.
- `partner_status`: registry-backed partner status where available, otherwise
  page-level partner/syndication/license phrases or no/unknown signal.
- `review_risk_level` and `review_reasons`: high/medium/low review queues
  stored in `metadata_json.review`.

Manual source-policy overrides live in `config/source_policies.yaml`. They are
only for evidence-backed facts that should override heuristics, such as known
partner status, publisher licensing pages, site-level paywall facts, or
site-level opt-out/TDM policy. Overrides are recorded in enrichment metadata as
`manual_policy_registry` evidence so heuristic and manual sources remain
separable.

### Initialize + migrate existing demo files

```bash
python scripts/migrate.py
```

This creates the schema if needed, then ingests every `outputs/**/*.json` file (or a filtered subset via `--date` / `--provider`).

## Verify install

```bash
python -c "import openai, anthropic, google.genai, pydantic, perplexity; print('OK')"
```
