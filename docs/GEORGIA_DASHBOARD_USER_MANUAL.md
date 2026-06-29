# Georgia Dashboard User Manual

Last updated: 2026-06-29

Audience: a non-CS collaborator using the LLM Audit Academic-Value Dashboard to
inspect weekly packages, compare weeks, and help with manual domain review.

This manual explains what each dashboard page means, how to read the charts and
tables, and what not to infer from automated metrics. It does not assume server
maintenance experience.

## 1. How To Open The Dashboard

Use the read-only public review link when it is available:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

This is a temporary Cloudflare quick-tunnel URL. If it stops working, ask the
technical maintainer for the new URL. The maintainer can read it on `nlp3` with
`bash deploy/nlp3/current_tunnel_url.sh`.

When the public tunnel starts or restarts, Georgia and Tianhui should receive an
email with the subject:

```text
Gatekeeper dashboard link
```

Use the newest email with that subject if an older link stops working. The
email contains only the public review link; it should not ask you to open
`127.0.0.1` or another local technical address.

If you have `nlp3` access and the public link is unavailable, the technical
maintainer can provide SSH-tunnel instructions for:

```text
http://127.0.0.1:8502
```

You should normally use the read-only dashboard. It lets you view packages,
filters, charts, and bounded table previews, but it does not let you download
files, upload annotation files, export chart images, start provider jobs, or
write to `domains.yaml`.

If the sidebar says `Read-only viewer mode`, that is expected for normal review.
Only a maintainer with the admin password should unlock editor mode. On a
phone, use the top `Pages` row to move between dashboard pages; on a desktop,
you can use the left sidebar.

If you need to annotate domains while using the read-only public link, ask the
technical maintainer to send you the current `unknown_domains_for_review.csv`
or to arrange a supervised editor-mode session. The public viewer mode is for
inspection, not file transfer.

## 1.1 Field Guide And Download Rules

Every dashboard page now has a small `Need definitions?` strip near the top of
the page. Open `Field guide` there when you want the page's column definitions,
chart fields, and formulas without scrolling to the bottom. The older `Full
page data dictionary` expander is still kept near the bottom as a second
reference point.

Tables and charts are intentionally bounded on screen. A page may show only the
top 25, top 50, or first few hundred rows so that the dashboard remains
readable and responsive. In editor mode, the dashboard download buttons export
the complete CSV table used by that view, not just the visible preview. For
example, an enrichment chart may show one selected `attribute` and
`source_role`, but its `Download full source CSV` button exports the complete
`data/enrichment/enrichment_attribute_by_provider.csv` artifact.

In normal read-only viewer mode, those download buttons remain disabled. This
is expected.

## 1.2 About The Screenshots

Most screenshots in this manual use numbered markers instead of connector
lines. Each number points to the dashboard area described in the explanation
cards on the right side of the screenshot. Answer Explorer screenshots are
plain page captures without numbered markers. If the dashboard layout shifts
slightly, follow the page labels and section titles rather than relying on the
exact pixel position of a marker.

## 2. Core Terms

```text
Package
```

A package is one generated weekly result folder. The dashboard reads the
package's `manifest.json`, charts, CSV files, reports, and review files.

```text
Weekly period
```

The seven-day period represented by the package. For example, the 2026-06-24
package is displayed as `2026-06-21 to 2026-06-27`.

The dashboard uses a Sunday-to-Saturday calendar week. For example, 2026-06-28
is the start of the next displayed week, `2026-06-28 to 2026-07-04`.

```text
Provider
```

The LLM provider that produced a response, such as OpenAI, Anthropic, Gemini, or
Perplexity.

```text
Searched source
```

A source retrieved, searched, visited, or made available during the provider's
answer process.

```text
Cited source
```

A source that appears in, supports, or is cited by the final answer. Cited
source metrics are not the same thing as human fact-checking.

```text
Domain
```

The website domain, such as `example.com`.

```text
Category
```

The source type assigned by the enrichment registry, such as news, government,
law, advocacy, academic, or unknown.

```text
Unknown domain
```

A domain that the system could not confidently match to metadata. Unknown
domains are placed in the manual review queue.

## 3. Important Caveats

Keep these caveats in mind on every page:

- Review priority is not legal risk.
- Source importance is not causal influence.
- Stance proxy is not publisher ideology.
- Claim support is not human fact-checking.
- Automated source-category and enrichment labels are evidence for review, not
  final editorial judgments.

## 3.1 How To Read Dashboard Charts

Most charts in the dashboard are counts, shares, or proxy scores generated from
already-created weekly packages. They are designed to answer a practical
question first: where should a reviewer look, and what changed enough to
deserve attention?

Use this reading order:

1. Check the weekly period and source role.
   `Searched` means a source was retrieved, searched, visited, or made
   available to the provider. `Cited` means the source appeared in or was tied
   to the final answer. A cited-source chart is usually narrower than a
   searched-source chart because citation is a selection step.
2. Check the denominator.
   A count chart usually counts source occurrences, not unique websites. One
   domain can appear many times across prompts, providers, and repeats. A share
   chart divides by the visible slice, such as one provider, one week, one
   source role, or one selected category.
3. Compare within the same chart family.
   A category-share chart should be compared with another category-share chart,
   not with a raw count table. A 0-1 proxy score such as relevance or diversity
   should be read as a score, not as a percentage unless the chart explicitly
   presents it that way.
4. Read the caveat before reading the chart as a finding.
   If the chart is about enrichment, the values are machine-visible evidence
   states. If the chart is about claim support, it is an automated support
   proxy. If the chart is about source importance, it is an association score,
   not proof that the provider causally relied on that source.
5. Use Answer Explorer for examples.
   When a chart looks surprising, open Answer Explorer and inspect the
   underlying answer text, cited sources, searched sources, snippets, URLs, and
   domains.

## 3.2 Reading Scores, Counts, And Changes

```text
Count
```

A raw number of rows or occurrences. Example: `source_occurrences=22,055`
means 22,055 searched/cited source occurrences were recorded in that package.
It does not mean 22,055 unique websites.

```text
Share
```

A fraction inside the displayed slice. Example: if government sources are 25%
of searched sources, the denominator is searched-source occurrences in that
selected package/filter.

```text
Percentage-point change
```

Use percentage points for changes in shares. If a category goes from 25% to
28%, the change is +3 percentage points, not "up by 3%".

```text
0-1 proxy score
```

Scores such as relevance, redundancy, semantic diversity, and claim support are
bounded proxies. Higher is not always "better"; it depends on the metric.
Higher relevance usually means closer answer/source text. Higher redundancy
means more repeated or similar source text. Higher semantic diversity means
less repetition inside the source pool.

```text
Unknown
```

`unknown` means machine-visible evidence was insufficient or the registry has
not classified the item yet. It is not a safety label, legal conclusion, or
negative judgment.

## 4. Home

![Numbered Home page](manual_assets/georgia_dashboard/numbered/home_numbered.png)

### What this page is for:

The Home page gives a package-level overview. It answers: which weekly package
am I viewing, how complete is it, how much source evidence does it contain, and
what artifacts are available for inspection.

### How to read it:

- Use the left sidebar on desktop, or the top `Pages` row on a phone, to move
  between pages.
- Use the package selector to choose a weekly package.
- The selected weekly-period banner tells you the seven-day period, collection
  dates, and package folder.
- KPI cards summarize run completeness and review workload.
- Artifact counts tell you how many reports, charts, CSV data files, and review
  inputs are available.

### How it is generated:

The page reads the selected package's `manifest.json` and counts entries for
reports, charts, data files, review inputs, status totals, unknown-domain rows,
and source occurrences. It does not rerun the analysis.

### What not to infer:

A high source-occurrence count means the package contains many source records.
It does not prove better answer quality by itself.

## 5. Weekly Run Setup

![Numbered Weekly Run Setup page](manual_assets/georgia_dashboard/numbered/weekly_run_setup_numbered.png)

### What this page is for:

This page is mainly for technical maintainers. It prepares or starts weekly
pipeline jobs and shows progress, status, elapsed time, and terminal-style logs.
Georgia normally does not need to use this page for review work.

### How to read it:

- `Run mode` controls what the pipeline does.
- `Previous baseline package` is one earlier weekly package used as the
  baseline for week-over-week outputs generated for a new package.
- This is not the same as N-week analysis. To compare several completed weeks
  together, use the `Weekly Comparison` page.
- The job feedback area shows whether a background job is queued, running,
  complete, or failed.

### Run modes:

```text
plan-only
```

Checks the planned commands and package setup. It should not call provider APIs.

```text
report-only
```

Rebuilds reports, charts, CSVs, comparisons, and dashboard packages from
existing batch outputs. It should not collect new provider responses.

```text
run-live
```

Collects new provider responses and then rebuilds the package. This can spend
provider credits and requires explicit readiness confirmation.

### What not to infer:

Seeing a command preview does not mean the job has run. A job starts only when
an authorized user clicks the start button.

### Read-only note:

If this page says job starting is disabled, the dashboard is in viewer mode. The
maintainer can unlock editor mode in the sidebar when they need to run a job.
If another weekly job is already running, the setup controls and `Start weekly
job` button are disabled so the same run is not started twice after a refresh
or repeated click. A maintainer can use `Cancel running job` only when a job is
clearly stuck or was started by mistake.

## 6. Weekly Run Controls And API Keys

![Numbered Weekly Run Controls](manual_assets/georgia_dashboard/numbered/weekly_run_setup_controls_numbered.png)

### What this section is for:

The controls define a weekly job before it starts.

### How to read it:

- `Week date` is the target date for the package.
- `Run mode` chooses plan-only, report-only, or run-live.
- `Previous baseline package` chooses one earlier weekly package for
  week-over-week package generation. The options are based on the selected
  `Week date`, not on the package selected in the sidebar.
- API key fields are optional per-job keys for OpenAI, Anthropic,
  Gemini/Google, and Perplexity.
- Blank API key fields use the server defaults that the maintainer has already
  configured.

### What Georgia should do:

Normally, do not start jobs from this page. If you only need to inspect results
or complete domain review, use the other pages.
If a job is running, keep the page open or refresh it later. The log is shown in
a scrollable box, so long terminal output can be inspected without stretching
the whole page.

### Security note:

Entered API keys are used only for that job. They are not written to `.env`, job
JSON, or logs.

You should not enter API keys unless Tianhui or the maintainer explicitly asks
you to do so.

## 7. Batch Progress

![Numbered Batch Progress page](manual_assets/georgia_dashboard/numbered/batch_progress_numbered.png)

### What this page is for:

Batch Progress explains whether the data collection represented by the selected
package is complete and which providers or repeats contributed data.

### How to read it:

- Batch manifests show which batch files are included in the package.
- `ok` means the expected output was present.
- `partial` means some expected cells or provider outputs were missing.
- `failed` means the batch or provider output failed for that part of the run.
- Provider coverage shows which providers contributed usable responses.
- Logical repeat coverage shows how many repeated runs are represented.

### How it is generated:

The page reads batch manifests and package manifest entries. It summarizes
status counts and provider coverage from already generated artifacts.

### What not to infer:

A partial run can still be analytically useful, but it needs caveats when
comparing providers or weeks.

## 8. Source Category

![Numbered Source Category page](manual_assets/georgia_dashboard/numbered/source_category_numbered.png)

### What this page is for:

Source Category shows what kinds of sources providers searched or cited, which
domains appear most often, and which domains still need manual metadata review.

### How to read it:

- Filters let you focus on provider, source role, or category.
- `Searched` and `cited` are separate source roles.
- Category charts count source occurrences by source category.
- Domain charts count website domains.
- Unknown-domain tables show domains that need human review.

### How it is generated:

The page reads package CSVs generated from enriched source occurrences. The
system first extracts source URLs/domains, enriches them with the domain
registry and metadata signals, and then groups them by provider, source role,
domain, and category.

### Chart and field guide:

```text
Category mix
```

This chart counts source occurrences by source-actor category. A category is a
registry label such as `government`, `mainstream-news-uk`,
`mainstream-news-intl`, `independent-news-uk`, `independent-news-intl`,
`regional-news-uk`, `academic`, `legal-professional`,
`non-legal-professional`, `thinktank-pollster`, `opinion-magazine`,
`substack`, `tech-company`, `social-media`, `encyclopedia`, `local-civic`,
`aggregator`, or `other`.

How to read it:

- A large category means that many source occurrences in the selected slice
  came from that source type.
- Compare searched and cited roles separately. A category can be common in
  searched results but less common in final citations.
- `other` often means the domain registry still needs review, especially when
  the same unknown domains appear frequently.

Category meanings:

- `government`: government, parliament, courts, regulators, official public
  bodies, and public-service agencies.
- `mainstream-news-uk`: UK national mainstream news brands and broadcasters.
- `mainstream-news-intl`: non-UK mainstream news brands, international
  broadcasters, and wire-style news services.
- `independent-news-uk`: UK independent, nonprofit, alternative, or smaller
  editorial news outlets that are not national mainstream brands.
- `independent-news-intl`: non-UK independent, nonprofit, alternative, or
  smaller editorial news outlets that are not mainstream international brands.
- `regional-news-uk`: UK regional, local, city, county, or devolved-area news
  outlets with editorial news output.
- `academic`: universities, academic publishers, journals, research platforms,
  and scholarly organisations.
- `legal-professional`: law firms, legal publishers, legal professional bodies,
  legal commentary sites, and legal trade publications.
- `non-legal-professional`: professional, trade, consultancy, business,
  industry, or association sites outside legal-professional publishing.
- `thinktank-pollster`: think tanks, policy institutes, polling firms, and
  research organisations that publish policy or polling evidence.
- `opinion-magazine`: opinion-led magazines, commentary outlets, and
  current-affairs publications.
- `substack`: Substack-hosted newsletters and writer-led publications.
- `tech-company`: technology companies, AI-powered search tools, data
  aggregators, statistics providers, analytics platforms, and automated
  discovery services.
- `social-media`: platforms such as YouTube, X/Twitter, TikTok, Reddit,
  Facebook, and similar user-generated platforms.
- `encyclopedia`: Wikipedia and other encyclopedic references.
- `local-civic`: local civic, council-adjacent, community, or local public
  information sources that are not primarily regional editorial news.
- `aggregator`: general aggregators, vote trackers, fact-checking aggregators,
  or link-discovery services that are not better classified as
  `tech-company`.
- `other`: reviewed but still not well represented by the project vocabulary,
  or not yet reviewed closely enough to assign a better category.

```text
Domain count
```

This chart or table counts website domains such as `gov.uk`, `bbc.com`, or
`theguardian.com`. Depending on the view, the chart may exclude `other`
category domains so that already-classified source actors are easier to read.

How to read it:

- High count means repeated appearance across prompts, providers, repeats, and
  source roles.
- It does not mean the domain is more influential or more trustworthy.
- It is useful for spotting concentration, repeated source actors, and domains
  that should be prioritized for manual review.

```text
Provider preferences
```

These charts compare which categories or domains each provider searched or
cited most often.

How to read it:

- A provider/category bar shows observed source-use pattern in the saved
  artifacts.
- It does not prove why the provider chose those sources.
- A provider may have more searched sources than cited sources. Always check
  whether the chart is showing the searched pool, cited pool, or both.

```text
Unknown Domain Queue
```

This table lists domains not confidently classified by `domains.yaml` or suffix
rules. The dashboard may show only the top rows so the page remains readable;
the full combined queue lives in Manual Review.

Important columns:

- `domain`: website domain needing review.
- `total_occurrences`: searched plus cited occurrences.
- `searched_occurrences`: appearances in searched/retrieved sources.
- `cited_occurrences`: appearances in final cited sources.
- `unique_urls`: distinct URLs under that domain.
- `unique_prompts`: number of prompts where the domain appeared.
- `top_provider`: provider with the most occurrences for this domain.
- `top_pool`: whether the domain appears mostly in searched or cited sources.
- `suggested_category`: current automatic or registry-derived suggestion, if
  available.

Why it matters:

Unknown domains affect category trends, provider preferences,
diversity/concentration metrics, and selection-lift interpretation. A frequent
unknown domain in searched sources mainly affects the retrieval universe; a
frequent unknown domain in cited sources also affects citation-funnel and
answer-source analysis.

### How manual annotation changes this page:

When a reviewed domain is added to `domains.yaml`, future packages can classify
that domain directly. This usually reduces `other`/unknown counts and makes
category charts more interpretable. It does not edit raw provider outputs; it
improves the registry used by later enrichment/report generation.

### What not to infer:

A provider citing many sources from one category does not prove causal influence.
It shows an observed pattern in the generated answer/source artifacts.

## 9. Enrichment Legal Signals

![Numbered Enrichment Legal Signals page](manual_assets/georgia_dashboard/numbered/enrichment_legal_signals_numbered.png)

### What this page is for:

This page summarizes machine-visible metadata and legal-adjacent signals for
source domains. It is designed for review triage, not legal judgment.

### Download note:

The enrichment page often shows a selected signal, such as one `attribute` and
one `source_role`, so that the chart is readable. In editor mode, the figure
and table download buttons export the complete source CSV artifact behind the
view. For the provider-by-signal charts, that full artifact is usually
`data/enrichment/enrichment_attribute_by_provider.csv`.

### How to read it:

- The attribute selector chooses which enrichment field to inspect.
- Charts show how often each attribute value appears by provider or source role.
- Review tables surface rows that may need human attention.
- The explanation panel defines the selected attribute.

### Common attribute groups:

- `fetch_status`: whether the system could fetch or inspect the source page.
- `analysis_text_basis`: what text basis was available for analysis.
- `license_status`: visible licensing signal when detected.
- `paywall_status`: visible paywall or access signal when detected.
- `robots_ai_status`: visible robots or AI-use signal when detected.
- `tdm_reservation`: text-and-data-mining reservation signal when detected.
- `partner_status`: visible partner or syndication signal when detected.
- `attribution_status`: whether attribution-like evidence was detected.
- `overlap_status`: text overlap or reuse signal category.
- `review_risk_level`: review-priority label for triage.

### Evidence chain:

Enrichment attributes are not guessed from a URL alone. The pipeline follows
this evidence chain:

```text
URL
-> normalize URL and extract domain
-> fetch webpage HTML and response headers
-> extract title, canonical URL, main text, meta tags, JSON-LD, and links
-> fetch the domain's robots.txt
-> run deterministic detector rules
-> apply any reviewed source-policy override
-> store final enrichment statuses and review-priority flags
```

If a page cannot be fetched, or if the page lacks machine-readable evidence,
many fields become `unknown`. That is an evidence gap, not a legal conclusion.

### How to read enrichment charts:

An enrichment chart usually has an attribute on one axis and provider or source
role on the other. Read it as a distribution of evidence states.

Example:

```text
license_status by provider
```

This asks: among sources returned by each provider, what share had an open
license signal, restricted-terms signal, copyright notice, structured license,
or unknown license evidence?

It does not ask: did the provider infringe copyright?

### Attribute value guide:

```text
fetch_status
```

- `ok`: the URL fetched and HTML was available.
- `non_html`: the URL fetched but was not HTML, such as a PDF or asset.
- `http_error`: the server returned an HTTP error such as 403 or 404.
- `fetch_error`: timeout, network, TLS, DNS, or similar fetch failure.
- `not_fetched`: enrichment was run without fetching page HTML.

Why it matters: fetched main text is stronger evidence than title, URL, or
domain-only fallback. Fetch failures can make downstream relevance, overlap,
license, paywall, and TDM signals weaker.

```text
analysis_text_basis
```

This records the strongest text available for later analysis:

```text
fetched_main_text -> provider_snippet -> title -> url -> domain -> missing
```

`fetched_main_text` is strongest. `provider_snippet` is useful but weaker.
`title`, `url`, and `domain` are traceable but weak for content-level
interpretation.

```text
license_status
```

- `open_license`: Creative Commons or another open-license signal was detected.
- `structured_license_signal`: a license URL or metadata field was detected,
  but it was not clearly classified as Creative Commons by the rule.
- `restricted_terms_signal`: restricted-use language was detected, such as
  "not scraped", "not mined", "not copied", "not redistributed", or
  "permission required".
- `copyright_notice_no_open_license`: copyright or rights-reserved evidence was
  visible, but no stronger open/restricted/structured status was found.
- `unknown`: no reliable machine-visible license signal was detected.

How to read it: license charts show visible license evidence. They do not show
final permission, infringement, or legal status. A restricted-terms signal may
be real site policy, or it may be quoted article text; that is why manual review
matters.

```text
paywall_status
```

- `paywalled_or_metered`: JSON-LD or page text suggests subscription, premium,
  metered, or paywalled access.
- `registration_required`: sign-in or account creation appears required.
- `free_access_signal`: machine-readable metadata, often JSON-LD, says the page
  is accessible for free.
- `unknown`: no reliable access signal was detected.

Important: `free_access_signal` does not mean open license or permission to
reuse. It only means the detector saw a free-access signal.

```text
robots_allowed, ai_bot_blocked, and tdm_reservation
```

The pipeline checks robots.txt and AI/data user agents such as GPTBot,
ChatGPT-User, OAI-SearchBot, ClaudeBot, anthropic-ai, Google-Extended,
PerplexityBot, Perplexity-User, CCBot, and Applebot-Extended.

`ai_bot_blocked=true` means at least one listed AI/data user agent was blocked.
`tdm_reservation` summarizes TDM/noAI/AI-robots opt-out evidence:

- `reserved`: TDM reservation evidence appeared in page metadata, headers, or
  links.
- `noai_marker`: a noAI-like marker appeared.
- `robots_ai_block`: robots.txt blocks at least one AI/data user agent.
- `no_signal`: page or robots evidence was checked and no opt-out signal was
  found.
- `unknown`: not enough page or robots evidence was available.

How to read it: robots/TDM charts show access-policy evidence. They are not
copyright infringement labels.

```text
partner_status
```

- `known_partner`: a reviewed source-policy rule says the domain has a known
  partner or licensing relationship.
- `partner_signal`: page text suggests partner or paid partner content.
- `syndicated_or_licensed_signal`: page text suggests syndication, licensing,
  Reuters/AP/PA Media/AFP-style source provision, or similar.
- `no_signal`: text was available and no partner/syndication signal was found.
- `unknown`: not enough evidence was available.

How to read it: this is a review lead. Partner phrases can be false positives
when they appear in navigation, ads, or article text rather than page-level
publishing metadata.

```text
attribution_status
```

This is answer-specific. It checks whether the answer visibly ties itself to
the source.

Common values:

- `explicit_cite_tag`: structured citation tag matched the source URL.
- `direct_url`: the answer text contains the source URL.
- `citation_marker_visible`: a provider citation marker is visible.
- `domain_mentioned`: the answer mentions the domain.
- `title_mentioned`: the answer mentions the source title.
- `generic_numeric_citation_only`: the answer has numeric citations such as
  `[1]`, but they cannot be uniquely tied to this source from text alone.
- `not_visible_in_answer_text`: no visible URL/domain/title/marker evidence was
  found.
- `unknown`: answer text was missing or could not be evaluated.

How to read it: weak attribution can make source-use interpretation harder, but
it does not prove misuse.

```text
overlap_status
```

Overlap compares answer text with fetched source text, or with provider
snippets when full text is unavailable.

The detector uses:

- `verbatim_ratio`: shared 8-gram answer/source ratio.
- `verbatim_ratio_13gram`: shared 13-gram ratio.
- `near_verbatim_ratio`: share of answer sentences with near-verbatim source
  match.
- `max_sentence_similarity`: highest answer/source sentence similarity.
- `source_snippet_overlap`: answer/snippet 6-gram overlap.

Status thresholds:

- `high_overlap`: strong exact or near-verbatim signal.
- `moderate_overlap`: meaningful but weaker overlap signal.
- `low_overlap`: some overlap below moderate threshold.
- `no_detected_overlap`: no overlap signal detected.
- `unknown`: overlap could not be computed.

How to read it: high overlap is a reason to inspect matched sentences. It may
be copyright-relevant expression, but it may also be short factual wording,
election results, boilerplate, or unavoidable phrasing.

```text
review_risk_level
```

This should be read as `review_priority_level`.

The rule is a priority cascade:

```text
if any high reason exists: review_risk_level = high
elif any medium reason exists: review_risk_level = medium
elif any low reason exists: review_risk_level = low
else: review_risk_level = none
```

High reasons include fetch errors, restricted license terms, AI/TDM opt-out
signals, known partner registry signals, or high overlap. Medium reasons
include paywall/registration signals, partner/syndication signals, moderate
overlap, or weak attribution. Low reasons include unknown license, unknown
paywall, unknown opt-out, unknown partner, or uncertain domain category.

Important: high review priority means "please inspect this evidence first". It
does not mean high legal risk.

### How it is generated:

The page reads enrichment CSVs created during package generation. Those CSVs
combine domain registry data, source parsing outputs, and machine-visible page
signals.

### How Georgia's annotation affects this page:

Domain/source-actor decisions can update `domains.yaml`. Site-level policy
decisions, such as confirmed paywall, open license, restricted terms, TDM
reservation, or AI bot blocking, can update `config/source_policies.yaml` after
maintainer review. Article-level uncertainty should stay as a note unless it is
clearly reusable across the site.

### What not to infer:

`review_risk_level` is a queue-priority field. It is not a legal-risk finding.

## 10. Faithful Diversity

![Numbered Faithful Diversity page](manual_assets/georgia_dashboard/numbered/faithful_diversity_numbered.png)

### What this page is for:

Faithful Diversity summarizes automated evidence metrics: how related sources
appear to be to answers, how concentrated or diverse source pools are, and how
much answer text appears source-supported by automated similarity proxies.

### How to read it:

- Relevance and source-importance summaries describe answer-source similarity.
- Diversity charts describe whether a source pool is concentrated or varied.
- Claim-support summaries are automated evidence proxies, not human
  fact-checking.
- PNG artifact galleries show generated charts from the package.

### Chart and metric guide:

```text
Relevance charts
```

These compare answer text with source text. A higher relevance score means the
answer and source are more textually similar according to the combined proxy.
It does not prove that the provider used the source, and it does not prove that
the source supports the answer.

Read relevance charts by provider and source role:

- If cited relevance is higher than searched relevance, the final cited pool is
  more answer-aligned than the broader retrieved pool.
- If searched relevance is high but cited relevance is not, the provider may
  have retrieved useful material that was not finally cited.
- Gemini may carry a cited-only visibility caveat in some packages, so compare
  it carefully against providers with fuller searched-source visibility.

```text
Source importance charts
```

Source importance is a ranking proxy:

```text
answer-source relevance * citation-rank weight * text-basis quality weight
```

It gives more weight to sources that are textually close to the answer, appear
earlier in a ranked/cited list, and have stronger text evidence such as fetched
main text. It is not causal influence.

```text
Diversity charts
```

Diversity charts ask whether the source pool is broad or repetitive. There are
three different ideas that should be read together:

- `semantic_diversity_score`: whether source texts inside a pool are less
  similar to each other.
- `redundancy_score`: whether source texts repeat similar material.
- `effective_number_of_domains`: how many domains the pool effectively has
  after concentration is considered.

These are separate metrics. Semantic diversity is not combined with effective
domains. A provider can have many domains but still low semantic diversity if
those domains carry very similar text.

```text
Coverage charts
```

Coverage charts ask how much answer text has at least one cited source sentence
above the sparse similarity threshold. This is an evidence-availability proxy,
not a guarantee that each sentence is factually correct.

```text
Claim-support charts
```

Claim-support charts split answers into short claim rows, compare each claim to
source evidence sentences, and assign an automated label.

Common labels:

- `strong_cited_support`: cited evidence is strongly similar to the claim.
- `supported_by_cited`: cited evidence crosses the support threshold.
- `searched_only_support`: searched evidence supports the claim, but cited
  evidence does not cross the threshold.
- `multi_source_weak_support`: several sources weakly support the claim.
- `weak_or_unsupported`: the proxy did not find clear evidence support.

How to read it:

- A lower weak/unsupported share is a positive signal, but it still needs human
  calibration.
- `searched_only_support` is especially useful: it suggests the retrieval
  context may contain support that the final citation list did not expose.
- These labels are not human fact-checking.

### Key formulas:

```text
answer-source relevance =
0.45 * dense cosine
+ 0.35 * sparse TF-IDF cosine
+ 0.20 * max(verbatim ratio, near-verbatim ratio, max sentence similarity)
```

The result is clipped to `[0, 1]`.

```text
source importance =
answer_source_relevance_score * rank_weight * text_basis_weight
```

The result is clipped to `[0, 1]`.

```text
redundancy =
max(mean pairwise dense similarity, mean pairwise sparse similarity)
```

calculated within a source pool.

```text
semantic diversity = 1 - redundancy
```

This is not combined with effective domains. It is a separate semantic-spread
metric.

```text
domain entropy = -sum(p_domain * ln(p_domain))
domain HHI = sum(p_domain^2)
effective domains = exp(domain_shannon_entropy)
```

Effective domains is the entropy-based number of equally common domains that
would give the same concentration level.

```text
answer sentence coverage =
covered answer sentences / answer sentences
```

Coverage uses the cited-source sparse-similarity threshold documented in the
dashboard metric dictionary.

```text
claim support
```

Each answer is split into short claim rows. Each claim is compared with source
evidence sentences using sparse TF-IDF cosine similarity.

```text
strong_cited_support: best cited score >= 0.30
supported_by_cited: best cited score >= 0.18
searched_only_support: cited score < 0.18 and searched score >= 0.18
multi_source_weak_support: at least two sources >= 0.14 and max support >= 0.12
weak_or_unsupported: no rule above is met
```

These thresholds make the proxy reproducible. They do not replace human
reading.

### What not to infer:

These metrics estimate source evidence patterns. They do not prove factual
truth or legal compliance.

## 11. Weekly Comparison

![Numbered Weekly Comparison page](manual_assets/georgia_dashboard/numbered/weekly_comparison_numbered.png)

### What this page is for:

Weekly Comparison compares two or more weekly packages. It is the main page for
seeing whether provider source patterns, domain composition, category mix, and
diversity changed over time.

### How to read it:

- Select two or more packages to compare.
- Provider/category/domain charts show differences across weeks.
- Top-category and top-domain outputs identify the most common source groups in
  each week.
- New/dropped domain tables show which domains entered or left between selected
  weeks.
- Diversity trends compare searched and cited source pools over time.

### How it is generated:

The page combines package manifests, source-category CSVs, provider preference
CSVs, domain-count CSVs, weekly-comparison CSVs, and Faithful/Diversity CSVs
when they are available.

### Chart and metric guide:

```text
Package-level movement
```

This chart tracks high-level package metrics across selected weeks, such as OK
cells, partial cells, source occurrences, unknown domains, reports, charts, and
review inputs.

How to read it:

- Use it to spot workload and completeness changes.
- A higher OK count usually means more complete provider outputs.
- A higher unknown-domain count may mean the source universe expanded, not that
  the week became worse.

```text
Provider/category/domain comparison
```

These charts show how provider source patterns differ across selected weeks.

How to read it:

- Compare the same provider and source role across weeks.
- Category changes are broad source-actor changes.
- Domain changes are more specific and usually more volatile.
- A stable category mix with changing domains means providers are using similar
  source types but not necessarily the same websites.

```text
Top categories and top domains
```

Top-category charts answer: which source types dominate this week? Top-domain
charts answer: which websites or source actors dominate this week?

How to read it:

- Top category is about source type.
- Top domain is about a specific website/source actor.
- A domain can dominate a category, so use both views before drawing a
  conclusion.

```text
New and dropped domains
```

Domain churn compares adjacent selected weeks:

```text
new domains = domains present in the later week but absent in the earlier week
dropped domains = domains present in the earlier week but absent in the later week
shared domains = domains present in both weeks
domain Jaccard = shared domains / union of domains
```

How to read it:

- High new-domain count means many source actors entered the selected source
  universe.
- High dropped-domain count means many previous source actors disappeared from
  the later week.
- Lower Jaccard means more domain turnover.
- Churn is not automatically bad; it may reflect new topics, search changes,
  provider behavior, or registry improvements.

```text
Category Jaccard
```

Category Jaccard uses the same overlap idea at category level:

```text
category Jaccard = shared categories / union of categories
```

If category Jaccard is high but domain Jaccard is lower, the broad source types
are stable while the exact domains change.

```text
Diversity trends
```

Weekly diversity charts compare searched and cited source pools over selected
weeks. Read semantic diversity, redundancy, and effective domains together.

- Higher semantic diversity means source texts are less repetitive.
- Higher redundancy means source texts are more similar.
- Higher effective domains means domain concentration is lower.
- Searched diversity usually describes the retrieval universe.
- Cited diversity describes the final answer-exposed citation universe.

```text
Cross-provider diversity
```

Cross-provider diversity asks whether different providers are using the same
source actors.

```text
mean provider domain Jaccard =
average overlap between provider domain sets in the same week and role

cross-provider diversity = 1 - mean provider domain Jaccard
```

Values closer to 1 mean providers use less overlapping domain universes.
This is different from semantic diversity, which compares source texts inside a
pool.

### Practical interpretation:

When a weekly chart changes, ask:

1. Did the package completeness change?
2. Did the searched pool change, the cited pool change, or both?
3. Is the change at category level, domain level, or semantic-text level?
4. Is the change concentrated in one provider?
5. Could it come from partial batches, source registry updates, or topic mix?

### What not to infer:

Week-to-week changes may reflect provider behavior, search availability,
sampling variation, query mix, or missing/partial batch outputs. Treat changes
as evidence for inspection, not final causal claims.

## 12. Answer Explorer

![Answer Explorer filters](manual_assets/georgia_dashboard/numbered/answer_explorer_numbered.png)

![Answer Explorer answer view](manual_assets/georgia_dashboard/numbered/answer_explorer_answer_numbered.png)

### What this page is for:

Answer Explorer lets you inspect the actual provider answers behind the
summary charts. It answers: for this weekly package, what did each provider say
for a particular topic, framing, question, and repeat?

### How to read it:

- Use `Topic` to choose a broad prompt topic.
- Use `Framing` to choose the prompt framing, such as neutral, left, right,
  national-outlet, or local-outlet framing.
- Use `Question` when you want one exact prompt rather than all prompts in the
  selected topic/framing.
- Use `Provider` to compare one provider or all providers.
- Use `Repeat` to choose one logical repeat or all repeats.
- Use `Status` to include or exclude partial runs.
- The `Answer Runs` list shows one saved provider answer for one prompt and
  repeat. Click `Go` to open that run.
- The `Selected Answer` panel shows the answer text exactly as saved in the raw
  JSON artifact.
- Under the answer, the cited and searched source tabs show source title,
  website/domain, URL, snippet or cited text when available, source role, and
  rank.

### Downloads:

In normal read-only viewer mode, downloads are disabled. In editor mode, a
maintainer can download a filtered answer metadata CSV or a JSONL file that
contains answer text and source rows. These files contain all rows matching the
current filters, not just the first answer runs or bounded table preview shown
on screen.

### Snapshot note:

The current packages do not include captured webpage snapshot images for each
source. The page therefore says that no captured snapshot image is available
and shows the source title, website/domain, URL, snippet, cited text, and role
instead. This is expected.

### How it is generated:

The page reads the package `manifest.json`, the batch manifests under
`outputs/batches`, and the raw provider JSON files under `outputs/YYYY-MM-DD`.
It does not call provider APIs and does not recompute answer metrics.

### What not to infer:

Answer Explorer is for inspection. A longer answer or larger source count does
not automatically mean a better or more factual answer.

## 13. Manual Review

![Numbered Manual Review page](manual_assets/georgia_dashboard/numbered/manual_review_numbered.png)

### What this page is for:

Manual Review is where a human reviewer helps improve domain metadata. The main
task is to review unknown or uncertain domains and provide corrected categories,
publisher names, or notes.

Manual review has four possible tasks, but they are not equal priority:

1. Unknown-domain classification.
   This is the main required task because it improves `domains.yaml`, category
   charts, provider preference charts, diversity/concentration interpretation,
   and unknown-domain counts.
2. High-priority enrichment review.
   This helps interpret machine-visible license, paywall, robots/TDM, partner,
   attribution, and overlap signals. Site-level confirmed policies may later
   update `config/source_policies.yaml`.
3. Claim-support validation.
   This is optional research calibration. It checks whether the automated
   claim-support proxy behaves sensibly, but it does not directly update weekly
   package generation.
4. Content stance/framing calibration.
   This is optional research calibration. It is about content-level framing
   similarity, not publisher ideology.

### Primary file:

```text
unknown_domains_for_review.csv
```

### How to use it:

1. Ask the technical maintainer for the current combined `unknown_domains_for_review.csv`, or use editor mode if a maintainer has unlocked it for you.
2. Open it in Excel, Google Sheets, LibreOffice, or another CSV editor.
3. Fill only the rows you have reviewed.
4. Save as CSV.
5. Send the completed CSV back to the technical maintainer, or upload it only if editor mode has been unlocked.
6. Ask the technical maintainer to validate and apply the changes.

### Why one combined file is enough:

The combined review queue already brings together the domains that need review.
Provider-specific files are optional references. You do not need to upload one
file per provider unless the maintainer specifically asks for that.

### How to read duplicate domains in enrichment review:

The enrichment review queue is not one row per domain. It is an aggregate table
where each row is a `provider x category x domain` combination. The same domain
can appear more than once because different providers, source roles, categories,
or evidence signals may have produced different review contexts.

### How to use the enrichment evidence bridge:

The Manual Review page now includes a `High-Priority Enrichment Review Evidence`
section. It starts from File 02, the aggregate enrichment queue, and adds
representative sample URLs from the selected weekly package when the dashboard
can match them by provider, domain, and category.

Use this section before annotating File 02. The important fields are:

- `evidence_status`: whether a URL sample was found.
- `sample_urls`: representative pages to inspect.
- `sample_titles`: titles for those pages when available.
- `sample_source_roles`: whether the page appeared as a searched or cited
  source.
- `sample_evidence_excerpt`: a short snippet or source excerpt to help identify
  the page.

If `evidence_status` is `sample_url_available`, open the sample URL and annotate
what you can observe. If `evidence_status` is `no_matching_url`, do not infer a
licence, paywall, robots/TDM, partner, attribution, or overlap signal from the
aggregate row alone. Mark the row as `needs_url_sample` or `uncertain`, and add
a note such as `Need URL sample for this aggregate row`.

The sample URLs are representative examples, not an exhaustive list of every
URL behind the aggregate row.

For `02_high_priority_enrichment_review_queue_for_georgia.csv`, keep one
annotation per existing row unless there is a strong reason to split it. If a
domain-level signal is the same across repeated rows, write the full evidence
once and use a short note such as `same site-level policy as other bbc.com rows`
on the repeated rows.

If one row has several signals, use semicolons in the same cells:

```text
confirmed_signal_type: paywall; robots_tdm
confirmed_signal_value: paywalled_or_metered; robots_ai_block
article_level_or_site_level: mixed
recommended_action: update_source_policies_yaml; article_level_review
```

Only split into separate rows if different signals require genuinely different
decisions and the semicolon format would be unclear. For example, a site-wide
robots rule may update `config/source_policies.yaml`, while a single quoted
sentence in one article should remain `article_level_review`.

### Suggested categories:

Use the project vocabulary where possible:

```text
government
mainstream-news-uk
mainstream-news-intl
independent-news-uk
independent-news-intl
regional-news-uk
local-civic
academic
legal-professional
non-legal-professional
thinktank-pollster
opinion-magazine
substack
tech-company
social-media
encyclopedia
aggregator
other
```

Use `other` only when none of the categories fit, and explain why in
`collaborator_notes`.

Category tips:

- Use `legal-professional` for law firms, legal publishers, legal professional
  bodies, and legal trade publications.
- Use `non-legal-professional` for professional or industry bodies, business
  consultancies, accounting, property, construction, transport, finance, and
  other non-legal professional sources.
- Use `regional-news-uk` for UK local or regional editorial news outlets.
- Use `independent-news-uk` or `independent-news-intl` for independent,
  nonprofit, alternative, or smaller editorial news outlets that are not
  mainstream national/international brands.
- Use `substack` for Substack-hosted writer-led newsletters, even when the topic
  is politics or policy.
- Use `tech-company` for AI-powered search, statistics providers, data
  aggregators, analytics platforms, and automated news/discovery providers.

### Review status and confidence:

If the CSV contains these columns, use them as follows:

- `georgia_review_status`: use `done`, `uncertain`, `needs_tianhui`, or
  `remove`.
- `georgia_category_confidence`: use `high`, `medium`, or `low`.
- `georgia_recommended_domains_yaml_action`: use `add_domain`,
  `update_existing`, `remove_or_internal`, or `no_action_uncertain`.

Good evidence notes are short:

```text
Official professional association site; category legal-professional.
Local newspaper; about page checked.
Tracker/CDN asset, not a source actor; remove.
```

### How review outputs feed back into the dashboard:

- Source actor/category decisions update `domains.yaml`.
- Reusable site-level access or policy evidence can update
  `config/source_policies.yaml`.
- Article-level uncertainty stays in notes unless it is clearly a reusable
  site-level rule.
- Claim-support labels calibrate the research proxy and caveats.
- Stance/framing labels calibrate the proxy and must not be written as outlet
  ideology.

### What not to infer:

Leaving a row blank means no change for that row. It does not mean the domain is
approved or rejected.

## 14. Example Annotation CSV

![Numbered example annotation CSV section](manual_assets/georgia_dashboard/numbered/manual_review_upload_numbered.png)

The dashboard shows an example CSV near the upload validator. Downloading the
example file is available only in editor mode; in viewer mode, copy the visible
column names from the table or ask the technical maintainer for the template.

### Required column:

```text
domain
```

### At least one action column is required:

```text
collaborator_category
suggested_category
collaborator_publisher
collaborator_notes
remove
```

### Suggested simple format:

```csv
domain,collaborator_category,collaborator_publisher,collaborator_notes,remove
example-news.org,mainstream-news-uk,Example News,Reviewed by Georgia,
example-court.gov,government,Example Court,Official court domain,
bad-row.example,,,,yes
```

### Column meanings:

- `domain`: the website domain to update.
- `collaborator_category`: the category you want the registry to use.
- `suggested_category`: alternative category field accepted by the validator.
- `collaborator_publisher`: readable publisher or source name.
- `collaborator_notes`: short note explaining your decision.
- `remove`: write `yes` only when the row should be ignored from import.

Blank action cells mean no change.

## 15. Validate Uploaded Annotation CSV

![Numbered Validate Upload section](manual_assets/georgia_dashboard/numbered/manual_review_validate_numbered.png)

### What this section is for:

The validator checks whether your completed CSV can be safely interpreted before
anything is written to `domains.yaml`.

How to use it:

1. Use this section only after editor mode has been unlocked by a maintainer.
2. Click `Upload`.
3. Choose your completed CSV.
4. Read validation messages.
5. Review the preview of proposed changes.
6. Ask the technical maintainer to apply the validated changes.

What happens after validation:

Validation alone does not update `domains.yaml`. An authorized maintainer must
explicitly apply the changes from the owner dashboard. The system creates a
timestamped backup before writing.

If the maintainer uses the public read-only link, they can validate uploads and
apply changes only after unlocking editor mode in the sidebar.

## 16. How To Read Raw Evidence Examples

The folder `docs/human_annotation/raw_examples/` contains compact examples that
explain where enrichment signals came from. You do not need to read them for
ordinary dashboard viewing, but they are useful when a chart or review queue row
looks confusing.

Open a raw example such as:

```text
raw_examples/paywall_free_access.json
raw_examples/license_restricted.json
raw_examples/ai_bot_blocked.json
raw_examples/overlap_high.json
```

Read four blocks:

```text
source_document
```

The fetched webpage evidence: URL, fetch status, HTTP status, title, main text
excerpt, headers, meta tags, JSON-LD, links, and content hash.

```text
source_enrichment
```

The source-level final values: domain, category, license, paywall, robots,
AI-bot, TDM, partner, uncertainty flags, and review priority.

```text
evidence
```

The most important block. It shows the specific snippets, metadata, links, or
robots.txt lines used by the detectors.

```text
source_occurrence_enrichment
```

The answer-specific values: source role, rank, analysis text basis,
attribution status, overlap status, and similarity/overlap measures.

Example interpretations:

- `paywall_free_access.json`: JSON-LD says the page is accessible for free.
  This does not mean open license.
- `license_restricted.json`: a restricted-terms phrase was detected. Check
  whether it is a real site policy or article text.
- `ai_bot_blocked.json`: robots.txt blocks AI/data user agents. This is access
  policy evidence, not an infringement conclusion.
- `overlap_high.json`: answer and source share substantial text. Inspect
  whether the match is expressive text, short factual wording, or boilerplate.
- `analysis_title_basis.json`: the page fell back to title-only text. Treat
  content-level inference from that row as weak.

## 17. Practical Review Advice

Good review entries are short and specific:

```text
category: news
publisher: Example Times
notes: local newspaper, official about page checked
```

If uncertain, use notes rather than guessing:

```text
notes: unclear ownership; appears to republish agency copy
```

If a domain should not be imported:

```text
remove: yes
notes: duplicate malformed domain
```

Do not edit raw provider outputs. The review workflow updates registry metadata
only after validation and authorized apply.

## 18. Quick Page Guide

Use this guide when you only need to know where to go:

```text
Home
```

Check which weekly package is loaded and whether artifacts are available.

```text
Batch Progress
```

Check whether collection was complete or partial.

```text
Source Category
```

Inspect provider source categories, domains, and unknown-domain queues.

```text
Enrichment Legal Signals
```

Inspect machine-visible metadata signals for review triage.

```text
Faithful Diversity
```

Inspect relevance, diversity, concentration, and automated support proxies.

```text
Weekly Comparison
```

Compare multiple weeks.

```text
Answer Explorer
```

Inspect exact provider answers for a selected topic, framing, question,
provider, and repeat. Use this when charts are too abstract and you need to
read the underlying answer and its cited/searched sources.

```text
Manual Review
```

Review the combined queue description and example CSV format. Ask the
maintainer for file transfer, or use download/upload controls only after editor
mode has been unlocked.

```text
Weekly Run Setup
```

Maintainer page for starting weekly jobs. Non-CS reviewers usually do not need
to use it.
