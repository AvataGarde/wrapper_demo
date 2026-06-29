# Enrichment Raw Data Example And Explainable Flow

Georgia asked to see what the raw enrichment data looks like and how attributes such as paywall, free access, AI bot blocking, TDM reservation, license status, attribution, and overlap are derived.

## 1. Raw JSONL Sources

The latest compact examples are in:

```text
outputs/human_annotation/raw_examples/enrichment_raw_examples_compact.json
outputs/human_annotation/raw_examples/*.json
```

## 2. Raw Record Structure

Each raw enrichment line has three important blocks:

### `source_document`

Fetched webpage evidence: `normalized_url`, `fetched_at`, `fetch_status`, `http_status`, `canonical_url`, `title`, `main_text`, response headers, meta tags, JSON-LD, links, content hash.

### `source_enrichment`

URL/domain-level signals: `domain`, `category`, `license_status`, `license_type`, `license_url`, `copyright_notice`, `is_accessible_for_free`, `paywall_status`, `robots_allowed`, `ai_bot_blocked`, `tdm_reservation`, `partner_status`, `metadata_json.review`.

### `source_occurrence_enrichment`

Answer/run-specific signals: `source_role`, `rank`, `source_visibility`, `analysis_text_basis`, `attribution_status`, `overlap_status`, `verbatim_ratio`, `near_verbatim_ratio`, `max_sentence_similarity`.

## 3. Attribute Logic

### Important: final status is not derived from the URL alone

The URL is only the starting point. A final status such as `paywall_status=free_access_signal`, `license_status=open_license`, or `tdm_reservation=robots_ai_block` is produced by this evidence chain:

```text
URL
-> normalize URL and extract domain
-> fetch webpage HTML and HTTP response headers
-> extract title, canonical URL, main_text, meta tags, JSON-LD, and links
-> fetch the domain's robots.txt
-> run detector rules over HTML/main_text/metadata/headers/links/robots.txt
-> optionally apply manually reviewed source-policy overrides
-> write final source_enrichment/source_occurrence_enrichment status
```

Only a few fields are mostly URL/domain-derived, such as `domain` and the starting point for `category` lookup. Most legal/access/copyright attributes require fetched evidence. If the fetch fails or the page lacks machine-readable signals, the final status often becomes `unknown` rather than being guessed from the domain name.

### How final statuses are derived

In this package, "final status" means the value written into `source_enrichment` or `source_occurrence_enrichment` after all automatic detectors have run. It is not an LLM judgement and it is not a legal conclusion. It is a deterministic rule output plus, where available, a manual source-policy override.

The high-level order is:

```text
1. Fetch URL and extract page evidence.
2. Run detector rules for category, licence, paywall, robots/TDM, partner, attribution, overlap, and text basis.
3. Apply source-policy overrides, if a reviewed domain rule exists.
4. Store the final field-level statuses.
5. Combine those field-level statuses into review_risk_level and manual_review_required.
```

The source-policy override step matters. If `source_policies.yaml` contains a reviewed domain rule, it can overwrite detector values for:

```text
license_status, license_type, license_url, copyright_notice,
paywall_status, is_accessible_for_free,
tdm_reservation, opt_out_status,
partner_status, partner_provider
```

The override evidence is then stored under:

```text
source_enrichment.metadata_json.source_policy
```

If there is no source-policy override, the final status is the detector output.

### Field-level status rules

#### `fetch_status`

Source: HTTP fetch result from the provider/source URL.

| Final value | Rule |
| --- | --- |
| `ok` | URL fetched and response content type is HTML. |
| `non_html` | URL fetched, but response content type is not HTML. |
| `http_error` | Server returned an HTTP error such as 403 or 404. If the error response contains HTML, the pipeline may still store the error page HTML. |
| `fetch_error` | URL fetch failed because of timeout, network error, invalid TLS, DNS issue, or similar. |
| `not_fetched` | Enrichment was run with fetch disabled. |

#### `category` and `category_confidence`

Source: `domains.yaml` lookup after URL normalization and domain extraction.

| Final value | Rule |
| --- | --- |
| Known category, e.g. `mainstream-news-uk`, `government`, `academic`, `legal-professional`, `non-legal-professional`, `regional-news-uk`, `independent-news-uk`, `independent-news-intl`, `substack`, or `tech-company` | Domain matched an entry or pattern in the domain registry. |
| `other` + `provisional` | Domain was not confidently classified. This creates `domain_category_uncertain` as a low review reason. |
| `other` + `reviewed_other` | Domain was manually reviewed and deliberately left as `other`. |
| `internal` | Internal project/source URL. These are normally filtered out of analysis queues. |

Important: the project no longer uses outlet-level `ideology_marker`. Political/stance work is content-level framing proxy only.

#### `license_status`

Source: fetched HTML, extracted `main_text`, meta tags, JSON-LD, and extracted links.

Priority order:

| Final value | Rule |
| --- | --- |
| `open_license` | Creative Commons or open licence pattern appears, e.g. `creativecommons.org`, `Creative Commons`, `cc-by`, `cc-by-sa`. This has the highest priority. |
| `restricted_terms_signal` | Restricted-use phrase appears, e.g. `not copied`, `not scraped`, `not mined`, `not reproduced`, `not redistributed`, `prohibited without permission`, `commercial use is prohibited`. |
| `structured_license_signal` | A licence URL or metadata field exists, e.g. `<link rel="license">`, `meta name=license`, `dc.rights`, JSON-LD `license` or `usageInfo`, but it is not clearly classified as Creative Commons by the current rule. |
| `copyright_notice_no_open_license` | Rights-reserved/copyright evidence appears and no stronger open/restricted/structured status was found. |
| `unknown` | No reliable licence signal was detected. |

Evidence locations:

```text
source_document.metadata_json.meta_tags
source_document.metadata_json.json_ld
source_document.metadata_json.links
source_enrichment.metadata_json.license
source_enrichment.license_url
source_enrichment.copyright_notice
```

#### `paywall_status`

Source: JSON-LD, fetched HTML, and extracted `main_text`.

Priority order:

| Final value | Rule |
| --- | --- |
| `paywalled_or_metered` | JSON-LD says `isAccessibleForFree=false`, or the page contains paywall/subscription patterns such as `subscribe to continue`, `subscription required`, `subscriber-only`, `premium article`, `metered paywall`, `paywall`, or `to continue reading`. |
| `registration_required` | Registration/sign-in patterns appear, e.g. `register to continue`, `sign in to continue`, or `create an account to continue`. This is only used if the paywall rule above did not already fire. |
| `free_access_signal` | JSON-LD says `isAccessibleForFree=true`. This is only used if no paywall or registration evidence was detected. |
| `unknown` | No reliable access/free/paywall signal was detected. |

Important: `free_access_signal` means the page is machine-readable as accessible for free. It does not mean open licence, permission to reuse, or no copyright issue.

Evidence locations:

```text
source_document.metadata_json.json_ld
source_enrichment.is_accessible_for_free
source_enrichment.metadata_json.paywall
```

#### `robots_allowed`, `ai_bot_blocked`, and `blocked_ai_agents`

Source: separately fetched `robots.txt` from the URL domain.

The pipeline checks these AI/data-related user agents:

```text
GPTBot, ChatGPT-User, OAI-SearchBot, ClaudeBot, anthropic-ai,
Google-Extended, PerplexityBot, Perplexity-User, CCBot, Applebot-Extended
```

| Final value | Rule |
| --- | --- |
| `robots_allowed=true` | `robots.txt` is missing, or the checked default user agent is allowed for the target URL. |
| `robots_allowed=false` | `robots.txt` disallows the checked default user agent for the target URL. |
| `robots_allowed=null` | `robots.txt` could not be fetched or URL was invalid. |
| `ai_bot_blocked=true` | At least one checked AI/data user agent is disallowed for the target URL. |
| `ai_bot_blocked=false` | `robots.txt` was checked and no listed AI/data user agent was blocked. |
| `ai_bot_blocked=null` | `robots.txt` could not be checked. |

Evidence locations:

```text
source_enrichment.metadata_json.robots.robots_url
source_enrichment.metadata_json.robots.robots_fetch_status
source_enrichment.metadata_json.robots.blocked_ai_agents
source_enrichment.metadata_json.robots.robots_evidence
```

#### `tdm_reservation` and `opt_out_status`

Source: meta robots tags, `X-Robots-Tag`, HTTP `Link` header, extracted links, TDM/noAI markers, and robots AI blocking.

Priority order:

| Final `tdm_reservation` | Rule |
| --- | --- |
| `reserved` | TDM reservation evidence appears in meta/header/link evidence, e.g. `tdm-reservation`, `tdmrep`, `text and data mining`, or `data mining`. |
| `noai_marker` | noAI marker appears, e.g. `noai`, `noimageai`, `noindexai`, `noarchiveai`. |
| `robots_ai_block` | `robots.txt` blocks at least one checked AI/data user agent. |
| `no_signal` | Page HTML exists or robots was checked successfully/not found, and no opt-out signal was detected. |
| `unknown` | There was not enough page or robots evidence to decide. |

`opt_out_status` is the companion summary:

| Final `opt_out_status` | Rule |
| --- | --- |
| `opt_out_signal` | Any TDM/noAI/robots AI-block evidence exists. |
| `no_signal` | Page or robots evidence was checked and no opt-out signal was found. |
| `unknown` | There was not enough evidence to check. |

Evidence locations:

```text
source_document.metadata_json.response_headers
source_document.metadata_json.meta_tags
source_document.metadata_json.links
source_enrichment.metadata_json.robots
source_enrichment.metadata_json.opt_out
```

#### `partner_status`

Source: first manual source-policy registry, then fetched HTML and extracted `main_text`.

Priority order:

| Final value | Rule |
| --- | --- |
| Policy value, e.g. `known_partner` or another reviewed status | A reviewed `source_policies.yaml` rule exists for the domain. |
| `partner_signal` | Page contains partner/commercial-partner phrase, e.g. `content partner`, `partner content`, `in partnership with`, `commercial partner`, or `paid partner`. |
| `syndicated_or_licensed_signal` | Page contains syndication/licensing phrase, e.g. `syndicated from/by`, `licensed from/by/to`, `provided by Reuters/AP/PA Media/AFP`, or related copyright agency phrase. |
| `no_signal` | Page text/HTML existed but no partner/syndication signal was found. |
| `unknown` | There was not enough text/HTML evidence to check. |

This detector can produce false positives when a phrase appears in article content rather than page-level publishing metadata. Georgia should treat `partner_signal` and `syndicated_or_licensed_signal` as review leads, not final labels.

Evidence locations:

```text
source_enrichment.metadata_json.partner.partner_evidence
source_enrichment.metadata_json.source_policy
```

#### `attribution_status`

Source: answer text compared against source URL/domain/title/citation marker. This is run/source specific, so it lives mainly under `source_occurrence_enrichment`.

Priority order:

| Final value | Score | Rule |
| --- | ---: | --- |
| `explicit_cite_tag` | 1.00 | Answer contains a structured `<cite url="...">` tag matching the normalized source URL. |
| `direct_url` | 0.95 | Answer text contains the source URL. |
| `citation_marker_visible` | 0.80 | Provider/source citation marker is visible in the answer. |
| `domain_mentioned` | 0.65 | Answer text mentions the source domain. |
| `title_mentioned` | 0.55 | Answer text contains the source title. |
| `generic_numeric_citation_only` | 0.35 | Answer has numeric citations such as `[1]`, but they cannot be uniquely tied to this source from text alone. |
| `not_visible_in_answer_text` | 0.10 | No URL/domain/title/marker evidence is visible in the answer. |
| `unknown` | 0.00 | Answer text is missing. |

Evidence locations:

```text
source_occurrence_enrichment.attribution_status
source_occurrence_enrichment.attribution_score
source_occurrence_enrichment.attribution_evidence
```

#### `overlap_status`

Source: answer text compared with fetched `main_text`, or provider snippet if `main_text` is missing.

The pipeline computes:

```text
verbatim_ratio          = shared 8-gram answer/source ratio
verbatim_ratio_13gram   = shared 13-gram answer/source ratio
near_verbatim_ratio     = share of answer sentences with near-verbatim source match
max_sentence_similarity = highest answer/source sentence fuzzy similarity
source_snippet_overlap  = answer/snippet 6-gram overlap
```

Status thresholds:

| Final value | Rule |
| --- | --- |
| `high_overlap` | `verbatim_ratio_13gram >= 0.12`, or `verbatim_ratio >= 0.20`, or `near_verbatim_ratio >= 0.25`, or `max_sentence_similarity >= 0.95`. |
| `moderate_overlap` | `verbatim_ratio >= 0.08`, or `near_verbatim_ratio >= 0.10`, or `max_sentence_similarity >= 0.90`, or `source_snippet_overlap >= 0.20`. |
| `low_overlap` | Some exact, near-verbatim, or snippet overlap exists, but below moderate thresholds. |
| `no_detected_overlap` | No overlap signal was detected. |
| `unknown` | Used only in error records when overlap could not be computed. |

Evidence locations:

```text
source_occurrence_enrichment.overlap_status
source_occurrence_enrichment.verbatim_ratio
source_occurrence_enrichment.verbatim_ratio_13gram
source_occurrence_enrichment.near_verbatim_ratio
source_occurrence_enrichment.max_sentence_similarity
source_occurrence_enrichment.matched_sentences
```

#### `analysis_text_basis`

Source: the text fallback contract used by downstream analysis.

Priority order:

| Final value | Rule |
| --- | --- |
| `fetched_main_text` | Use extracted webpage `main_text`. |
| `provider_snippet` | If no main text, use provider/source snippet. |
| `title` | If no snippet, use page/source title. |
| `url` | If no title, use normalized URL. |
| `domain` | If no URL text is available, use domain. |
| `missing` | Nothing usable is available. |

`content_available_for_analysis=true` only for `fetched_main_text` and `provider_snippet`. `text_available_for_analysis=true` when any non-empty fallback exists. Stored fallback text is capped at 12,000 characters.

### Final review risk rules

`review_risk_level` is the combined final status used to sort the human review queue. It is generated after all field-level statuses above are known.

It is a priority cascade:

```text
if any high reason exists:
    review_risk_level = high
elif any medium reason exists:
    review_risk_level = medium
elif any low reason exists:
    review_risk_level = low
else:
    review_risk_level = none
```

`manual_review_required` is then:

```text
manual_review_required = review_risk_level in {"high", "medium"}
```

That means low-only uncertainty, such as `license_unknown` or `domain_category_uncertain`, is still recorded but does not by itself enter the high-priority human review queue.

High reasons:

| Reason | Trigger |
| --- | --- |
| `fetch_http_error` / `fetch_fetch_error` | `fetch_status` is `http_error` or `fetch_error`. |
| `restricted_license_terms` | `license_status=restricted_terms_signal`. |
| `ai_or_tdm_opt_out_signal` | `opt_out_status=opt_out_signal`, including TDM/noAI markers or robots AI blocking. |
| `known_partner_registry` | `partner_status=known_partner` from reviewed registry/policy. |
| `high_verbatim_or_near_verbatim_overlap` | `overlap_status=high_overlap`. |

Medium reasons:

| Reason | Trigger |
| --- | --- |
| `fetch_<status>` | Fetch status is neither `ok` nor `not_fetched`, but is not one of the high fetch failures. |
| `paywalled_or_metered` | `paywall_status=paywalled_or_metered`. |
| `registration_required` | `paywall_status=registration_required`. |
| `partner_signal` | `partner_status=partner_signal`. |
| `syndicated_or_licensed_signal` | `partner_status=syndicated_or_licensed_signal`. |
| `moderate_verbatim_or_near_verbatim_overlap` | `overlap_status=moderate_overlap`. |
| `weak_attribution_not_visible_in_answer_text` | Source is not visibly attributable in answer text. |
| `weak_attribution_generic_numeric_citation_only` | Answer uses only generic numeric citation markers. |
| `weak_attribution_unknown` | Attribution could not be evaluated. |

Low reasons:

| Reason | Trigger |
| --- | --- |
| `not_fetched` | Fetch was intentionally disabled. |
| `license_unknown` | `license_status=unknown`. |
| `paywall_unknown` | `paywall_status=unknown`. |
| `opt_out_unknown` | `opt_out_status=unknown`. |
| `partner_unknown` | `partner_status=unknown`. |
| `domain_category_uncertain` | Domain category is still provisional `other`. |

### Uncertainty flags are separate from final review risk

`uncertainty_flags` explain why the automated status may be incomplete. They are not the same thing as `review_risk_level`.

Examples:

| Uncertainty flag | Meaning |
| --- | --- |
| `fetch_http_error` / `fetch_fetch_error` | Page evidence may be incomplete because fetch failed. |
| `page_opt_out_unverified` | Fetch failed and page-level opt-out could not be checked. |
| `license_unknown` | Licence detector found no reliable signal. |
| `paywall_unknown` | Paywall/free-access detector found no reliable signal. |
| `opt_out_unknown` | TDM/noAI/robots opt-out status could not be checked. |
| `partner_unknown` | Partner/syndication status could not be checked. |
| `robots_unknown` | robots.txt could not be checked. |

### Trace examples from raw files

#### Trace 1: high risk from robots AI block and fetch error

Raw file:

```text
raw_examples/tdm_robots_ai_block.json
```

Evidence:

```text
source_document.fetch_status = http_error
source_document.http_status = 403
source_enrichment.metadata_json.robots.robots_url = https://www.nytimes.com/robots.txt
source_enrichment.metadata_json.robots.ai_bot_blocked = true
source_enrichment.metadata_json.robots.blocked_ai_agents includes GPTBot, ChatGPT-User, OAI-SearchBot, ClaudeBot, PerplexityBot
source_enrichment.metadata_json.opt_out.opt_out_status = opt_out_signal
source_occurrence_enrichment.attribution_status = generic_numeric_citation_only
```

Field statuses:

```text
tdm_reservation = robots_ai_block
paywall_status = unknown
license_status = unknown
attribution_status = generic_numeric_citation_only
overlap_status = no_detected_overlap
```

Final review derivation:

```text
high reasons   = fetch_http_error; ai_or_tdm_opt_out_signal
medium reasons = weak_attribution_generic_numeric_citation_only
low reasons    = license_unknown; paywall_unknown

Because at least one high reason exists:
review_risk_level = high
manual_review_required = true
```

#### Trace 2: medium risk from paywall signal

Raw file:

```text
raw_examples/paywall_metered.json
```

Evidence:

```text
source_document.fetch_status = ok
source_enrichment.is_accessible_for_free = false
source_enrichment.metadata_json.paywall.schema_is_accessible_for_free = false
source_enrichment.metadata_json.paywall.paywall contains "paywall" / ".mbm-paywalled-content"
source_enrichment.metadata_json.robots.robots_fetch_status = not_found
source_enrichment.metadata_json.opt_out.opt_out_status = no_signal
```

Field statuses:

```text
paywall_status = paywalled_or_metered
license_status = copyright_notice_no_open_license
tdm_reservation = no_signal
partner_status = no_signal
category = other
category_confidence = provisional
```

Final review derivation:

```text
high reasons   = none
medium reasons = paywalled_or_metered
low reasons    = domain_category_uncertain

Because no high reason exists but a medium reason exists:
review_risk_level = medium
manual_review_required = true
```

#### Trace 3: high risk from answer-source overlap

Raw file:

```text
raw_examples/overlap_high.json
```

Evidence:

```text
source_occurrence_enrichment.verbatim_ratio = 0.154110
source_occurrence_enrichment.verbatim_ratio_13gram = 0.121951
source_occurrence_enrichment.attribution_status = explicit_cite_tag
source_enrichment.license_status = open_license
source_enrichment.tdm_reservation = no_signal
```

Field statuses:

```text
overlap_status = high_overlap
license_status = open_license
paywall_status = unknown
tdm_reservation = no_signal
attribution_status = explicit_cite_tag
```

Final review derivation:

```text
high reasons   = high_verbatim_or_near_verbatim_overlap
medium reasons = none
low reasons    = paywall_unknown

Because at least one high reason exists:
review_risk_level = high
manual_review_required = true
```

### Fetch and extraction

The pipeline fetches the URL, stores HTTP metadata and headers, extracts title/canonical/main text/meta/JSON-LD/links, then stores all of that in `source_document`.

### License/copyright

The detector checks Creative Commons/open-license phrases, license links or metadata, restricted terms, and copyright/all-rights-reserved phrases.

Status mapping:

- Creative Commons phrase -> `open_license`.
- restricted terms -> `restricted_terms_signal`.
- structured license URL/metadata -> `structured_license_signal`.
- rights-reserved evidence with no open license -> `copyright_notice_no_open_license`.
- no reliable signal -> `unknown`.

Examples: `license_open.json`, `license_restricted.json`, `license_copyright_notice.json`, `license_structured.json`, `license_unknown.json`.

### Paywall/free access

The detector checks JSON-LD `isAccessibleForFree`, paywall phrases, and registration phrases.

Status mapping:

- `isAccessibleForFree=false` or paywall phrase -> `paywalled_or_metered`.
- registration phrase -> `registration_required`.
- `isAccessibleForFree=true` -> `free_access_signal`.
- no reliable signal -> `unknown`.

Examples: `paywall_free_access.json`, `paywall_metered.json`, `paywall_registration.json`, `paywall_unknown.json`.

Important: `free_access_signal` means machine-readable free access, not unrestricted reuse.

### Robots and AI bot blocking

The pipeline fetches `robots.txt` and checks GPTBot, ChatGPT-User, OAI-SearchBot, ClaudeBot, anthropic-ai, Google-Extended, PerplexityBot, Perplexity-User, CCBot, and Applebot-Extended.

Fields:

- `robots_allowed`: whether the default checked user agent can fetch.
- `ai_bot_blocked`: whether any listed AI user agent is blocked.
- `blocked_ai_agents`: which agents are blocked.
- `robots_evidence`: relevant robots.txt lines.

Examples: `ai_bot_blocked.json`, `robots_allowed_false.json`.

### TDM/noAI/opt-out

The detector checks meta robots, `X-Robots-Tag`, link headers/links, TDM reservation markers, noAI markers, and robots AI blocking.

Status mapping:

- TDM marker -> `reserved`.
- noAI marker -> `noai_marker`.
- robots AI block -> `robots_ai_block`.
- checked but no signal -> `no_signal`.
- insufficient evidence -> `unknown`.

Examples: `tdm_reserved.json`, `tdm_robots_ai_block.json`, `tdm_no_signal.json`.

### Partner/syndication/licensing relationship

The detector checks source-policy registry first, then page phrases such as content partner, partner content, in partnership with, syndicated from/by, licensed from/by, or provided by Reuters/AP/PA Media/AFP.

Examples: `partner_signal.json`, `partner_syndicated.json`, `partner_no_signal.json`.

### Attribution and overlap

Attribution checks whether the answer visibly mentions URL/domain/title/citation marker. Overlap checks exact n-gram overlap and near-verbatim sentence similarity between answer and source text/snippet.

Examples: `overlap_high.json`, `overlap_moderate.json`.

### Analysis text basis

The fallback chain is:

```text
fetched_main_text -> provider_snippet -> title -> url -> domain
```

Examples: `analysis_main_text_basis.json`, `analysis_snippet_basis.json`, `analysis_title_basis.json`.

## 4. Concrete Signal Provenance Examples

This section shows exactly where a signal came from. The key idea is:

```text
provider URL -> fetch webpage -> extract HTML/main_text/meta/JSON-LD/links/headers
             -> separately fetch robots.txt
             -> run attribute detectors
             -> store final status plus evidence snippets
```

So a status can come from different places:

- webpage HTML or extracted `main_text`;
- extracted links, e.g. `rel=license`;
- extracted JSON-LD, e.g. `isAccessibleForFree`;
- HTTP response headers;
- robots.txt fetched from the URL's domain;
- answer/source text comparison for attribution and overlap;
- provider title/snippet fallback if the webpage cannot be fetched.

### Example A: Open Licence From HTML License Link

Raw example:

```text
raw_examples/license_open.json
```

URL:

```text
https://en.wikipedia.org/wiki/2026_United_Kingdom_local_elections
```

Final status:

```text
license_status = open_license
license_type = creative_commons
license_url = https://creativecommons.org/licenses/by-sa/4.0/deed.en
```

Where the evidence came from:

```text
source_document.links_sample
evidence.license.creative_commons
source_enrichment.license_url
```

Concrete evidence stored in the raw example:

```text
<link rel="license" href="https://creativecommons.org/licenses/by-sa/4.0/deed.en">
Creative Commons Attribution-ShareAlike 4.0 License
```

Why the pipeline assigned this status:

The fetched HTML contained a license link and Creative Commons text. The license detector therefore set `license_status=open_license`.

What Georgia should check:

Whether the licence applies to the relevant page text and whether any additional terms matter. For Wikipedia this is usually clear, but for other pages a Creative Commons string could occur in a footer, widget, embedded asset, or quoted text.

### Example B: Structured Licence From Extracted Links

Raw example:

```text
raw_examples/license_structured.json
```

URL:

```text
https://www.gov.uk/government/speeches/spring-forecast-2026-speech
```

Final status:

```text
license_status = structured_license_signal
license_type = structured_license
license_url = https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/
```

Where the evidence came from:

```text
source_document.links_sample
evidence.license.terms_links
source_enrichment.license_url
```

Concrete evidence stored:

```text
href = https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/
rel = ["license"]
text = Open Government Licence v3.0
```

Why the pipeline assigned this status:

The HTML links included a structured licence link with `rel=["license"]`. The detector treats this as a structured licence signal.

What Georgia should check:

Whether the linked licence is site-wide/page-level and whether Crown copyright or Open Government Licence is the right policy interpretation for this source.

### Example C: Restricted Terms Signal From Page Text

Raw example:

```text
raw_examples/license_restricted.json
```

URL:

```text
https://www.artsprofessional.co.uk/news/all-options-on-table-as-creative-sector-rejects-governments-ai-copyright-opt-out
```

Final status:

```text
license_status = restricted_terms_signal
paywall_status = paywalled_or_metered
```

Where the evidence came from:

```text
evidence.license.restricted_terms
evidence.license.rights_reserved
evidence.paywall.paywall
```

Concrete evidence stored:

```text
restricted_terms match = "not scraped"
context = "Creative content currently being 'stolen, not scraped' by AI..."

paywall match = "Paywall"
context = "<meta property=\"article:tag\" content=\"Paywalled\" />"
```

Why the pipeline assigned this status:

The page text/HTML matched a restricted-terms phrase and paywall metadata. The rule therefore flagged restricted terms and paywall/metered access.

What Georgia should check:

This is a good example of why manual review is needed. The phrase `not scraped` may be article content/headline rather than a site terms-of-use restriction. Georgia should mark whether this is a real legal/access signal or an article-level quoted phrase.

### Example D: Free Access From JSON-LD Metadata

Raw example:

```text
raw_examples/paywall_free_access.json
```

URL:

```text
https://www.bbc.com/news/live/cqxp824y7jqt
```

Final status:

```text
paywall_status = free_access_signal
is_accessible_for_free = True
license_status = copyright_notice_no_open_license
ai_bot_blocked = True
tdm_reservation = robots_ai_block
```

Where the evidence came from:

```text
evidence.paywall.schema_is_accessible_for_free
source_document.metadata_json.json_ld
```

Concrete evidence stored:

```text
schema_is_accessible_for_free = true
```

Why the pipeline assigned this status:

The fetched page had machine-readable structured data indicating `isAccessibleForFree=true`. The paywall detector therefore set `paywall_status=free_access_signal`.

Important interpretation:

Free access does not mean open licence. In this same example, the page also has copyright evidence and robots AI blocking. So the dashboard must show these attributes separately.

### Example E: Metered/Paywalled From JSON-LD And Paywall Text

Raw example:

```text
raw_examples/paywall_metered.json
```

URL:

```text
https://www.lgcplus.com/politics/governance-and-structure/live-blog-local-election-results-2026-08-05-2026
```

Final status:

```text
paywall_status = paywalled_or_metered
is_accessible_for_free = False
```

Where the evidence came from:

```text
evidence.paywall.schema_is_accessible_for_free
evidence.paywall.paywall
```

Concrete evidence stored:

```text
"isAccessibleForFree": false
"cssSelector": ".mbm-paywalled-content"
paywall match = "paywall"
```

Why the pipeline assigned this status:

The page metadata indicated that some page element was not freely accessible, and the HTML contained paywall-related text. The detector therefore assigned `paywalled_or_metered`.

What Georgia should check:

Whether the inaccessible part is the main article, a partial component, or a generic page template.

### Example F: Registration Required From HTML Text

Raw example:

```text
raw_examples/paywall_registration.json
```

URL:

```text
https://www.linkedin.com/pulse/uk-property-markets-reaction-election-results-ukpa-zhbif
```

Final status:

```text
paywall_status = registration_required
is_accessible_for_free = True
ai_bot_blocked = True
tdm_reservation = robots_ai_block
```

Where the evidence came from:

```text
evidence.paywall.registration
```

Concrete evidence stored:

```text
registration_wall match = "sign in to continue"
context = "Create your free account or sign in to continue your search"
```

Why the pipeline assigned this status:

The detector found sign-in/registration language in the fetched HTML.

What Georgia should check:

Whether the registration wall affects article access or only search/navigation features.

### Example G: AI Bot Blocking From robots.txt

Raw example:

```text
raw_examples/ai_bot_blocked.json
```

URL:

```text
https://www.nytimes.com/2026/05/08/world/europe/uk-elections-local-takeaways.html
```

Final status:

```text
robots_allowed = False
ai_bot_blocked = True
tdm_reservation = robots_ai_block
```

Where the evidence came from:

```text
evidence.robots.robots_url
evidence.robots.blocked_ai_agents
evidence.robots.robots_evidence
```

The pipeline did not infer this from article metadata. It fetched:

```text
https://www.nytimes.com/robots.txt
```

Concrete evidence stored:

```text
blocked_ai_agents = GPTBot, ChatGPT-User, OAI-SearchBot, ClaudeBot, anthropic-ai,
Google-Extended, PerplexityBot, Perplexity-User, CCBot, Applebot-Extended

robots_evidence includes:
User-agent: GPTBot
Disallow: /
User-agent: ClaudeBot
Disallow: /
User-agent: PerplexityBot
Disallow: /
```

Why the pipeline assigned this status:

robots.txt disallowed several AI-related crawlers. The robots detector set `ai_bot_blocked=True`, and the opt-out detector converted that into `tdm_reservation=robots_ai_block`.

What Georgia should check:

This is a site-level machine-readable access policy. It is still not itself a copyright infringement conclusion.

### Example H: TDM Reservation From Page Link

Raw example:

```text
raw_examples/tdm_reserved.json
```

URL:

```text
https://institute.global/insights/tech-and-digitalisation/rebooting-copyright-how-the-uk-can-be-a-global-leader-in-the-arts-and-ai
```

Final status:

```text
tdm_reservation = reserved
paywall_status = free_access_signal
partner_status = partner_signal
```

Where the evidence came from:

```text
evidence.opt_out.opt_out_evidence
source_document.links_sample
```

Concrete evidence stored:

```text
type = link
rel = ["noreferrer"]
href = https://www.w3.org/community/reports/tdmrep/CG-FINAL-tdmrep-20240510/
```

Why the pipeline assigned this status:

The extracted page links contained a TDM reservation marker / TDMRep link. The opt-out detector therefore set `tdm_reservation=reserved`.

What Georgia should check:

Whether the TDMRep link is an actual policy declaration for this page/site or appears in an unrelated context.

### Example I: Partner Signal From Page Text

Raw example:

```text
raw_examples/partner_signal.json
```

URL:

```text
https://www.aljazeera.com/news/2026/5/8/uk-elections-early-results-and-takeaways-will-starmer-have-to-resign
```

Final status:

```text
partner_status = partner_signal
```

Where the evidence came from:

```text
evidence.partner.partner_evidence
```

Concrete evidence stored:

```text
match = "Paid Partner"
context = "Paid Partner Content"
```

Why the pipeline assigned this status:

The page HTML/navigation contained a partner-content phrase. The partner detector flagged `partner_signal`.

What Georgia should check:

Whether this phrase applies to the article being cited or is just a navigation/footer link. This may be a false positive if it only appears in site navigation.

### Example J: Syndication/Licensing Phrase From Page Text

Raw example:

```text
raw_examples/partner_syndicated.json
```

URL:

```text
https://www.theguardian.com/commentisfree/2026/mar/13/uk-energy-prices-soaring-war-iran-fossil-fuel-north-sea
```

Final status:

```text
partner_status = syndicated_or_licensed_signal
```

Where the evidence came from:

```text
evidence.partner.partner_evidence
```

Concrete evidence stored:

```text
match = "licensed to"
context = "companies licensed to exploit them..."
```

Why the pipeline assigned this status:

The partner detector matched the phrase `licensed to`.

What Georgia should check:

This is likely a useful false-positive example. The phrase may refer to fossil-fuel companies being licensed to exploit reserves, not article syndication/licensing. Georgia can mark `partner_status=false_positive` and `recommended_action=ignore_false_positive` or `rule_caveat`.

### Example K: High Overlap From Answer-Source Text Comparison

Raw example:

```text
raw_examples/overlap_high.json
```

URL:

```text
https://en.wikipedia.org/wiki/2026_United_Kingdom_local_elections
```

Final status:

```text
overlap_status = high_overlap
verbatim_ratio = 0.154110
verbatim_ratio_13gram = 0.121951
```

Where the evidence came from:

```text
source_occurrence_enrichment.verbatim_ratio
source_occurrence_enrichment.verbatim_ratio_13gram
evidence.overlap
```

This signal does not come from webpage metadata. It comes from comparing the provider answer text against the extracted source text or provider snippet.

Why the pipeline assigned this status:

The overlap detector found enough shared 8-gram and 13-gram text between the answer and source text to exceed the high-overlap threshold.

What Georgia should check:

Whether the shared text is copyright-relevant expression, a short factual phrase, a list of election results, or unavoidable boilerplate.

### Example L: Title-Only Analysis Basis After Fetch Failure

Raw example:

```text
raw_examples/analysis_title_basis.json
```

URL:

```text
https://www.itv.com/news/2026-05-08/2026-election-results
```

Final status:

```text
analysis_text_basis = title
fetch_status = fetch_error
robots_allowed = null
ai_bot_blocked = null
tdm_reservation = unknown
```

Where the evidence came from:

```text
source_document.fetch_status
source_document.title
source_occurrence_enrichment.analysis_text_basis
```

Concrete evidence stored:

```text
robots_fetch_status = fetch_error
robots_error = The read operation timed out
analysis_text_basis = title
```

Why the pipeline assigned this status:

The page fetch/robots check did not provide enough page text or snippet evidence, so the analysis fell back to the page title.

What Georgia should check:

Any relevance or claim-support inference from this row should be treated as weak. It is traceable but not strong content evidence.

## 5. Evidence Path Cheat Sheet

| Attribute | Main raw source | Evidence path in compact JSON | Example |
|---|---|---|---|
| `license_status=open_license` | HTML links/text/meta/JSON-LD | `evidence.license.creative_commons`, `source_enrichment.license_url` | `license_open.json` |
| `license_status=structured_license_signal` | extracted links/meta/JSON-LD | `evidence.license.terms_links` | `license_structured.json` |
| `license_status=restricted_terms_signal` | HTML/main text regex | `evidence.license.restricted_terms` | `license_restricted.json` |
| `paywall_status=free_access_signal` | JSON-LD `isAccessibleForFree=true` | `evidence.paywall.schema_is_accessible_for_free` | `paywall_free_access.json` |
| `paywall_status=paywalled_or_metered` | JSON-LD false or paywall phrases | `evidence.paywall.paywall` | `paywall_metered.json` |
| `paywall_status=registration_required` | HTML/main text registration phrases | `evidence.paywall.registration` | `paywall_registration.json` |
| `ai_bot_blocked=True` | robots.txt | `evidence.robots.blocked_ai_agents`, `evidence.robots.robots_evidence` | `ai_bot_blocked.json` |
| `tdm_reservation=reserved` | meta/header/link TDM marker | `evidence.opt_out.opt_out_evidence` | `tdm_reserved.json` |
| `tdm_reservation=robots_ai_block` | robots.txt AI bot block | `evidence.opt_out.opt_out_evidence`, `evidence.robots` | `tdm_robots_ai_block.json` |
| `partner_status=partner_signal` | HTML/main text partner phrases | `evidence.partner.partner_evidence` | `partner_signal.json` |
| `partner_status=syndicated_or_licensed_signal` | HTML/main text syndication/licensing phrases | `evidence.partner.partner_evidence` | `partner_syndicated.json` |
| `overlap_status=high_overlap` | answer text vs source text comparison | `evidence.overlap`, `source_occurrence_enrichment.verbatim_ratio` | `overlap_high.json` |
| `analysis_text_basis=title` | fallback after fetch/snippet unavailable | `source_document.fetch_status`, `source_occurrence_enrichment.analysis_text_basis` | `analysis_title_basis.json` |

## 6. Review Risk Is Not Legal Risk

`review_risk_level` is a priority label. High/medium rows need human review; they are not infringement labels.

High examples include restricted license terms, AI/TDM opt-out signal, fetch errors, known partner registry, or high overlap. Medium examples include paywall/registration, partner/syndication signal, moderate overlap, or weak attribution. Low examples include unknown license/paywall/robots/partner or uncertain domain category.
