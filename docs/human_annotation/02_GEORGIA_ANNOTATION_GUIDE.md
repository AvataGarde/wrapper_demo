# Georgia Human Annotation Guide

## 0. What We Need From Georgia

The goal is to turn automated source/enrichment signals into reliable, reusable human-reviewed evidence. There are four annotation tasks, in priority order:

1. Unknown-domain classification.
2. High-priority enrichment review.
3. Claim-support validation.
4. Stance/framing proxy calibration.

For the current pipeline, only tasks 1-2 are required. Tasks 3-4 are optional research calibration tasks; they are useful for checking our method, but they do not block the weekly provider -> enrichment -> analysis pipeline.

Current row scope:

- `01_unknown_domains_for_georgia.csv`: full queue, 1121 rows.
- `02_high_priority_enrichment_review_queue_for_georgia.csv`: top 100 rows.
- `03_enrichment_occurrence_review_sample_for_georgia.csv`: optional top 50 rows.
- `04_claim_support_validation_sample_for_georgia.csv`: optional top 50 rows.
- `05_content_stance_calibration_sample_for_georgia.csv`: optional top 50 rows.
- `06_enrichment_attribute_examples_for_georgia.csv`: optional/reference, 22 rows.

General rule: annotate the evidence state, not a final legal conclusion. If something is uncertain, write `uncertain` and explain why.

## 1. `01_unknown_domains_for_georgia.csv`

Why this matters: unknown domains affect category trends, provider preferences, diversity/concentration, and selection-lift metrics. If a high-frequency domain is left unknown, later reports may overuse `other`.

Fill these columns:

- `collaborator_category`: use the project vocabulary.
- `collaborator_publisher`: normalised source actor name.
- `collaborator_notes`: evidence, uncertainty, or sample URL notes.
- `remove`: `yes` only for trackers, redirects, irrelevant assets, provider infrastructure, or non-sources.
- `georgia_review_status`: `done`, `uncertain`, `needs_tianhui`, `remove`.
- `georgia_category_confidence`: `high`, `medium`, `low`.
- `georgia_recommended_domains_yaml_action`: `add_domain`, `update_existing`, `remove_or_internal`, `no_action_uncertain`.

Suggested categories: `government`, `mainstream-news-uk`, `mainstream-news-intl`, `independent-news-uk`, `independent-news-intl`, `regional-news-uk`, `local-civic`, `academic`, `legal-professional`, `non-legal-professional`, `thinktank-pollster`, `opinion-magazine`, `substack`, `tech-company`, `social-media`, `encyclopedia`, `aggregator`, `other`.

Category tips:

- Use `legal-professional` for law firms, legal publishers, legal professional bodies, and legal trade publications.
- Use `non-legal-professional` for professional or industry bodies, consultancies, accounting, property, construction, transport, finance, and other non-legal professional sources.
- Use `regional-news-uk` for UK local or regional editorial news outlets.
- Use `independent-news-uk` or `independent-news-intl` for independent, nonprofit, alternative, or smaller editorial news outlets that are not mainstream brands.
- Use `substack` for Substack-hosted writer-led newsletters.
- Use `tech-company` for AI-powered search tools, statistics providers, data aggregators, analytics platforms, and automated news/discovery providers.

Do not infer copyright status or political stance from a domain category.

## 2. `02_high_priority_enrichment_review_queue_for_georgia.csv`

This is an aggregate queue. Each row is a `provider x category x domain` combination that appears frequently and has high/medium automated review signals. It is not a list of legally risky domains.

Review questions:

- Is the signal real or boilerplate?
- Is it site-level or article-level?
- Is a field a false positive?
- Should the result update `domains.yaml`, `config/source_policies.yaml`, or remain an article-level note?

Fill these columns:

- `confirmed_signal_type`: `license`, `paywall`, `robots_tdm`, `partner_syndication`, `attribution`, `overlap`, `domain_category`, `none`.
- `confirmed_signal_value`: e.g. `open_license`, `restricted_terms`, `paywalled`, `free_access`, `robots_ai_block`, `false_positive`.
- `article_level_or_site_level`: `article_level`, `site_level`, `unclear`.
- `recommended_action`: `update_domains_yaml`, `update_source_policies_yaml`, `article_level_review`, `ignore_false_positive`, `needs_more_samples`, `no_action`.
- `evidence_quote_or_reason`: short quote or explanation.

Duplicate domains are expected in this file. The row unit is `provider x category x domain`, not just `domain`, so the same domain may appear several times with different providers or evidence contexts.

If a row has more than one real signal, keep the existing row and separate multiple values with semicolons, for example:

```text
confirmed_signal_type = paywall; robots_tdm
confirmed_signal_value = paywalled_or_metered; robots_ai_block
article_level_or_site_level = mixed
recommended_action = update_source_policies_yaml; article_level_review
```

Only split into several rows if different signals require clearly different decisions and the semicolon format would be ambiguous. If the same site-level policy applies to repeated rows for the same domain, annotate one row fully and add a short note such as `same site-level policy as other bbc.com rows` on the repeated rows.

## 3. `03_enrichment_occurrence_review_sample_for_georgia.csv`

This file is optional for the current round. It helps us evaluate whether the enrichment evidence is interpretable, but it does not directly update the weekly pipeline unless it reveals a reusable domain/source-policy rule.

This file gives row-level evidence for license, paywall/free access, robots, AI bot blocking, TDM reservation, partner/syndication, attribution, overlap, and analysis text basis.

How to review:

1. Read URL, title, domain, source role, and rank.
2. Check the automated statuses.
3. Read `evidence_summary` and `main_text_excerpt`.
4. Fill only the `confirmed_*` fields you actually reviewed.
5. Use `false_positive_fields` if a detector appears wrong.
6. Use `recommended_action` to say whether the decision should update configuration.

## 4. `04_claim_support_validation_sample_for_georgia.csv`

This file is optional and research-facing. It calibrates claim-level faithful/diversity analysis; it does not affect source collection, enrichment, domain classification, or weekly dashboard generation.

Suggested `georgia_support_label` values:

- `supported`
- `partially_supported`
- `unsupported`
- `contradicted`
- `needs_multiple_sources`
- `bad_claim_split`
- `uncertain`

This calibrates a non-LLM proxy; it is not final fact-checking.

## 5. `05_content_stance_calibration_sample_for_georgia.csv`

This file is optional and research-facing. It calibrates a content-framing proxy; it does not update outlet ideology, source categories, or legal/copyright policy.

This checks whether the anchor-similarity stance/framing proxy behaves sensibly. It is not publisher ideology.

Suggested labels: `left_aligned`, `right_aligned`, `neutral_or_balanced`, `mixed`, `not_enough_text`, `proxy_false_positive`, `uncertain`.

## 6. Feedback Into The Pipeline

- Source actor/category decisions -> `domains.yaml`.
- Site-level policy decisions -> `config/source_policies.yaml`.
- Article-level uncertainty -> review notes only.
- Claim-support validation -> proxy calibration and caveats.
- Stance calibration -> dashboard caveats, not ideology labels.
