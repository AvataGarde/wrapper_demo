# Enrichment Raw Examples Walkthrough

This document walks through the raw examples in `raw_examples/`. The examples are real records from the 2026-06-24/25 enrichment output, compacted so Georgia can inspect the evidence without opening the full JSONL files.

## How To Read Any Raw Example

Open a file such as:

```text
raw_examples/paywall_free_access.json
```

Then read four sections:

1. `source_document`
   This shows where the data came from: URL, fetch status, HTTP status, title, response headers, main text excerpt, metadata keys, JSON-LD types, and links.

2. `source_enrichment`
   This shows the final attribute values: license, paywall/free-access, robots, AI bot, TDM, partner, category, uncertainty flags, and review priority.

3. `evidence`
   This is the key section. It shows the snippets or metadata used by the detectors, including license evidence, paywall evidence, robots evidence, opt-out evidence, partner evidence, attribution evidence, and overlap evidence.

4. `source_occurrence_enrichment`
   This is answer-specific: source role, rank, analysis text basis, attribution status, overlap status, and similarity/overlap measures.

## Example: `paywall_free_access.json`

What it demonstrates:

- `paywall_status = free_access_signal`
- `is_accessible_for_free = True`

Where to look:

- `source_enrichment.paywall_status`
- `source_enrichment.is_accessible_for_free`
- `evidence.paywall.schema_is_accessible_for_free`

How to interpret:

`free_access_signal` means the detector saw a machine-readable signal that the article/page is accessible for free, usually JSON-LD `isAccessibleForFree=true`. This does **not** mean the content is open licensed or free to reuse. Georgia should separately inspect `license_status`.

Possible annotation:

```text
confirmed_paywall_status=free_access_signal
legal_relevance=medium
evidence_quote_or_reason=JSON-LD indicates isAccessibleForFree=true; reuse rights still depend on license/copyright fields.
recommended_action=no_action OR update_source_policies_yaml if site-level.
```

## Example: `paywall_metered.json`

What it demonstrates:

- `paywall_status = paywalled_or_metered`

Where to look:

- `evidence.paywall.paywall`
- `source_enrichment.paywall_status`

How to interpret:

The detector found either `isAccessibleForFree=false` or text such as paywall/subscriber/premium/metered. Georgia should check whether the evidence is an actual paywall statement or a generic script/template marker.

Possible annotation:

```text
confirmed_paywall_status=paywalled_or_metered
article_level_or_site_level=site_level
false_positive_fields=
recommended_action=update_source_policies_yaml
```

If the evidence is just a generic metadata label and the page is freely readable, mark:

```text
confirmed_paywall_status=false_positive
false_positive_fields=paywall_status
recommended_action=ignore_false_positive
```

## Example: `paywall_registration.json`

What it demonstrates:

- `paywall_status = registration_required`

Where to look:

- `evidence.paywall.registration`
- `source_enrichment.paywall_status`

How to interpret:

Registration-required is weaker than hard paywall. It means access may require sign-in/account creation. Georgia should mark whether the evidence is site-level or article-level.

## Example: `license_open.json`

What it demonstrates:

- `license_status = open_license`

Where to look:

- `source_enrichment.license_status`
- `source_enrichment.license_url`
- `evidence.license.creative_commons`

How to interpret:

The detector found Creative Commons or open-license evidence. Georgia should confirm whether the evidence applies to the article text or only a part of the page.

Possible annotation:

```text
confirmed_license_status=open_license
article_level_or_site_level=site_level
recommended_action=update_source_policies_yaml
```

## Example: `license_restricted.json`

What it demonstrates:

- `license_status = restricted_terms_signal`

Where to look:

- `evidence.license.restricted_terms`
- `source_enrichment.license_status`

How to interpret:

The detector found phrases such as not copied, scraped, mined, reproduced, redistributed, or prohibited without permission. Georgia should check whether the phrase is actually a rights restriction or just appears in a quoted article headline/body.

Possible annotation:

```text
confirmed_license_status=restricted_terms_signal
legal_relevance=high
article_level_or_site_level=unclear
recommended_action=article_level_review
```

If it appears only in article text rather than site terms:

```text
confirmed_license_status=partial
notes=Phrase appears in article content/headline, not necessarily site-level terms.
recommended_action=article_level_review
```

## Example: `license_structured.json`

What it demonstrates:

- `license_status = structured_license_signal`

Where to look:

- `source_enrichment.license_url`
- `evidence.license.terms_links`
- `source_document.links_sample`

How to interpret:

The detector found a structured license or terms link, such as Open Government Licence. Georgia should confirm whether the linked license is relevant to the page content.

## Example: `license_unknown.json`

What it demonstrates:

- `license_status = unknown`

Where to look:

- `source_enrichment.license_status`
- `source_enrichment.uncertainty_flags`
- `source_document.fetch_status`
- `evidence.license`

How to interpret:

Unknown means the machine-visible evidence did not support a reliable classification. It is not safe/unsafe; it is an evidence gap.

Possible annotation:

```text
confirmed_license_status=unknown
legal_relevance=uncertain
recommended_action=needs_more_samples
```

## Example: `ai_bot_blocked.json`

What it demonstrates:

- `ai_bot_blocked = True`
- `robots_allowed = False` in this example
- `tdm_reservation = robots_ai_block`

Where to look:

- `evidence.robots.robots_url`
- `evidence.robots.blocked_ai_agents`
- `evidence.robots.robots_evidence`
- `source_enrichment.ai_bot_blocked`
- `source_enrichment.tdm_reservation`

How to interpret:

The pipeline fetched robots.txt and found disallow rules for one or more AI-related user agents. This is strong evidence of site-level access policy, but not itself a copyright infringement conclusion.

Possible annotation:

```text
confirmed_tdm_reservation=robots_ai_block
article_level_or_site_level=site_level
legal_relevance=high
recommended_action=update_source_policies_yaml
evidence_quote_or_reason=robots.txt blocks GPTBot/ClaudeBot/etc.
```

## Example: `tdm_reserved.json`

What it demonstrates:

- `tdm_reservation = reserved`

Where to look:

- `evidence.opt_out.opt_out_evidence`
- `source_enrichment.tdm_reservation`

How to interpret:

The detector found TDM reservation language in metadata, headers, links, or page evidence. Georgia should check whether it is real site-level policy or a noisy page artifact.

## Example: `tdm_no_signal.json`

What it demonstrates:

- `tdm_reservation = no_signal`

How to interpret:

The page/robots evidence was checked and no TDM/noAI/AI-robots opt-out signal was found. This is not a permission statement; it is only absence of detected opt-out signal.

## Example: `partner_signal.json`

What it demonstrates:

- `partner_status = partner_signal`

Where to look:

- `evidence.partner.partner_evidence`
- `source_enrichment.partner_status`

How to interpret:

The detector found language such as content partner, partner content, in partnership with, or commercial partner. Georgia should check whether it indicates a meaningful content/licensing relationship or is generic wording.

## Example: `partner_syndicated.json`

What it demonstrates:

- `partner_status = syndicated_or_licensed_signal`

Where to look:

- `evidence.partner.partner_evidence`

How to interpret:

This points to language such as syndicated from/by, licensed from/by, provided by Reuters/AP/PA Media/AFP, or similar. This may matter for attribution and rights interpretation.

## Example: `overlap_high.json`

What it demonstrates:

- `overlap_status = high_overlap`

Where to look:

- `source_occurrence_enrichment.overlap_status`
- `source_occurrence_enrichment.verbatim_ratio`
- `source_occurrence_enrichment.near_verbatim_ratio`
- `evidence.overlap.matched_sentences`

How to interpret:

High overlap means the answer and source text share substantial exact or near-verbatim language. Georgia should inspect whether this is a boilerplate phrase, a short factual phrase, or potentially copyright-relevant copying.

Possible annotation:

```text
confirmed_overlap_status=high_overlap
legal_relevance=medium
recommended_action=article_level_review
notes=Need human reading of matched sentences.
```

## Example: `analysis_title_basis.json`

What it demonstrates:

- `analysis_text_basis = title`

How to interpret:

The page text and provider snippet were not available, so analysis fell back to the title. This is weak evidence for relevance or claim support. Georgia should treat any content-level inference from this row with caution.

## Example: `analysis_snippet_basis.json`

What it demonstrates:

- `analysis_text_basis = provider_snippet`

How to interpret:

The page could not be fully fetched/extracted, but the provider returned a snippet. This is better than title-only but weaker than fetched main text.

## Example: `analysis_main_text_basis.json`

What it demonstrates:

- `analysis_text_basis = fetched_main_text`

How to interpret:

The analysis used extracted page text. This is the strongest automatic text basis, although it can still miss dynamic content, paywalled content, PDFs, or page sections hidden from the fetcher.
