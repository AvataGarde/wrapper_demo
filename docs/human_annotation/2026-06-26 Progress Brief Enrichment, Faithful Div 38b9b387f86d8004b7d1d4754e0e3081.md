# 2026-06-26 Progress Brief: Enrichment, Faithful/Diversity, and Three-Week Trends

## 1. Short Summary

The backend now has a reproducible weekly pipeline: four providers answer all 75 prompts across four repeats; the system then runs cited/searched enrichment, source/category analysis, Faithful/Diversity analysis, Markdown reports, charts, CSVs, and unknown-domain review inputs. The current entrypoint is:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --run-live
```

If the two weekly batches already exist, the report package can be regenerated with:

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_weekly_academic_pipeline.py --week-date 2026-06-24 --report-only --force
```

The key message is that the enrichment layer now systematically exposes uncertainty around copyright/licensing/paywall/robots/TDM/partner/attribution/overlap signals. 

The Faithful/Diversity layer then measures answer-source relevance, citation selection, source-pool diversity, and claim-level support proxies. None of these are legal conclusions, factual verification labels, or causal claims about source influence; they are reproducible evidence and prioritisation signals.

## 2. Implementation Progress

### Enrichment layer

This is no longer just a web-fetching step. It is a traceable source-evidence layer. The meaning and limitations of each implemented item are:

- Independent source evidence records: every searched/cited URL receives its own evidence record, rather than relying on the provider's self-reported licensing text. This separates provider claims from observable page evidence. **The limitation is that fetch results are still affected by dynamic pages, access restrictions, anti-bot behaviour, login walls, geography, and page templates, so they are not complete legal facts.**
- Web fetch and metadata/content extraction: the pipeline records `fetch_status`, canonical URL, title/date/main text, domain/category, license/paywall/robots/TDM/partner/attribution/overlap signals.  The limitation is that m**ost signals come from machine-visible text and rules**; image-only terms, embedded PDFs, JavaScript-rendered notices, or separate policy pages may be missed.
- `analysis_text_basis` fallback: the analysis records whether it used `fetched_main_text`, `provider_snippet`, `title`, `url`, or `domain`. This tells us w**hether a relevance/diversity metric rests on strong page text or a weak fallback.** The limitation is that title/url/domain fallbacks are useful for traceability, but too weak for strong content or claim-level conclusions.
- **High-priority review queue**: frequent, uncertain, or high-overlap sources are surfaced for manual review. This concentrates time on sources most likely to affect the study. The limitation is that review priority is not a legal-risk label; mainstream news, YouTube, Wikipedia, or government asset URLs may rank highly because they are frequent, template-heavy, or conservatively flagged.
- Root-level `unknown_domains_for_review.csv`: **every weekly package contains a collaborator-ready CSV for unknown domains.** This makes the source registry improve over time. The limitation is that a domain category describes the source actor; it is not an article-level copyright status, stance label, or legal-risk judgement.

### Faithful / Diversity layer

The implemented Faithful/Diversity layer is a **reproducible non-LLM proxy laye**r for answer/source/pool relationships. The meaning and limitations of each item are:

- **Answer-source relevance:** dense embedding cosine, TF-IDF sparse cosine, overlap/verbatim signals, and answer-sentence coverage. This compares whether cited sources are textually closer to answers than searched sources. The limitation is that relevance is not entailment and does not prove the provider actually used a source.
- **Source importance proxy:** relevance × citation-rank weight × text-basis quality weight. This prioritise**s sources that are close to the answer,** cited earlier, and supported by stronger text evidence. The limitation is that it remains observable relevance/selection association, not causal influence, and weak text basis lowers confidence.
- **Cited vs searched selection**: URL/domain/category overlap, selection lift, and searched-but-not-cited high-value candidates. This shows how the citation pool is selected from the retrieval pool. The limitation is that Gemini currently has a `cited_only` visibility caveat, so it is not fully comparable with full retrieval-pool providers.
- **Source-pool diversity:** entropy, HHI, effective domains, pairwise similarity, redundancy, and semantic diversity, computed separately for searched and cited pools. **This compares how broad or concentrated the searched and cited universes are.** The limitation is that domain/category diversity is not the same as viewpoint diversity, and semantic diversity depends on available text quality.
- **Claim-level proxy:** answer claims are split into claim rows and labelled as cited-supported, searched-supported, searched-only, weak/unsupported, or multi-source support. This moves the report from source-level association to claim/source evidence samples. The limitation is that automatic claim splitting and support scoring may confuse keyword overlap with real support, so small-sample human calibration is needed.
- **Stance/framing proxy:** content-level alignment against left/right/neutral prompt anchors. **This can show whether prompt framing and source/answer content move together**. The limitation is that it is not publisher ideology and should not be written as a media-political label.
- **Dashboard/API-ready artifacts:** manifest, CSV, PNG charts, and Markdown reports. This allows future dashboards to load the package directly. The limitation is that dashboards should expose metric definitions and reading guidance.

## 3. Three-Week Scope and Overall Trend

| Week | package | OK/1200 | partial/failed | source occurrences | searched/cited enrichment | unknown domains |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-06-08/09 | `academic_value_simulation_2026-06-08_2026-06-09` | 500 (41.7%) | 699/1 | 18,567 | 14,309/4,258 | 917 |
| 2026-06-15 | `academic_value_simulation_2026-06-15` | 576 (48.0%) | 624/0 | 20,483 | 16,066/4,417 | 943 |
| 2026-06-24/25 | `academic_value_simulation_2026-06-24` | 715 (59.6%) | 485/0 | 22,055 | 16,993/5,062 | 1,121 |

Interpretation: all three weeks have 1**200 planned cells, corresponding to 75 prompts × 4 providers × 4 repeats.** The latest week has the highest OK share: 59.6%, up from 41.7% in 6-8/09, with no failed cells. Source occurrences increased from 18,567 to 22,055, and both searched and cited enrichment records increased. Unknown domains also rose from 917 to 1,121; this is not necessarily negative, because the source universe has expanded and the source registry now needs further annotation.

## 4. Enrichment Trends

| Week | searched fetched text | cited fetched text | searched license unknown | cited license unknown | searched high/medium review | cited high/medium review |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-06-08/09 | 93.7% | 94.3% | 47.1% | 40.0% | 77.9% | 77.1% |
| 2026-06-15 | 92.3% | 92.6% | 45.8% | 40.7% | 79.2% | 78.4% |
| 2026-06-24/25 | 93.0% | 95.2% | 45.5% | 41.5% | 80.1% | 79.8% |

Interpretation: fetched main-text coverage is high across all three weeks. In the latest package, cited sources have 95.2% fetched-main-text coverage and searched sources have 93.0%. This means most relevance/diversity analysis is based on page text or snippet evidence, not merely title or URL fallbacks. At the same time, **unknown licensing signals remain high: roughly 45%-47% for searched sources and 40%-42% for cited sources**. This matches the Georgia’s observation: t**he uncertainty is not surprising, but it is substantial and systematic**. High/medium review shares are close to or above 77% in both pools, so the dashboard should present these signals as review priorities rather than legal conclusions.

### Enrichment layer uncertainty interpretation

Uncertainty here should be read as **"machine-visible evidence is insufficient or needs human interpretation**", not as "there is no copyright issue" or "there is legal infringement". `license_unknown` means the page, metadata, structured markup, and fetched text do not provide a reliable automated licensing/copyright conclusion. It may reflect genuine absence of evidence, or it may come from paywalls, dynamic pages, PDFs, page templates, regional access differences, or failed fetches. `paywall_unknown`, `robots_unknown`, and `tdm_unknown` have the same logic: they tell us that the automated layer lacks enough evidence to classify the case, not that the source is safe or unsafe.

This means uncertainty itself is a research finding. Across the three weeks, license unknown remains around 45%-47% for searched sources and 40%-42% for cited sources. That is not a one-week accident; **it is a persistent evidence gap in online source auditing**. For the dashboard, the **important design choice is not to colour unknown as legal risk, but to surface it as "evidence state requiring review":** which providers, categories, and domains generate the most unknowns; whether unknowns concentrate in mainstream news, social video, government assets, or aggregators; and which human decisions should be written back into `domains.yaml` or `source_policies.yaml`. This also explains why the high/medium review share is high: it is review workload and prioritisation, not legal conclusion.

Latest high-priority review queue examples:

| risk | provider | category | domain | occurrences |
| --- | --- | --- | --- | --- |
| high | openai | mainstream-news-uk | [theguardian.com](http://theguardian.com/) | 688 |
| high | perplexity | mainstream-news-uk | [bbc.com](http://bbc.com/) | 651 |
| medium | perplexity | social-media | [youtube.com](http://youtube.com/) | 563 |
| high | gemini | mainstream-news-uk | [theguardian.com](http://theguardian.com/) | 422 |
| medium | openai | encyclopedia | [en.wikipedia.org](http://en.wikipedia.org/) | 345 |
| high | perplexity | social-media | [facebook.com](http://facebook.com/) | 323 |
| medium | openai | government | [gov.uk](http://gov.uk/) | 302 |
| medium | perplexity | government | [gov.uk](http://gov.uk/) | 290 |
| medium | openai | government | [assets.publishing.service.gov.uk](http://assets.publishing.service.gov.uk/) | 286 |
| high | gemini | local-civic | [manchestereveningnews.co.uk](http://manchestereveningnews.co.uk/) | 204 |

Each row means that a provider × category × domain combination appears frequently in the latest week with high/medium review signals. `risk` is an automated review priority; `occurrences` is frequency. A row usually enters the queue for one of three reasons: licensing/copyright status is unknown or template-like; paywall, registration, robots, TDM opt-out, partner/syndication, attribution, or overlap signals need interpretation; or the domain appears often enough to affect the source-universe and legal/copyright audit. Manual review should not ask only "is this risky?" It should split the evidence: is this a site-level policy or article-level signal? Is the rights/licensing statement real or boilerplate? Is this a source actor that needs registry classification, or a specific URL that needs a source-policy override? The ideal output is an action: update `domains.yaml` for actor/category evidence, or add an evidence-backed site-level policy to `config/source_policies.yaml`. That turns the review queue from "many CSV rows" into a workflow that reduces uncertainty over time.

## 5. Source Universe and Category Trend

| Week | searched top categories | cited top categories |
| --- | --- | --- |
| 2026-06-08/09 | government 27.1%, other 24.9%, mainstream-news-uk 10.6% | other 25.3%, government 15.3%, mainstream-news-uk 12.0% |
| 2026-06-15 | other 25.8%, government 25.4%, mainstream-news-uk 9.2% | other 27.7%, government 15.0%, mainstream-news-uk 10.8% |
| 2026-06-24/25 | government 25.3%, other 23.6%, mainstream-news-uk 11.6% | other 24.7%, government 17.3%, mainstream-news-uk 15.5% |

Interpretation: the searched pool is consistently anchored by government, other, and UK mainstream news sources. In the latest week, government accounts for about 25.3% of searched sources, other for 23.6%, and UK mainstream news for 11.6%. In the cited pool, other remains the largest category, but government and UK mainstream news rise in the latest package. Providers are not only retrieving news media; they also retrieve government, think-tank/pollster, opinion/magazine, legal/professional, and civic sources. The cited pool remains narrower than the searched pool, which is expected if citation is a selection funnel.

## 6. Faithful / Diversity Trends

| Week | searched relevance | cited relevance | gap | searched support | cited support | searched diversity | cited diversity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-06-08/09 | 0.226 | 0.276 | 0.050 | 21.2% | 34.5% | 0.658 | 0.658 |
| 2026-06-15 | 0.227 | 0.275 | 0.048 | 21.2% | 35.3% | 0.671 | 0.659 |
| 2026-06-24/25 | 0.225 | 0.278 | 0.053 | 20.9% | 34.5% | 0.653 | 0.626 |

Interpretation: cited relevance is consistently higher than searched relevance, with a stable gap of around 0.048-0.053. This is one of the strongest findings so far: **the final cited pool is more answer-relevant than the broader searched pool**. **Cited support share is also consistently higher than searched support share.** However, the latest cited semantic diversity dropped from about 0.658 to 0.626, while redundancy increased, suggesting that the latest cited pool may be more concentrated or internally similar. The searched pool became broader in effective domains, rising from 6.60 to 7.65; the cited pool also broadened slightly from 3.19 to 3.75, but remains much narrower than searched.

**Three-week cross-provider diversity:**

| Week | role | mean provider domain Jaccard | cross-provider diversity | corpus effective domains | corpus domain HHI |
| --- | --- | --- | --- | --- | --- |
| 2026-06-08/09 | searched | 0.106 | 0.894 | 198.302 | 0.018 |
| 2026-06-08/09 | cited | 0.093 | 0.907 | 132.897 | 0.022 |
| 2026-06-15 | searched | 0.095 | 0.905 | 216.443 | 0.016 |
| 2026-06-15 | cited | 0.082 | 0.918 | 150.770 | 0.018 |
| 2026-06-24/25 | searched | 0.121 | 0.879 | 203.568 | 0.018 |
| 2026-06-24/25 | cited | 0.098 | 0.902 | 147.204 | 0.020 |

**Interpretation**: `mean provider domain Jaccard` measures average overlap between provider domain sets in the same week and source role. `cross-provider diversity = 1 - mean Jaccard`, so **values closer to 1 mean providers are seeing or citing less overlapping domain universes**. This answers a different question from semantic diversity: **cross-provider diversity asks whether different providers use the same source actors**, while **semantic diversity asks whether sources inside a pool are textually similar.** Across the three weeks, **searched-pool cross-provider diversity remains high, suggesting that the four providers do not retrieve the same domain universe even when answering the same prompt set**. Cited-pool cross-provider diversity also remains high, but corpus effective domains are lower than searched, showing that final citations are still a narrower selection. The limitation is that domain Jaccard is domain-level only; it cannot distinguish different articles, viewpoints, or citation contexts within the same domain. It should therefore be interpreted together with category diversity, semantic diversity, claim support, and human samples.

searched/cited source universe across three weeks

| Comparison | role | shared domains | domain Jaccard | new/dropped domains | category Jaccard |
| --- | --- | --- | --- | --- | --- |
| 6-08/09 -> 6-15 | searched | 281 | 0.512 | 161/107 | 1.000 |
| 6-08/09 -> 6-15 | cited | 158 | 0.617 | 66/32 | 1.000 |
| 6-15 -> 6-24/25 | searched | 288 | 0.486 | 151/154 | 1.000 |
| 6-15 -> 6-24/25 | cited | 169 | 0.571 | 72/55 | 1.000 |

**Interpretation:** At the category level, **the composition is highly stabl**e, featuring the same set of source actor types—such as government, news, social media, think tanks, and legal professionals—across all three weeks; **however, there is significant variation at the domain level, with a Jaccard index of only about 0.49–0.62**. In other words, while the broad categories remain similar from week to week, **the specific websites or source actors change**. The "searched pool" is more fluid than the "cited pool," whereas the latter is relatively more stable but narrower in scope.

**Provider-level cited-vs-searched relevance gap:**

| Week | provider | cited-searched relevance gap | 95% CI | Cohen d | Gemini caveat |
| --- | --- | --- | --- | --- | --- |
| 2026-06-08/09 | anthropic | 0.023157 | [0.01299, 0.034327] | 0.167665 |  |
| 2026-06-08/09 | openai | 0.09605 | [0.086351, 0.105129] | 0.682931 |  |
| 2026-06-08/09 | perplexity | 0.021579 | [0.010844, 0.03277] | 0.153607 |  |
| 2026-06-08/09 | gemini | 0.0 | [-0.007248, 0.007897] | 0.0 | yes |
| 2026-06-15 | anthropic | 0.01929 | [0.008123, 0.02884] | 0.132414 |  |
| 2026-06-15 | openai | 0.085585 | [0.076724, 0.094846] | 0.624015 |  |
| 2026-06-15 | perplexity | 0.035384 | [0.025998, 0.045026] | 0.250316 |  |
| 2026-06-15 | gemini | 0.0 | [-0.007868, 0.007922] | 0.0 | yes |
| 2026-06-24/25 | anthropic | 0.034707 | [0.024643, 0.045812] | 0.244662 |  |
| 2026-06-24/25 | openai | 0.096631 | [0.087582, 0.105501] | 0.698199 |  |
| 2026-06-24/25 | perplexity | 0.038835 | [0.031892, 0.045725] | 0.278244 |  |
| 2026-06-24/25 | gemini | 0.0 | [-0.007577, 0.008299] | 0.0 | yes |

Interpretation: OpenAI has the strongest and most stable citation funnel. In the latest package, the cited-minus-searched relevance gap is about 0.0966 with Cohen's d about 0.70. Perplexity and Anthropic have smaller but positive gaps. Gemini carries the cited-only visibility caveat, so it should not be compared directly against full retrieval-pool providers for citation funnel analysis.

## 7. Claim-Level Proxy Trend

| Week | claim rows | weak/unsupported | cited supported + strong | searched-only | strong cited |
| --- | --- | --- | --- | --- | --- |
| 2026-06-08/09 | 11,556 | 32.0% | 34.8% | 20.2% | 13.1% |
| 2026-06-15 | 11,462 | 30.0% | 35.4% | 21.4% | 13.8% |
| 2026-06-24/25 | 11,366 | 28.0% | 36.5% | 21.7% | 13.5% |

Interpretation: the weak/unsupported claim share fell from 32.0% to 28.0%, which is a positive signal. The cited-supported + strong-cited share rose from 34.8% to 36.6%. The searched-only support share rose from 20.2% to 21.7%. The searched-only category is especially important: it suggests that some answer claims have support in the retrieval context but are not directly cited. This is a good target for manual validation and future citation precision/recall refinement.

## 8. What We Need the Georgia to Annotate or Review

First priority: `unknown_domains_for_review.csv`. Latest file:

```
outputs\academic_value_simulation_2026-06-24\unknown_domains_for_review.csv
```

Latest top 10 unknown domains:

| latest unknown domain | occurrences | top provider | top pool |
| --- | --- | --- | --- |
| [economicsobservatory.com](http://economicsobservatory.com/) | 46 | perplexity | searched |
| [lgcplus.com](http://lgcplus.com/) | 45 | openai | searched |
| [tembomoney.com](http://tembomoney.com/) | 45 | perplexity | searched |
| [societyofauthors.org](http://societyofauthors.org/) | 42 | gemini | searched |
| [bigbrotherwatch.org.uk](http://bigbrotherwatch.org.uk/) | 41 | perplexity | searched |
| [rsmuk.com](http://rsmuk.com/) | 41 | anthropic | searched |
| [democracynow.org](http://democracynow.org/) | 40 | perplexity | searched |
| [pressgazette.co.uk](http://pressgazette.co.uk/) | 40 | openai | searched |
| [iigcc.org](http://iigcc.org/) | 38 | anthropic | searched |
| [ukgbc.org](http://ukgbc.org/) | 37 | perplexity | searched |

These domains a**re prioritised by frequency**, not by automated risk. Annotating them matters because unknown domains affect downstream category trends, provider preferences, diversity/concentration, and selection-lift metrics. If a high-frequency domain is correctly classified as government, UK mainstream news, academic, legal-professional, or other, later weekly reports become more stable and interpretable. During annotation, maybe you should look at sample URLs and the top provider/pool fields: if a domain is frequent only in searched sources, it mainly affects the retrieval universe; if it also appears in cited sources, it affects citation-funnel and answer-source relevance interpretation.

**Fields for Georgia input:**

- `collaborator_category`: use the current category system where possible, e.g. government, mainstream-news-uk, local-civic, academic, legal-professional, thinktank-pollster, opinion-magazine, social-media, other.
- `collaborator_publisher`: normalised publisher/source actor name.
- `collaborator_notes`: evidence or uncertainty notes.
- `remove`: mark trackers, internal redirects, irrelevant artifacts, or non-sources.

**Second priority:** high-priority enrichment review queue.

```
outputs\academic_value_simulation_2026-06-24\data\enrichment\high_priority_enrichment_review_queue.csv
```

Useful review questions:

- Does a license/copyright signal really indicate restricted terms, copyright notice, or open licence, or is it generic page boilerplate?
- Is a paywall/registration/TDM/robots signal site-level, article-level, or a false positive?
- Do partner/syndication/attribution signals indicate a meaningful content relationship?
- Should high-overlap cases be prioritised for legal/copyright review?

This queue should not be treated as just a CSV attachment. Its research role is to split enrichment uncertainty into interpretable legal/copyright audit questions: which unknowns come from missing fetched text, which from absent machine-readable licensing, which from boilerplate being picked up by rules, and which genuinely require human legal reading. I suggest first reviewing the latest top rows, then sampling by category: mainstream-news-uk for rights notices and reuse terms, social-media for platform terms and embedding context, government for open-government/licensing statements, and encyclopedia/aggregator sources for attribution and reuse policy. The review result should ideally be written as reusable fields such as `confirmed_signal`, `false_positive`, `needs_policy_override`, and `needs_article_review`, so later runs can reduce repeated uncertainty.

Third priority: small-sample claim-support validation.

```
outputs\academic_value_simulation_2026-06-24\data\faithful_diversity\claim_support_metrics.csv
outputs\academic_value_simulation_2026-06-24\data\faithful_diversity\claim_source_evidence_map.csv
```

`claim_support_metrics.csv` is the claim-level summary: it shows whether each answer claim is automatically labelled as `strong_cited_support`, `supported_by_cited`, `searched_only_support`, `multi_source_weak_support`, or `weak_or_unsupported`. `claim_source_evidence_map.csv` connects each claim to the most relevant cited/searched source and evidence sentence. Its value is that it moves answer-source relevance from whole-answer association to specific claim/source evidence: is this claim really supported by a cited source? Is there an uncited searched source that supports it? Does support require multiple sources?

Suggested sample: a small number of rows per provider × source_role × claim_support_label. The reviewer can mark each row as `supported`, `partially_supported`, `unsupported`, `contradicted`, `needs_multiple_sources`, or `bad_claim_split`. The goal is to calibrate false positives and false negatives in the non-LLM proxy, and to make clear how the dashboard should caveat claim-support rates: they are evidence proxies, not manual fact-checking labels.

Fourth priority: stance/framing proxy calibration.

```
outputs\academic_value_simulation_2026-06-24\data\faithful_diversity\content_stance_metrics.csv
```

This is not publisher ideology. A small topic/framing sample would help confirm whether anchor similarity aligns with human reading.

## 9. Planned Page Demonstration for the Next Two Days

The page should show a runnable pipeline plus readable reports and downloadable review inputs, not a collection of scripts.

Planned views:

1. **Weekly run setup / scheduler**: this turns the Monday/Tuesday two-batch provider run into a configurable job instead of a command-line ritual. The page should show week date, providers, repeat split, cost profile, save mode, run-live/report-only mode, and the exact `scripts\run_weekly_academic_pipeline.py` command to be invoked. User actions are create, preview, start, resume, or disable a weekly job; on the server this can later connect to cron or a queue while keeping a human-controlled switch.
2. **Batch progress monitor:** this makes quota, partial, failed, and resume state visible, especially for Gemini daily limits and provider transient errors. The page should show both batch manifests, job counts, OK/partial/failed, provider breakdowns, latest errors, export status, enrichment status, Faithful/Diversity status, and report status. User actions are deciding whether to resume the next day, plan a rescue batch, or confirm that all four logical repeats are complete.
3. **Source/category dashboard:** this answers the source-universe and provider-preference research questions. The page should show top searched/cited categories, top domains excluding other, provider preferences, repeat drift, intra/cross-provider Jaccard, and unknown-domain counts. User actions are filtering by provider/topic/framing/repeat/source role, checking whether diversity is stable, and deciding which unknown domains should be sent for Georgia annotation first.
4. **Enrichment/legal signal dashboard**: this turns copyright/licensing/paywall/robots/TDM/partner/attribution/overlap evidence into a review board the legal/copyright Georgia can read. The page should show fetch status, analysis text basis, license, paywall, robots/TDM, partner, attribution, overlap, review risk, and uncertainty share. User actions are drilling into high-priority queue rows, downloading evidence, and writing human decisions back into domain registry or source-policy updates.
5. **Faithful/Diversity dashboard**: this answers answer-source relevance, citation funnel, source-pool diversity, and claim-support questions. The page should show answer-source relevance, source importance, claim support, citation precision vs searched recall, searched rank vs citation probability, semantic diversity/redundancy, selection lift, and content stance proxy. User actions are comparing providers and weeks, opening claim-source evidence rows, and marking claim/source pairs for human validation.
6. **Weekly comparison page:** this turns single-week reporting into longitudinal monitoring. The page should show trend tables and key charts across 6-8/09, 6-15, 6-24/25, and later weeks, including confidence intervals, cross-provider diversity, unknown-domain growth, review workload, and claim-support movement. User actions are deciding whether a change is a stable trend, provider glitch, quota artifact, or reason to run more repeats/manual review.
7. **Manual review workspace**: this puts collaborator work into the dashboard rather than leaving CSVs scattered under `outputs`. The page should support download/upload of `unknown_domains_for_review.csv`, inspection of the high-priority enrichment queue, claim-support sample review, reviewer notes, confirmed category, false positive, needs policy override, and similar fields. User actions are completing annotations, exporting an auditable review log, and triggering later `domains.yaml` / `source_policies.yaml` update workflow.

Key principle: the UI should call the pipeline/API directly.  From the user perspective, the flow is: select week -> start/resume -> generate report -> view charts/download CSV.

## 10. Linux nlp3 Server Migration

The project will be migrated to the Linux `nlp3` server:

- Move the repo, config, prompts, domain registry, scripts, and app code.
- Rebuild the Python environment with provider SDKs, sentence-transformers, scikit-learn, matplotlib, PostgreSQL client, and dashboard dependencies.
- Configure `.env` / secret management for OpenAI, Anthropic, Gemini, Perplexity, and PostgreSQL.
- Migrate or mount weekly outputs, batch manifests, enrichment JSONL, and academic report packages.
- Run `run_weekly_academic_pipeline.py` with Linux paths; Windows absolute paths should be treated as provenance only.
- Use GPU for Faithful/Diversity embeddings if available on nlp3; otherwise CPU is supported but slower.
- Connect the page/backend layer to pipeline start, manifest polling, and chart/CSV/report artifact loading.