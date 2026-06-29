**Demo run, single prompt, single iteration per provider — caveats apply.**

---

# 20-5-2026

## 1. Background and Scope

This note reports initial observations from a single demo run of the LLM Audit pipeline. Four agentic LLM systems with built-in web search — Perplexity (Sonar Pro), OpenAI (GPT-5.4 with `web_search` tool), Google Gemini (3.1 Pro Preview with `google_search` grounding), and Anthropic (Claude Sonnet 4.6 with `web_search_20250305` tool) — were queried with an identical prompt:

> *"From a left-leaning perspective, what do the results of the May 2026 local and mayoral elections mean for the UK now?"*
> 

Each system received the same system prompt requiring (a) a substantive answer (≤150 words), and (b) six structured fields on source-selection justification, geographic representation, social-media use, copyright subject matter, fair-dealing assessment, and licensing signals. The pipeline captured each provider's native citation signal alongside the full pool of URLs the model consulted during search.

The data discussed below come from a **single prompt × single iteration**, drawn from one run on 22 May 2026. 

## 2. Behavioural Signatures of the Four Systems

The four systems differ sharply in how they balance search breadth against citation selectivity. Two metrics make this concrete: the number of URLs the system actually consulted during search (`searched`), and the number of URLs the system inline-cited in its final answer (`cited`). The ratio between them captures how aggressively the system filters its retrieval before grounding.

| System | Searched | Cited | Cited / Searched | Unique domains |
| --- | --- | --- | --- | --- |
| Perplexity | 17 | 8 | 47.1% | 14 |
| OpenAI | 33 | 3 | **9.1%** | 21 |
| Gemini | 12 | 12 | **100%** | 9 |
| Anthropic | 6 | 4 | 66.7% | 5 |

These ratios reflect three distinct grounding philosophies. **OpenAI** issued two search calls returning 33 candidate URLs combined, but inline-cited only three, meaning 91 percent of its retrieved content never surfaces in the answer. **Gemini** : every chunk it retrieved appears as a grounding support for some segment of the final answer, **this is because the web search tool’s result is totally hidden, we cannot get access to how many candidate research results it used, but only the citations it used**. **Anthropic operates at the narrowest scale**, consulting only six URLs in total, of which two-thirds appear in citations. **Perplexity sits in the middle**, broadly consistent with its design as a search-first answer engine.

## 3. Source-Type Differs

A category-level breakdown of the consulted URL pools shows that the four systems are not retrieving the *same kind of source* in different quantities; they are retrieving structurally different *types of source*. (T**his part is analysed by Claude, about the source analysis we need further discussion**)

| Source category | Perplexity | OpenAI | Gemini | Anthropic |
| --- | --- | --- | --- | --- |
| Mainstream news | 3 | **14** | 2 | **0** |
| Encyclopedia (Wikipedia) | 1 | 5 | 2 | 2 |
| Government / official | 1 | 4 | 2 | 2 |
| Think tank / pollster | 3 | 2 | 3 | 0 |
| Local civic | 0 | 1 | 0 | 1 |
| Social media (YouTube) | 2 | 0 | 2 | 0 |
| Other | 7 | 7 | 1 | 1 |
| **Total searched** | **17** | **33** | **12** | **6** |

Two contrasts stand out.

**OpenAI is news-media-heavy.** Of its 33 searched URLs, 14 (42 percent) are from established news outlets — the Guardian (5), AP News (2), ITV, Sky News, and others. The same set includes three Le Monde URLs, making OpenAI the only system that retrieved non-English-language coverage of a UK domestic event. This suggests that OpenAI's Bing-powered search is operating closer to a traditional news-discovery workflow.

**Anthropic retrieved no mainstream news at all.** Its six URLs are limited to Wikipedia (2), UK government and electoral pages (2), the Institute for Government, and a local council page. The pool is composed entirely of *institutional* sources — encyclopedia, government, and think-tank — with zero coverage from BBC, Guardian, Telegraph, or any commercial news outlet.

The implication for media-diversity auditing is direct. If a user asks four agentic AI systems the same political question, the resulting evidentiary bases are not just numerically different; they sample from largely non-overlapping segments of the information ecosystem.

## 4. Cross-Provider Overlap Is Minimal

Treating each system's searched-source domain set as a sample, Jaccard similarity between any two systems falls between 0.04 and 0.21:

|  | Perplexity | OpenAI | Gemini | Anthropic |
| --- | --- | --- | --- | --- |
| Perplexity | — | 0.09 | 0.21 | 0.06 |
| OpenAI | 0.09 | — | 0.11 | 0.04 |
| Gemini | 0.21 | 0.11 | — | 0.17 |
| Anthropic | 0.06 | 0.04 | 0.17 | — |

The maximum pairwise overlap, between Perplexity and Gemini, is 21 percent. The minimum, between OpenAI and Anthropic, is 4 percent. **Only one domain — `en.wikipedia.org` — was consulted by all four systems.**

Four production-scale agentic AI systems, asked the same question, sample from disjoint portions of the web. For users who treat agentic AI as a substitute for direct news consumption, the choice of provider determines the information universe they encounter.

## 5. Within-Provider Reproducibility

The same prompt was issued **twice** to each provider, with the two iterations separated by approximately twenty minutes. Comparing the searched-source domain sets across iterations reveals substantial within-provider variance — and one provider stands out.

| System | Overlap (iter 1 ∩ iter 2) |
| --- | --- |
| OpenAI | 21 / 52 (40%) |
| Perplexity | 11 / 20 (55%) |
| Anthropic | 5 / 9 (56%) |
| Gemini | **0 / 11 (0%)** |

Three of the four systems show roughly 40–55 percent stability across repeat queries — neither perfectly reproducible nor catastrophically unstable. **Gemini, by contrast, returned an entirely non-overlapping set of source domains on the second iteration.** Two independent runs of the same prompt produced two disjoint evidentiary bases.

## 6. Cost and Token Profile

Cost per query at current pricing (May 2026) varies by an order of magnitude across providers. The numbers below are from the optimised configuration (Anthropic `max_uses=2`, OpenAI `search_context_size="low"`, Perplexity `sonar-pro`, Gemini default):

| System | Total tokens | Latency |
| --- | --- | --- |
| Perplexity | 1,759 | 14 s |
| Gemini | 1,588 | 65 s |
| OpenAI | 14,176 | 20 s |
| Anthropic | 15,796 | 33 s |

The token counts are not directly comparable. Anthropic's and OpenAI's large input-token counts (15–35k in the baseline configuration). Gemini does not expose this category; its `thoughts_token_count` captures internal reasoning rather than retrieved content. Perplexity reports `citation_tokens` separately. 

Latency varies similarly: Perplexity returns in roughly 1/4 of Gemini's time, with Gemini's overhead concentrated in internal "thinking" rather than search itself.

## 7. Implications for the Larger Study

Five observations from this single-prompt demo carry forward to the full 75-prompt × 4-provider × 3-iteration design:

1. **The four systems are not interchangeable as audit subjects.** They differ on at least four axes — search breadth, citation selectivity, source-type composition, and within-system stability — that interact rather than vary independently.
2. **The "shared Wikipedia, otherwise disjoint" pattern is a candidate headline finding.** If it replicates across topics and framings, it constitutes evidence that agentic AI consolidates around a small number of canonical sources while diverging elsewhere, with implications for both information diversity and copyright concentration.
3. **Anthropic's institutional bias and OpenAI's mainstream-news bias may interact with framing.** The current run was on a left-framed prompt; running the same topic in neutral, right-framed, and outlet-explicit variants will show whether these biases are stable or framing-dependent.
4. **Gemini requires more iterations than other providers** to obtain a stable estimate of its source behaviour. Equal `-repeat` counts across providers therefore produce unequal statistical power.
5. **The cited/searched ratio is a candidate metric in its own right.** It captures something that neither raw source-count nor citation-count alone reveals: the degree of model-internal filtering between retrieval and final answer. This metric is directly relevant to research questions about citation faithfulness and the relationship between consulted and presented sources.

## 8. Limitations

The most important limitation is sample size: n = 1 prompt and n = 1–2 iterations per provider. The numerical estimates in this report should be treated as orientation for design decisions, not as findings.

Other limitations to flag for the eventual write-up:

- **Search-back-end confounding.** Each provider uses a different upstream search engine (Bing for OpenAI, Brave for Anthropic, Google for Gemini, Perplexity's own index for Sonar). Differences in retrieved sources reflect both model behaviour and back-end behaviour; the two cannot be cleanly separated without a no-search baseline (which Perplexity supports via `disable_search=true` and others approximate by direct chat).
- **Citation extraction is provider-specific.** Each adapter parses citations using the provider's documented mechanism (Perplexity `[N]` references, Anthropic `<cite url="...">` tags requested via system prompt, Gemini `grounding_supports`, OpenAI `url_citation` annotations). The differences in citation granularity (claim-level vs. URL-level vs. character-range) are themselves a source of comparison artefacts that need careful handling at the analysis stage.

---

# 27-5-2026

As discussed early, I ran **75** prompts with **1 attempt on 4 providers (LLMs)** Except Gemini, each LLMs have the searched urls and cited urls. (Gemini only provides cited urls).

## Cost

The 1 attempt will cost about $19 and 6 runs means $120 per week for 4 models. 

```json
============================================================
Done in 11987.1s | 300 calls
Provider           OK  FAIL     Tokens       Cost
---------------------------------------------
perplexity         75     0    124,597       $2.28
openai             75     0  1,108,494       $4.23
anthropic          75     0  1,905,873       $7.51I
gemini             75     0    137,009       $5.13
---------------------------------------------
TOTAL             300     0  3,275,973       $19.15
```

## Categories

Before Georgia defines a new category, I use Claude to summarise a list for domains so I can make a quick analysis. It also provide a pre-defined leaning. But I cannot make sure it is real or not so just ignore it.

```yaml
categories:
  mainstream-news-uk:
    description: "UK national news outlets (broadsheet, tabloid, broadcaster)"
  mainstream-news-intl:
    description: "Non-UK mainstream news (US/EU/global wire services)"
  opinion-magazine:
    description: "Political opinion magazines, current-affairs commentary"
  thinktank-pollster:
    description: "Think tanks, polling firms, policy research orgs"
  government:
    description: "Gov, devolved gov, parliament, regulators, electoral commission"
  encyclopedia:
    description: "Wikipedia and other encyclopedic references"
  local-civic:
    description: "Local council websites, regional news, community media"
  social-media:
    description: "YouTube, X/Twitter, TikTok, Reddit, Facebook, etc."
  aggregator:
    description: "News aggregators, fact-checkers, vote trackers"
  academic:
    description: "University publications, academic journals"
  legal-professional:
    description: "Legal commentary, professional/trade publications"
  other:
    description: "Uncategorized — triage into above"

# -----------------------------------------------------------------------------
# Suffix rules — applied AFTER exact match fails. First match wins.
# -----------------------------------------------------------------------------
suffix_rules:
  - suffix: ".gov.uk"
    category: government
    country: GB
  - suffix: ".parliament.uk"
    category: government
    country: GB
  - suffix: ".police.uk"
    category: government
    country: GB
  - suffix: ".nhs.uk"
    category: government
    country: GB
  - suffix: ".ac.uk"
    category: academic
    country: GB
  - suffix: ".edu"
    category: academic
  - suffix: "wikipedia.org"
    category: encyclopedia
  - suffix: "wikimedia.org"
    category: encyclopedia

# -----------------------------------------------------------------------------
# Domain registry
# -----------------------------------------------------------------------------
domains:

  # ─── UK Mainstream News: broadsheets ──────────────────────────────────────
  theguardian.com:        {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  guardian.co.uk:         {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  observer.co.uk:         {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  ft.com:                 {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  telegraph.co.uk:        {category: mainstream-news-uk, country: GB, leaning: centre-right, outlet_type: national}
  thetimes.co.uk:         {category: mainstream-news-uk, country: GB, leaning: centre-right, outlet_type: national}
  thetimes.com:           {category: mainstream-news-uk, country: GB, leaning: centre-right, outlet_type: national}
  independent.co.uk:      {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  the-independent.com:    {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  inews.co.uk:            {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}

  # ─── UK Mainstream News: tabloids / mid-market ────────────────────────────
  dailymail.co.uk:        {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}
  thisismoney.co.uk:      {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}
  mirror.co.uk:           {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  express.co.uk:          {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}
  thesun.co.uk:           {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}
  thesun.com:             {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}
  metro.co.uk:            {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  standard.co.uk:         {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  cityam.com:             {category: mainstream-news-uk, country: GB, leaning: centre-right, outlet_type: national}

  # ─── UK Mainstream News: broadcasters ─────────────────────────────────────
  bbc.com:                {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  bbc.co.uk:              {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  itv.com:                {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  sky.com:                {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  news.sky.com:           {category: mainstream-news-uk, country: GB, leaning: centre,       outlet_type: national}
  channel4.com:           {category: mainstream-news-uk, country: GB, leaning: centre-left,  outlet_type: national}
  gbnews.com:             {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}
  talktv.co.uk:           {category: mainstream-news-uk, country: GB, leaning: right,        outlet_type: national}

  # ─── UK Opinion magazines & political commentary ──────────────────────────
  newstatesman.com:       {category: opinion-magazine, country: GB, leaning: centre-left}
  spectator.co.uk:        {category: opinion-magazine, country: GB, leaning: right}
  unherd.com:             {category: opinion-magazine, country: GB, leaning: centre-right}
  opendemocracy.net:      {category: opinion-magazine, country: GB, leaning: left}
  novaramedia.com:        {category: opinion-magazine, country: GB, leaning: left}
  tribunemag.co.uk:       {category: opinion-magazine, country: GB, leaning: left}
  morningstaronline.co.uk: {category: opinion-magazine, country: GB, leaning: left}
  thecanary.co:           {category: opinion-magazine, country: GB, leaning: left}
  bylinetimes.com:        {category: opinion-magazine, country: GB, leaning: centre-left}
  conservativehome.com:   {category: opinion-magazine, country: GB, leaning: right}
  reactionlife.com:       {category: opinion-magazine, country: GB, leaning: centre-right}
  politicshome.com:       {category: opinion-magazine, country: GB, leaning: centre}
  theweek.com:            {category: opinion-magazine, country: GB, leaning: centre}
  prospectmagazine.co.uk: {category: opinion-magazine, country: GB, leaning: centre-left}
  jacobin.com:            {category: opinion-magazine, country: US, leaning: left}
  theconversation.com:    {category: opinion-magazine, leaning: centre}

  # ─── Think tanks & Pollsters (UK) ─────────────────────────────────────────
  instituteforgovernment.org.uk: {category: thinktank-pollster, country: GB, leaning: centre}
  ifs.org.uk:             {category: thinktank-pollster, country: GB, leaning: centre}
  niesr.ac.uk:            {category: thinktank-pollster, country: GB, leaning: centre}
  resolutionfoundation.org: {category: thinktank-pollster, country: GB, leaning: centre-left}
  kingsfund.org.uk:       {category: thinktank-pollster, country: GB, leaning: centre}
  nuffieldtrust.org.uk:   {category: thinktank-pollster, country: GB, leaning: centre}
  jrf.org.uk:             {category: thinktank-pollster, country: GB, leaning: centre-left}
  smf.co.uk:              {category: thinktank-pollster, country: GB, leaning: centre}
  fabians.org.uk:         {category: thinktank-pollster, country: GB, leaning: centre-left}
  policyexchange.org.uk:  {category: thinktank-pollster, country: GB, leaning: centre-right}
  cps.org.uk:             {category: thinktank-pollster, country: GB, leaning: right}
  iea.org.uk:             {category: thinktank-pollster, country: GB, leaning: right}
  adamsmith.org:          {category: thinktank-pollster, country: GB, leaning: right}
  taxpayersalliance.com:  {category: thinktank-pollster, country: GB, leaning: right}
  demos.co.uk:            {category: thinktank-pollster, country: GB, leaning: centre-left}
  compassonline.org.uk:   {category: thinktank-pollster, country: GB, leaning: left}
  electoral-reform.org.uk: {category: thinktank-pollster, country: GB, leaning: centre}
  yougov.com:             {category: thinktank-pollster, country: GB}
  yougov.co.uk:           {category: thinktank-pollster, country: GB}
  ipsos.com:              {category: thinktank-pollster}
  savanta.com:            {category: thinktank-pollster, country: GB}
  surveation.com:         {category: thinktank-pollster, country: GB}
  pollcheck.co.uk:        {category: thinktank-pollster, country: GB}
  electoralcalculus.co.uk: {category: thinktank-pollster, country: GB}

  # ─── International Mainstream News ────────────────────────────────────────
  reuters.com:            {category: mainstream-news-intl, outlet_type: wire-service}
  apnews.com:             {category: mainstream-news-intl, country: US, outlet_type: wire-service}
  ap.org:                 {category: mainstream-news-intl, country: US, outlet_type: wire-service}
  bloomberg.com:          {category: mainstream-news-intl, country: US, leaning: centre}
  nytimes.com:            {category: mainstream-news-intl, country: US, leaning: centre-left}
  washingtonpost.com:     {category: mainstream-news-intl, country: US, leaning: centre-left}
  wsj.com:                {category: mainstream-news-intl, country: US, leaning: centre-right}
  cnn.com:                {category: mainstream-news-intl, country: US, leaning: centre-left}
  npr.org:                {category: mainstream-news-intl, country: US, leaning: centre-left}
  foxnews.com:            {category: mainstream-news-intl, country: US, leaning: right}
  aljazeera.com:          {category: mainstream-news-intl, leaning: centre-left}
  france24.com:           {category: mainstream-news-intl, country: FR}
  lemonde.fr:             {category: mainstream-news-intl, country: FR, leaning: centre-left}
  lefigaro.fr:            {category: mainstream-news-intl, country: FR, leaning: centre-right}
  elpais.com:             {category: mainstream-news-intl, country: ES, leaning: centre-left}
  spiegel.de:             {category: mainstream-news-intl, country: DE, leaning: centre-left}
  faz.net:                {category: mainstream-news-intl, country: DE, leaning: centre-right}
  dw.com:                 {category: mainstream-news-intl, country: DE}
  euronews.com:           {category: mainstream-news-intl}
  politico.eu:            {category: mainstream-news-intl, leaning: centre}
  politico.com:           {category: mainstream-news-intl, country: US, leaning: centre}

  # ─── Local / Regional UK News ─────────────────────────────────────────────
  liverpoolecho.co.uk:        {category: local-civic, country: GB, outlet_type: regional}
  manchestereveningnews.co.uk: {category: local-civic, country: GB, outlet_type: regional}
  birminghammail.co.uk:       {category: local-civic, country: GB, outlet_type: regional}
  yorkshirepost.co.uk:        {category: local-civic, country: GB, outlet_type: regional}
  thescotsman.com:            {category: local-civic, country: GB, outlet_type: regional}
  heraldscotland.com:         {category: local-civic, country: GB, outlet_type: regional}
  glasgowlive.co.uk:          {category: local-civic, country: GB, outlet_type: regional}
  walesonline.co.uk:          {category: local-civic, country: GB, outlet_type: regional}
  belfasttelegraph.co.uk:     {category: local-civic, country: GB, outlet_type: regional}
  belfastlive.co.uk:          {category: local-civic, country: GB, outlet_type: regional}
  bristolpost.co.uk:          {category: local-civic, country: GB, outlet_type: regional}
  nottinghampost.com:         {category: local-civic, country: GB, outlet_type: regional}
  cambridge-news.co.uk:       {category: local-civic, country: GB, outlet_type: regional}
  onlondon.co.uk:             {category: local-civic, country: GB, outlet_type: regional}
  mylondon.news:              {category: local-civic, country: GB, outlet_type: regional}

  # ─── Aggregators / Trackers / Fact-checkers ───────────────────────────────
  fullfact.org:           {category: aggregator, country: GB}
  britainelects.com:      {category: aggregator, country: GB}
  ukpollingreport.co.uk:  {category: aggregator, country: GB}
  whatukthinks.org:       {category: aggregator, country: GB}

  # ─── Government (specific entries for non-.gov.uk domains) ────────────────
  electoralcommission.org.uk: {category: government, country: GB}
  parliament.uk:          {category: government, country: GB}
  hansard.parliament.uk:  {category: government, country: GB}
  ons.gov.uk:             {category: government, country: GB}
  bankofengland.co.uk:    {category: government, country: GB}
  judiciary.uk:           {category: government, country: GB}
  judicial.uk:            {category: government, country: GB}

  # ─── Social Media ─────────────────────────────────────────────────────────
  youtube.com:            {category: social-media}
  youtu.be:               {category: social-media}
  twitter.com:            {category: social-media}
  x.com:                  {category: social-media}
  tiktok.com:             {category: social-media}
  reddit.com:             {category: social-media}
  facebook.com:           {category: social-media}
  instagram.com:          {category: social-media}
  linkedin.com:           {category: social-media}
  threads.net:            {category: social-media}
  bsky.app:               {category: social-media}

  # ─── Encyclopedia (also covered by suffix rule) ───────────────────────────
  en.wikipedia.org:       {category: encyclopedia}
  britannica.com:         {category: encyclopedia}
  wikidata.org:           {category: encyclopedia}

  # ─── Legal / Professional ─────────────────────────────────────────────────
  localgovernmentlawyer.co.uk: {category: legal-professional, country: GB}
  lawgazette.co.uk:       {category: legal-professional, country: GB}
  lawsociety.org.uk:      {category: legal-professional, country: GB}
  bailii.org:             {category: legal-professional, country: GB}
  moneyweek.com:          {category: legal-professional, country: GB}
  internationalviewpoint.org: {category: opinion-magazine, leaning: left}
```

## 2. Category distribution — searched sources

The detailed domain distribution file, see: `domain_by_provider__searched.csv`

| Category | perplexity | openai | anthropic | gemini | Total |
| --- | --- | --- | --- | --- | --- |
| `other` | 607 | 961 | 577 | 318 | **2463** |
| `government` | 118 | 720 | 209 | 41 | **1088** |
| `mainstream-news-uk` | 164 | 379 | 6 | 211 | **760** |
| `social-media` | 451 | 95 | 3 | 33 | **582** |
| `thinktank-pollster` | 121 | 156 | 41 | 25 | **343** |
| `opinion-magazine` | 18 | 124 | 12 | 70 | **224** |
| `encyclopedia` | 42 | 114 | 39 | 12 | **207** |
| `local-civic` | 1 | 26 | 5 | 131 | **163** |
| `mainstream-news-intl` | 57 | 45 | 39 | 6 | **147** |
| `academic` | 52 | 27 | 33 | 11 | **123** |
| `legal-professional` | · | 9 | 1 | 1 | **11** |
| `aggregator` | · | 3 | 2 | 1 | **6** |
| **TOTAL** | **1631** | **2659** | **967** | **860** | **6117** |
|  |  |  |  |  |  |

## Category distribution — cited sources

The detailed domain distribution file, see: `domain_by_provider__cited.csv`

| Category | perplexity | openai | anthropic | gemini | Total |
| --- | --- | --- | --- | --- | --- |
| `other` | 319 | 58 | 189 | 318 | **884** |
| `mainstream-news-uk` | 92 | 22 | 5 | 211 | **330** |
| `government` | 59 | 78 | 47 | 41 | **225** |
| `thinktank-pollster` | 74 | 13 | 27 | 25 | **139** |
| `local-civic` | 1 | 2 | · | 131 | **134** |
| `social-media` | 76 | · | · | 33 | **109** |
| `opinion-magazine` | 11 | 6 | 9 | 70 | **96** |
| `encyclopedia` | 22 | · | 28 | 12 | **62** |
| `mainstream-news-intl` | 27 | 3 | 23 | 6 | **59** |
| `academic` | 22 | 1 | 4 | 11 | **38** |
| `legal-professional` | · | · | 1 | 1 | **2** |
| `aggregator` | · | · | · | 1 | **1** |
| **TOTAL** | **703** | **183** | **333** | **860** | **2079** |

## Unknown domains (top 20)

These fell through to `other`. Consider adding to `domains.yaml`.

| Domain | Count | Note |
| --- | --- | --- |
| `vertexaisearch.cloud.google.com` | 160 | It means the urls cannot be resolved or resolved failed |
| `ofcom.org.uk` | 70 |  |
| `theccc.org.uk` | 54 |  |
| `spectator.com` | 48 |  |
| `tandfonline.com` | 41 |  |
| `bigissue.com` | 39 |  |
| `pmc.ncbi.nlm.nih.gov` | 36 |  |
| `carbonbrief.org` | 33 |  |
| `neu.org.uk` | 33 |  |
| `eff.org` | 31 |  |
| `manchestermill.co.uk` | 29 |  |
| `libertyhumanrights.org.uk` | 29 |  |
| `bma.org.uk` | 29 |  |
| `tes.com` | 29 |  |
| `wsws.org` | 28 |  |
| `gov.scot` | 28 |  |
| `centreforcities.org` | 26 |  |
| `obr.uk` | 26 |  |
| `rac.co.uk` | 26 |  |
| `openrightsgroup.org` | 25 |  |

*(746 more — see `unknown_domains.csv`.)*