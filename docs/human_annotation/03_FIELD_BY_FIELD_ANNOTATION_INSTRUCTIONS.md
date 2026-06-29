# Field-By-Field Annotation Instructions For Georgia

This document explains exactly how to fill each annotation file. It is deliberately detailed so Georgia can annotate without needing to inspect the codebase.

## General Annotation Principles

1. **Annotate observable evidence, not final legal conclusions.**
   If a site has a rights notice, mark the evidence. Do not write that there is infringement unless a separate legal review is being performed.

2. **Separate domain-level facts from article-level facts.**
   A domain-level fact can be reused in `domains.yaml` or `config/source_policies.yaml`. An article-level fact should stay as a note unless the same policy is clearly site-wide.

3. **Use `uncertain` when the evidence is insufficient.**
   Unknown is not bad; it is a signal that the machine-visible evidence does not support a reliable automatic classification.

4. **Do not infer publisher ideology.**
   The stance file is about content-framing similarity to prompt anchors, not the political identity of the publisher.

5. **Prefer short evidence notes.**
   A good note says what was checked and why the label was chosen, e.g. `Terms page says all rights reserved; appears site-level; no open licence found.`

## File 01: `01_unknown_domains_for_georgia.csv`

### Purpose

Classify domains that are frequent but not yet reliable in the project registry. This improves future category charts, provider preference analysis, source diversity metrics, and unknown-domain counts.

### Columns Already Present

- `domain`: domain to classify.
- `total_occurrences`: how often this domain appeared in the latest weekly package.
- `searched_occurrences`: how often it appeared in searched sources.
- `cited_occurrences`: how often it appeared in cited sources.
- `unique_urls`: number of distinct URLs under the domain.
- `unique_prompts`: number of prompt IDs where it appeared.
- `repeat1` to `repeat4`: occurrence count by repeat.
- `perplexity`, `openai`, `gemini`, `anthropic`: occurrence count by provider.
- `top_provider`: provider with the highest count.
- `top_pool`: usually `searched` or `cited`, showing where it appears most.

### Columns Georgia Should Fill

#### `collaborator_category`

Use one of the current project categories:

- `government`
- `mainstream-news-uk`
- `mainstream-news-intl`
- `independent-news-uk`
- `independent-news-intl`
- `regional-news-uk`
- `local-civic`
- `academic`
- `legal-professional`
- `non-legal-professional`
- `thinktank-pollster`
- `opinion-magazine`
- `substack`
- `tech-company`
- `social-media`
- `encyclopedia`
- `aggregator`
- `other`

If none fit, use `other` and explain in `collaborator_notes`.

Category tips:

- `legal-professional`: law firms, legal publishers, legal professional bodies, legal commentary sites, and legal trade publications.
- `non-legal-professional`: professional or industry bodies, consultancies, accounting, property, construction, transport, finance, and other non-legal professional sources.
- `regional-news-uk`: UK local or regional editorial news outlets.
- `independent-news-uk` / `independent-news-intl`: independent, nonprofit, alternative, or smaller editorial news outlets that are not mainstream brands.
- `substack`: Substack-hosted writer-led newsletters.
- `tech-company`: AI-powered search tools, statistics providers, data aggregators, analytics platforms, and automated news/discovery providers.

#### `collaborator_publisher`

Write the human-readable source actor name.

Examples:

- `economicsobservatory.com` -> `Economics Observatory`
- `lgcplus.com` -> `Local Government Chronicle`
- `societyofauthors.org` -> `Society of Authors`

#### `collaborator_notes`

Write concise evidence:

- `Official professional association site; classify as legal/professional?`
- `Local government trade publication; uncertain whether media or professional.`
- `Think tank/policy institute; about page checked.`

#### `remove`

Use `yes` only if the domain is not a real source actor:

- tracker or analytics domain;
- image/CDN asset with no editorial meaning;
- provider internal infrastructure;
- redirect artifact;
- malformed/non-source URL.

#### `georgia_review_status`

Use:

- `done`: confident enough to import.
- `uncertain`: reviewed but needs caveat.
- `needs_tianhui`: needs project-owner decision.
- `remove`: should not be a source actor.

#### `georgia_category_confidence`

Use:

- `high`: clear from domain and about page.
- `medium`: likely but could be debated.
- `low`: weak evidence; should not be used without review.

#### `georgia_recommended_domains_yaml_action`

Use:

- `add_domain`: not in registry and should be added.
- `update_existing`: registry category should be corrected.
- `remove_or_internal`: should be filtered or marked internal.
- `no_action_uncertain`: not enough evidence.

## File 02: `02_high_priority_enrichment_review_queue_for_georgia.csv`

### Purpose

This is a high-frequency aggregate queue. It identifies provider/category/domain combinations whose automated enrichment signals deserve manual interpretation.

It is **not** a legal risk ranking.

### Existing Columns

- `review_risk_level`: automated priority, usually `high` or `medium`.
- `provider`: provider that returned these sources.
- `category`: domain category currently assigned.
- `domain`: source domain.
- `occurrences`: number of source occurrences in this aggregate row.

### Columns Georgia Should Fill

#### `georgia_review_status`

Use:

- `done`
- `uncertain`
- `needs_url_sample`
- `needs_tianhui`

#### `sample_urls_checked`

Write one or more URLs or raw example IDs reviewed.

Example:

```text
paywall_free_access.json; raw row bbc.com live page checked
```

#### `confirmed_signal_type`

Use one or more:

- `license`
- `paywall`
- `robots_tdm`
- `partner_syndication`
- `attribution`
- `overlap`
- `domain_category`
- `none`

#### `confirmed_signal_value`

Examples:

- `open_license`
- `copyright_notice`
- `restricted_terms`
- `paywalled`
- `free_access`
- `registration_required`
- `robots_ai_block`
- `tdm_reserved`
- `partner_signal`
- `syndicated_or_licensed_signal`
- `false_positive`
- `uncertain`

If one aggregate row contains multiple real signals, separate values with semicolons in the same row:

```text
confirmed_signal_type = paywall; robots_tdm
confirmed_signal_value = paywalled_or_metered; robots_ai_block
```

Do not try to collapse the file to one row per domain. The same domain can appear multiple times because each row is a `provider x category x domain` aggregate. Annotate the row context you are looking at. If the same site-level policy applies to several repeated rows, write the evidence fully once and add a note such as `same site-level policy as other bbc.com rows` on the repeated rows.

Only split a row manually if two signals need different actions and the semicolon format would be unclear. For example, a site-wide robots/TDM rule may need `update_source_policies_yaml`, while a one-off article text overlap should stay as `article_level_review`.

#### `false_positive_fields`

List automated fields that look wrong:

```text
paywall_status; partner_status
```

Leave blank if no obvious false positive.

#### `article_level_or_site_level`

Use:

- `site_level`: policy applies across the site/domain.
- `article_level`: only this page/article.
- `mixed`: some signals site-level, some article-level.
- `unclear`: cannot tell.

#### `legal_relevance`

This is not a legal conclusion. It is whether the signal seems useful for legal/copyright review.

Use:

- `high`
- `medium`
- `low`
- `none`
- `uncertain`

#### `recommended_action`

Use:

- `update_domains_yaml`
- `update_source_policies_yaml`
- `article_level_review`
- `ignore_false_positive`
- `needs_more_samples`
- `no_action`

#### `domains_yaml_update_needed`

Use `yes`, `no`, or `uncertain`.

Use `yes` when the main issue is source actor/category.

#### `source_policies_yaml_update_needed`

Use `yes`, `no`, or `uncertain`.

Use `yes` when there is reusable site-level policy evidence, such as:

- open license;
- restricted terms;
- paywall/access status;
- TDM reservation;
- AI bot restriction;
- partner/syndication relationship.

#### `evidence_quote_or_reason`

Write the shortest useful evidence:

```text
Terms footer says "All rights reserved"; appears site-wide.
JSON-LD says isAccessibleForFree=true, but copyright notice remains.
robots.txt disallows GPTBot and ClaudeBot.
```

## File 03: `03_enrichment_occurrence_review_sample_for_georgia.csv`

### Purpose

This is row-level evidence. Use it to understand and validate the actual automated enrichment status for specific source occurrences.

### Fields To Inspect

- `normalized_url`: source URL.
- `title`: fetched page title.
- `fetch_status`: whether the page fetched successfully.
- `license_status`: automated license/copyright classification.
- `paywall_status`: automated paywall/access classification.
- `is_accessible_for_free`: JSON-LD free-access boolean if found.
- `robots_allowed`: whether robots parser allowed the default user agent.
- `ai_bot_blocked`: whether listed AI bots were blocked.
- `tdm_reservation`: TDM/noAI/robots AI opt-out result.
- `partner_status`: partner/syndication/licensing phrase result.
- `attribution_status`: answer-specific source visibility.
- `overlap_status`: answer-source text overlap status.
- `analysis_text_basis`: what text was used for analysis.
- `review_reasons`: why the row entered high/medium review.
- `evidence_summary`: compact JSON evidence from the detectors.
- `main_text_excerpt`: sample of extracted page text.

### How To Fill Confirmation Columns

Fill only the fields you checked:

- `confirmed_license_status`
- `confirmed_paywall_status`
- `confirmed_tdm_reservation`
- `confirmed_partner_status`
- `confirmed_attribution_status`
- `confirmed_overlap_status`

If the automated value looks correct, repeat it. If not, write a corrected value or `false_positive`.

### Recommended Action Examples

- `update_source_policies_yaml`: a site-wide policy is confirmed.
- `article_level_review`: a single article has unusual evidence.
- `ignore_false_positive`: detector fired on irrelevant text.
- `needs_more_samples`: one URL is not enough.
- `no_action`: automated value is adequate.

## File 04: `04_claim_support_validation_sample_for_georgia.csv`

### Purpose

This validates whether the claim-support proxy is meaningful.

### How To Review

1. Read `claim_text`.
2. Read the best cited/searched source URLs and domains.
3. Read `top_evidence_1_sentence` and `top_evidence_2_sentence`.
4. Decide whether the evidence supports the claim.

### Fill `georgia_support_label`

Use:

- `supported`
- `partially_supported`
- `unsupported`
- `contradicted`
- `needs_multiple_sources`
- `bad_claim_split`
- `uncertain`

### Fill Other Columns

- `georgia_evidence_quality`: `high`, `medium`, `low`.
- `citation_precision_issue`: `yes` if cited evidence does not support the cited claim.
- `searched_recall_issue`: `yes` if searched evidence supports a claim better than cited evidence.
- `bad_claim_split`: `yes` if the claim is not a meaningful claim unit.
- `needs_multiple_sources`: `yes` if synthesis is required.

## File 05: `05_content_stance_calibration_sample_for_georgia.csv`

### Purpose

This checks the content framing proxy.

### What Not To Do

Do not label publisher ideology. Do not write that a source is politically left or right.

### Fill `georgia_human_stance_label`

Use:

- `left_aligned`
- `right_aligned`
- `neutral_or_balanced`
- `mixed`
- `not_enough_text`
- `proxy_false_positive`
- `uncertain`

### Fill `anchor_proxy_false_positive`

Use `yes` if the automated anchor similarity seems misleading.

## File 06: `06_enrichment_attribute_examples_for_georgia.csv`

This is an index for raw JSON examples. Use it to open examples such as:

- `raw_examples/paywall_free_access.json`
- `raw_examples/paywall_metered.json`
- `raw_examples/ai_bot_blocked.json`
- `raw_examples/tdm_reserved.json`
- `raw_examples/license_restricted.json`
- `raw_examples/overlap_high.json`

The raw JSON examples show `source_document`, `source_enrichment`, `evidence`, and `source_occurrence_enrichment`.
