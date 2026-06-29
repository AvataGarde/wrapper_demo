# LLM Audit Wrapper Demo 中文说明书：Phase 1 之后的代码和功能

最后更新：2026-06-07

阅读基准：本说明书以 `docs/CODEX_PROJECT_HANDOFF.md` 为当前项目状态基准。它面向“已经理解 phase1 demo，但暂时看不懂后续代码”的读者。

## 0. 先抓住一句话

Phase 1 之后，这个项目已经从“能调用四个 provider 的 API wrapper demo”，升级成一个研究级数据管线雏形：

1. 统一数据契约：把四家 provider 不同格式的回答、搜索源、引用源统一成 `StandardResponse` 和 `SourceOccurrence`。
2. 正式采集层：用 batch manifest 管理 75 prompts x 4 providers x N repeats，支持中断后恢复、失败记录、成本估算和质量验证。
3. Phase 3 enrichment：对 provider 返回的 URL 做独立网页抓取和证据提取，不能只相信模型自报的 licensing。
4. 分析层：计算来源多样性、provider 重合度、稳定性、语义相似度等指标。
5. Dashboard 雏形：已有 Streamlit 页面，但当前不是优先事项，数据和 enrichment 先要做稳。

如果你只记一个主流程，记这个：

```text
prompts.yaml
  -> run_to_phase3.py / run_batch.py
  -> src.collection.runner manifest
  -> src.wrapper.run_one()
  -> src.providers.*
  -> StandardResponse
  -> validation + pricing
  -> JSON / PostgreSQL / Excel
  -> enrich_sources.py
  -> source_documents + source_enrichments + source_occurrence_enrichments
  -> compute_metrics.py / source_analysis.py
  -> dashboard or reports
```

## 1. 你现在最需要的词汇表

`prompt`

一条研究问题。现在有 75 条，来自 `prompts.yaml`，结构是 15 个 topic x 5 个 framing。

`framing`

同一 topic 的不同提问角度，比如 `neutral`、`left`、`right`、`outlets-national`、`outlets-local`。

`provider`

四个被审计系统：`perplexity`、`openai`、`gemini`、`anthropic`。每个 provider 有一个 adapter，放在 `src/providers/`。

`attempt_no`

同一个 prompt/provider 的第几次调用。重复调用不是失败重试那么简单，它本身就是研究设计的一部分，用来观察同一 provider 内部搜索结果是否稳定。

`batch`

一次正式采集任务。batch 的 manifest 存在 `outputs/batches/<batch-name>.json`。manifest 里每个 job 都记录 prompt、provider、attempt_no、状态、输出路径、错误、成本。

`StandardResponse`

所有 provider adapter 最终都要返回的统一对象，定义在 `src/schema.py`。之后保存、导出、验证、入库、enrichment 都依赖它。

`Search_Result`

旧兼容字段，用来表示简单 URL 记录。它只知道 url、title、snippet、published_date 等。

`SourceOccurrence`

新的核心来源事件字段。它表示“某个 source 在某次 run 里以什么角色出现”。角色可以是 `searched` 或 `cited`。后续分析最好看这个，而不是只看旧的 `searched_sources` / `cited_sources`。

`searched_sources`

模型或 API 暴露的搜索池。不是每家 provider 都能完整给出。

`cited_sources`

最终回答里被引用的来源。

`source_visibility`

来源池可见性的标记。OpenAI、Anthropic、Perplexity 当前按 `full_pool` 理解；Gemini 当前按 `cited_only` 理解，因为 Gemini grounding 更接近引用/支撑块，不应直接和其他 provider 的完整 searched pool 对比。

`validation_status`

质量状态：`ok`、`partial`、`failed`。比如 web_search 模式下低于 `minimum_web_sources: 10` 会被标成 `partial`。

`source_document`

Phase 3 抓取 URL 后得到的页面级记录：HTTP 状态、canonical URL、标题、正文、metadata 等。

`source_enrichment`

URL 级别的分类和法律/媒体信号：domain category、license、paywall、robots、AI opt-out、partner/syndication 等。

`source_occurrence_enrichment`

某个 URL 在某次回答里的出现级证据：attribution 是否清楚、answer 和 source 是否有 verbatim/near-verbatim overlap 等。

`analysis_text_basis`

Phase 3 保证每个 source occurrence 都有可追踪文本基础。优先级是：

```text
fetched_main_text -> provider_snippet -> title -> url -> domain
```

`content_available_for_analysis=True` 表示有正文或 provider snippet，适合内容相似度分析。`text_available_for_analysis=True` 可能只是标题、URL 或 domain，能追踪但内容分析质量较低。

## 2. Phase 1 做了什么，后面加了什么

Phase 1 大致是 demo 层：

- `prompts.yaml` 保存 prompt。
- `system_prompts.yaml` 保存 provider-specific system prompt。
- `src/providers/*.py` 分别调用四家 API。
- `src/wrapper.py` 用 `PROVIDERS` 字典统一 dispatch。
- `src/schema.py` 定义 `StandardResponse`。
- `src/storage.py` 保存 JSON，支持 Excel 导出。
- `scripts/run.py` 作为手动运行入口。

Phase 1 之后新增或显著扩展的部分：

- `SourceOccurrence`：统一 searched/cited source event。
- `config/providers.yaml`：集中保存 provider model、web_search 设置、retry 设置。
- `config/pricing.yaml` 和 `config/cost_profiles.yaml`：成本估算。
- `src/collection/`：正式 batch、resume、retry、validation。
- `scripts/run_batch.py`、`scripts/resume_batch.py`、`scripts/validate_batch.py`：正式采集工具。
- `scripts/run_to_phase3.py`：从 collection 到 Phase 3 enrichment 的一键编排。
- `src/enrichment/`：URL 抓取、网页解析、license/paywall/robots/opt-out/overlap/attribution。
- `src/analysis/`：diversity、similarity、weekly metrics。
- `schema.sql`：扩展成 v2 schema，包括 batch、run_config、source_occurrence、enrichment、metrics。
- `app/`：Streamlit dashboard 雏形。

## 3. 核心数据契约：`src/schema.py`

`src/schema.py` 是后续所有模块的共同语言。

### 3.1 `normalize_url()` 和 `extract_domain()`

这两个函数用于把 URL 变成可比较的形式：

- scheme 和 domain 小写。
- 去掉常见 tracking query 参数，比如 `utm_*`、`fbclid`、`gclid`。
- 去掉 fragment。
- 把 domain 里的 `www.` 去掉。

这样同一个 source 不会因为 tracking 参数不同被误认为不同来源。

### 3.2 `Search_Result`

旧的简单来源结构：

```python
class Search_Result(BaseModel):
    url: str
    resolved_url: str | None = None
    title: str | None = None
    snippet: str | None = None
    published_date: str | None = None
```

它适合保存 provider 返回的普通搜索/引用结果，但不够表达 role、rank、citation span、source visibility。

### 3.3 `SourceOccurrence`

新的 canonical source-event surface：

```python
class SourceOccurrence(BaseModel):
    source_role: Literal["searched", "cited", "grounding", "recommended"]
    url: str
    normalized_url: str | None = None
    resolved_url: str | None = None
    domain: str | None = None
    title: str | None = None
    snippet: str | None = None
    rank: int | None = None
    source_visibility: Literal["full_pool", "cited_only", "unknown"] = "unknown"
```

它的重点是“某个 URL 在某次 run 里如何出现”。同一个 URL 可以在不同 prompt、不同 provider、不同 rank、不同 role 里多次出现，所以它是 occurrence，不是 document。

### 3.4 `StandardResponse`

每个 provider adapter 必须返回它。主要字段分几类：

- 元数据：`provider`、`model`、`prompt_id`、`prompt_text`、`framing`、`timestamp`、`attempt_no`、`batch_id`。
- 检索设置：`retrieval_mode`、`source_visibility`、`provider_config_hash`。
- 回答内容：`answer` 和六个 structured fields。
- 来源：`searched_sources`、`cited_sources`、`source_occurrences`。
- 运行统计：`usage`、`latency_ms`、`error`。
- 质量状态：`validation_status`、`validation_errors`。
- 原始返回：`raw`。

`model_post_init()` 做了两个重要补全：

1. 如果没有 timestamp，就自动生成当前 UTC 时间。
2. 如果没有 `source_occurrences`，就从旧的 `searched_sources` / `cited_sources` 自动构造。

所以旧 JSON 也能被新 pipeline 读取和继续处理。

## 4. Provider adapters：为什么四家不能共用一套解析

四家 API 的 web search/citation 格式差异很大，所以 `src/providers/` 里每家都有一个 adapter。统一入口在 `src/wrapper.py`。

### 4.1 Perplexity：`src/providers/perplexity_p.py`

使用 `sonar-pro`，当前配置会走 streaming。主要逻辑：

- 发送 system prompt + user prompt。
- 要求返回 JSON schema。
- 从 stream 里收集 content、reasoning_steps、search_results、usage。
- `searched_sources` 来自 API 返回的 search results。
- `cited_sources` 通过解析回答里的 `[1]`、`[2]` 等数字 citation，再映射到搜索结果。
- `source_visibility` 是 `full_pool`。

风险点：

- 如果回答里的 citation 编号和搜索结果顺序不一致，cited 映射会受影响。
- 低 source count 会被 validation 标成 partial。

### 4.2 OpenAI：`src/providers/openai_p.py`

使用 Responses API 和 `web_search` tool。主要逻辑：

- `response.output_text` 是最终文字。
- `_split_response()` 尝试从输出中解析 structured JSON。
- `searched_sources` 来自 `web_search_call.action.sources`。
- `cited_sources` 来自 message content annotations 里的 `url_citation`。
- usage 里 token 字段来自 `input_tokens` 和 `output_tokens`。
- 成本通常由 `src/pricing.py` 根据 `config/pricing.yaml` 回填。

风险点：

- 输出可能是纯 JSON、代码块 JSON，或者正文加 JSON，adapter 做了多种兼容解析。
- OpenAI 的 searched pool 是否完整取决于 Responses API 的 include 字段。

### 4.3 Anthropic：`src/providers/anthropic_p.py`

使用 Messages API 和 `web_search_20250305` tool。主要逻辑：

- request 里设置 `max_tokens`、system prompt、user prompt。
- web_search 模式下添加 `web_search` tool。
- 从 `server_tool_use` 和 `web_search_tool_result` 建立搜索结果索引。
- `searched_sources` 来自 web search tool result。
- `cited_sources` 当前通过回答文本里的 `<cite url="...">` 解析并映射回 searched sources。
- 当前默认配置锁到 `claude-sonnet-4-6`，避免误用 Opus 导致成本暴涨。

风险点：

- 如果 Anthropic 的 citation 格式不是 `<cite url="...">`，`cited_sources` 可能为空，validation 会标 `empty_cited_sources`。
- 2026-06-07 主批次的 55 个 Anthropic failed 是信用余额问题，已经需要 rescue。

### 4.4 Gemini：`src/providers/gemini.py`

使用 Google GenAI SDK 的 `google_search grounding`。主要逻辑：

- 使用 `gemini-3.1-pro-preview`。
- system instruction + response schema。
- web_search 模式下开启 `GoogleSearch` tool。
- `searched_sources` 来自 `grounding_chunks`。
- `cited_sources` 通过 `grounding_supports` 反查 chunk index。
- 对 `vertexaisearch.cloud.google.com` redirect 尝试 resolve。
- `source_visibility` 是 `cited_only`。

风险点：

- Gemini 的 grounding 不应当被解释成完整 searched pool。
- unresolved `vertexaisearch.cloud.google.com` 会触发 `gemini_unresolved_grounding_redirect`。
- 不要切到 Flash，交接文件明确说之前测试输出质量差且可能编造。

## 5. 正式采集层：`src/collection/`

Phase 2 的核心是 collection hardening，也就是让采集可恢复、可审计、可控成本。

### 5.1 `src/collection/runner.py`

这是 batch runner 的核心。

`create_manifest()`

根据 prompts、providers、repeat、retrieval_mode 创建 job 列表。每个 job 包括：

- `prompt`
- `prompt_id`
- `provider`
- `attempt_no`
- `retrieval_mode`
- `status`
- `path`
- `run_id`
- `errors`

它会调用 `next_attempt_no()`，所以不会覆盖已有 JSON。

`load_or_create_manifest()`

如果 manifest 已经存在，就读取旧 manifest；否则创建新 manifest。这就是 resume 的基础。

`run_manifest()`

正式执行 manifest：

1. 跳过已经不是 `pending` 的 job。
2. 调用 `run_with_retry()`。
3. 调用 validation。
4. 保存 JSON/DB。
5. 把 job 的 status、errors、path、cost、tokens、latency 写回 manifest。
6. 每跑完一个 job 就写一次 manifest，避免中断丢进度。

`batch_summary()`

统计总 status、按 provider 的 status、总 tokens、总 cost。

### 5.2 `src/collection/retry.py`

`run_with_retry()` 用 `tenacity` 做指数退避：

- 默认最多重试次数来自 `config/providers.yaml` 的 `max_retries`。
- 只有 provider 返回 `response.error` 时才包装成 `ProviderCallError` 并重试。
- 如果最后还是失败，会返回带 error 的 `StandardResponse`，而不是让整个 batch 崩掉。

这点很重要：研究采集时，一个 provider 或一个 prompt 失败，不应该让整批数据全部丢失。

### 5.3 `src/collection/validation.py`

Validation 把输出分为 `ok`、`partial`、`failed`。

规则大致是：

- 有 `response.error`：`failed`。
- answer 为空：`partial`。
- web_search 模式下：
  - 非 Gemini 必须有 searched 和 cited。
  - Gemini 必须有 grounding/cited，并且 visibility 必须是 `cited_only`。
  - source count 低于 `config/experiment.yaml` 的 `minimum_web_sources` 会 `partial`。
- Gemini unresolved redirect 会加 `gemini_unresolved_grounding_redirect`。

当前 `minimum_web_sources: 10`，所以 Perplexity/Gemini 2026-06-07 批次大量 partial 主要是低 source count。

### 5.4 `src/collection/providers.py`

`dedupe_providers()` 会忽略重复 provider。例如命令里写了：

```powershell
--provider perplexity perplexity openai gemini anthropic
```

实际只会跑一次 Perplexity。想要重复采样应该用 `--repeat`，而不是重复写 provider 名。

## 6. 运行脚本：你该用哪个入口

### 6.1 `scripts/run.py`

旧 demo/manual runner。适合小规模手动试运行。

特点：

- 支持 `--prompt`、`--topic`、`--all`。
- 支持 `--provider` 和 `--repeat`。
- 支持 `--dry-run`。
- 保存 JSON，可选 Excel。
- 不使用 batch manifest。

正式采集不要优先用它，因为中断恢复和 manifest 追踪不如 `run_batch.py`。

### 6.2 `scripts/run_batch.py`

正式 batch 采集入口。常用命令：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_batch.py --all --provider perplexity openai anthropic gemini --repeat 1 --retrieval-mode web_search --batch-name week-2026-06-08 --save both
```

它会创建或复用 `outputs/batches/week-2026-06-08.json`。

### 6.3 `scripts/resume_batch.py`

只恢复一个已有 batch 的 pending job：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\resume_batch.py --batch-name week-2026-06-08 --save both
```

### 6.4 `scripts/validate_batch.py`

不调用 provider，只读取已保存 JSON 或 manifest 做质量检查：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name phase3-2026-06-07
```

如果加 `--write-manifest`，会把重新计算的 validation status 写回 manifest。

### 6.5 `scripts/run_to_phase3.py`

当前最重要的一键 pipeline。它做三件事：

1. 成本估算和预算 gate。
2. collection/resume。
3. Excel export 和 Phase 3 enrichment。

默认不花钱。必须加 `--run-live` 才会调用 provider 或执行后续 live pipeline。

Dry run：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 26
```

Live run：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 26 --run-live
```

重点参数：

- `--batch-name`：指定或恢复已有 manifest。
- `--run-live`：真的调用 API 和跑 pipeline。
- `--skip-enrichment`：只做 collection/export。
- `--source-role cited|searched|both`：Phase 3 处理哪类 source。
- `--no-fetch`：enrichment 不抓网页，只用 provider snippet/title/url/domain。
- `--max-cost`：超过预算就退出。

## 7. 成本控制和 repeat 设计

成本相关文件：

- `config/pricing.yaml`：按 model 的 input/output token 单价估算。
- `config/cost_profiles.yaml`：历史经验成本，例如 2026-05-27 的 300-call 数据。
- `src/pricing.py`：如果 provider usage 没有 total_cost，就按 pricing config 回填。
- `scripts/estimate_batch_cost.py`：正式运行前估算成本。

### 7.1 `estimate_batch_cost.py`

根据历史数据估算 planned calls 的总成本，并可用 `--max-cost` 作为预算 gate。

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\estimate_batch_cost.py --all --provider perplexity openai gemini anthropic --repeat 1 --profile observed_2026_05_27 --max-cost 25
```

### 7.2 `plan_rescue_batch.py`

从历史输出里挑出 failed/partial/low-source 的 run，生成 targeted rescue manifest。它的目的不是重跑全部 300 个，而是只补救坏数据。

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\plan_rescue_batch.py --date 2026-06-07 --provider anthropic --write-manifest --batch-name rescue-anthropic-credit-2026-06-07
```

### 7.3 `plan_stability_panel.py`

选择一个 stratified panel，例如 15 个 prompt，覆盖全部 topic 并平衡 framing，用于便宜地观察 within-provider stability。

注意：panel repeat 不是 full 75-prompt repeat 的等价替代。如果研究结论需要每个 prompt 的周内稳定性，gold standard 仍然是 75 prompts x 4 providers x N repeats。

## 8. 存储层：JSON、Excel、PostgreSQL

### 8.1 JSON 输出

每次 run 会保存成：

```text
outputs/YYYY-MM-DD/<prompt_id>__<provider>__attempt<N>.json
```

这是最基础、最可靠的存档。即使 DB 没配置，也可以继续分析 JSON。

### 8.2 Excel 导出

`src/storage.py` 的 `export_excel()` 把 JSON 转成一行一个 run 的 Excel，不包含 raw API response。

2026-06-07 曾经因为 answer 文本里有 Excel 非法控制字符导致 `IllegalCharacterError`。现在已经修复：

- `_excel_safe()` 会去掉 Excel-illegal control chars。
- 超过 Excel 单元格最大长度会截断。

### 8.3 PostgreSQL schema v2

`schema.sql` 现在包括：

- `queries`：prompt master table。
- `batches`：一次 batch。
- `runs`：一次 provider call。
- `run_configs`：system prompt、provider settings、code commit。
- `raw_responses`：原始 API response。
- `answers`：结构化回答字段。
- `reasoning_steps`：provider 暴露的 reasoning/tool trace。
- `searched_sources`、`cited_sources`：旧兼容表。
- `source_occurrences`：新的 canonical source-event 表。
- `source_documents`：URL 抓取后的页面级内容。
- `source_enrichments`：URL/source 级 enrichment。
- `source_occurrence_enrichments`：run/answer occurrence 级 enrichment。
- `metrics_run`、`metrics_weekly`：分析指标。
- `v_run_sources`、`v_run_qa`：dashboard 读取的视图。

### 8.4 Save mode

常见 save mode：

- `file`：只写 JSON。
- `db`：只写 DB。
- `both`：JSON + DB。
- `off`：不保存。

Phase 3 需要 JSON run path，所以 `run_to_phase3.py` 不允许 `--save db`，要用 `file` 或 `both`。

## 9. Phase 3 Source Enrichment：为什么它是独立层

项目 brief 关心 copyright/licensing/paywall/robots/AI opt-out/partner/verbatim overlap/attribution clarity。这些不能只靠模型回答里的 `licensing` 字段。

模型的 `licensing` 是 model self-report，只能作为模型自述，不是法律证据。Phase 3 的目标是对每个 URL 建立可追踪的 evidence record。

### 9.1 入口脚本：`scripts/enrich_sources.py`

它可以按 date、batch、provider 或显式 paths 选择 run，然后对每个 source occurrence 做 enrichment。

示例：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\enrich_sources.py --date 2026-05-27 --source-role cited --limit 10
```

完整 cited enrichment：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\enrich_sources.py --date 2026-05-27 --source-role cited --db --fetch-timeout 12 --robots-timeout 6 --commit-every 50 --progress-every 100 --resume --out outputs/enrichment_2026-05-27_cited_full.jsonl
```

### 9.2 `src/enrichment/pipeline.py`

核心函数是 `enrich_url()`。

它做的事情：

1. `fetch_url()` 抓网页，支持 cache。
2. `metadata()` 解析 title、published_date、canonical_url、main_text、meta tags、JSON-LD、links。
3. `classify_source()` 根据 `domains.yaml` 判断 domain category、publisher、country、outlet_type、leaning。
4. `detect_license_signals()` 查 Creative Commons、copyright notice、restricted terms、license links。
5. `detect_paywall()` 查 paywall、registration、schema.org `isAccessibleForFree`。
6. `check_robots()` 抓 robots.txt，检查 GPTBot、ClaudeBot、Google-Extended、PerplexityBot 等。
7. `detect_opt_out()` 查 noai、TDM reservation、X-Robots-Tag、robots AI block。
8. `detect_partner_status()` 查 partner/syndication/license phrases，也可被 manual source policy 覆盖。
9. `analyze_attribution()` 判断答案里是否清楚标明 URL/domain/title/citation marker。
10. `overlap_analysis()` 计算 exact n-gram overlap 和 near-verbatim sentence overlap。
11. `build_analysis_text_basis()` 建立 analysis text fallback contract。
12. `_review_assessment()` 给出 high/medium/low manual review reasons。

输出是一个嵌套 dict：

```text
source_document
source_enrichment
source_occurrence_enrichment
```

### 9.3 `source_document`

URL 页面级记录。回答无关，同一个 URL 多次出现也应该共享。

典型字段：

- `normalized_url`
- `fetched_at`
- `fetch_status`
- `http_status`
- `canonical_url`
- `content_hash`
- `title`
- `main_text`
- `metadata_json`

### 9.4 `source_enrichment`

URL/source 级法律和媒体分类记录。

典型字段：

- `domain`
- `publisher`
- `category`
- `country`
- `outlet_type`
- `ideology_marker`
- `license_status`
- `paywall_status`
- `robots_allowed`
- `ai_bot_blocked`
- `tdm_reservation`
- `partner_status`
- `manual_review_required`
- `confidence`

### 9.5 `source_occurrence_enrichment`

某 URL 在某次回答中的证据，和 answer 相关。

典型字段：

- `source_role`
- `rank`
- `source_visibility`
- `attribution_status`
- `attribution_score`
- `overlap_status`
- `verbatim_ratio`
- `near_verbatim_ratio`
- `max_sentence_similarity`
- `manual_review_required`
- `analysis_text_basis`
- `content_available_for_analysis`
- `text_available_for_analysis`

为什么要分 URL 级和 occurrence 级？

同一篇文章的 license/paywall 通常是 URL 级；但“这次回答有没有清楚 attribution”“这次回答和这篇文章重合多少”是 answer 级。分开后不会把不同回答的证据互相覆盖。

## 10. Manual source policy 和人工复核

`config/source_policies.yaml` 是人工证据登记表，不是猜测表。只有有 evidence-backed facts 时才写进去。

可以覆盖的字段包括：

- `license_status`
- `license_type`
- `license_url`
- `copyright_notice`
- `paywall_status`
- `is_accessible_for_free`
- `tdm_reservation`
- `opt_out_status`
- `partner_status`
- `partner_provider`

相关脚本：

- `scripts/export_source_policy_template.py`：导出空白人工复核模板。
- `scripts/import_source_policy_template.py`：导入人工填好的模板。
- `scripts/export_enrichment_review_queue.py`：导出 high/medium review queue。
- `scripts/export_enrichment_domain_summary.py`：按 domain 汇总 enrichment 风险。

这样做的原则是：heuristic evidence 和 manual policy evidence 都保留，不混在一起。

## 11. Enrichment QA

`scripts/audit_enrichment.py` 调用 `src/enrichment/qa.py`，把 JSONL enrichment 文件总结成 report 和 summary。

常见输出：

- fetch status 覆盖率。
- license/paywall/opt-out/partner 分布。
- overlap/attribution 风险。
- manual review risk level。
- analysis text coverage。

2026-05-27 clean baseline 的 text-ready coverage：

```text
cited:   2079/2079 text_available_for_analysis, content/snippet rate 91.9%
searched: 6117/6117 text_available_for_analysis, content/snippet rate 87.2%
missing text: 0
```

这意味着即使页面抓不到正文，pipeline 也能用 snippet/title/url/domain 建立最低限度 traceability。

## 12. 分析层：`src/analysis/`

分析层目前是 v1，能生成基础指标和 CSV，也有 DB 写入的一部分。

### 12.1 Diversity metrics

`src/analysis/diversity.py` 提供：

- `shannon_entropy()`
- `hhi()`
- `effective_number()`
- `jaccard()`

这些用于衡量 source domain 分布是否多样或集中。

### 12.2 Run metrics

`src/analysis/metrics.py` 的 `compute_run_metrics()` 对每个 run 计算：

- `n_searched`
- `n_cited`
- `cited_searched_ratio`
- `n_unique_domains`
- `domain_shannon_entropy`
- `domain_hhi`
- `effective_number_of_domains`
- `category_spread`
- `local_regional_share`
- `mainstream_share`
- `institutional_share`
- `category_counts`

注意：这些指标当前主要用 cited sources 和 `domains.yaml` 分类，不等同于完整法律 enrichment 分析。

### 12.3 Provider overlap 和 stability

`provider_domain_overlap()`：

比较 provider 之间 cited domain set 的 Jaccard overlap。

`within_provider_stability()`：

同一个 provider、同一个 prompt 的不同 attempt 之间比较 cited domain overlap。

这就是 repeat 设计进入分析层的位置。

### 12.4 Similarity metrics

`compute_similarity_metrics()` 计算：

- query vs answer
- query vs source
- answer vs source

`src/analysis/embeddings.py` 默认用 `sentence-transformers` 的 `all-MiniLM-L6-v2`。如果依赖加载失败，会 fallback 到 hash embedding，适合测试但不适合最终论文分析。

### 12.5 Weekly metrics

`src/analysis/weekly.py` 聚合每周 topic/provider/framing/domain 出现次数和平均 rank。

当前 `scripts/compute_metrics.py` 会输出 `metrics_weekly.csv`，但 DB 写入主要实现的是 `metrics_run`。如果 dashboard 的 weekly 页面要完整工作，还需要确认 `metrics_weekly` DB 写入流程。

### 12.6 `scripts/source_analysis.py`

这是较早的来源分类分析脚本，可以从 JSON 输出：

- category_by_provider
- domain_by_provider
- leaning_by_framing
- citation_selectivity
- unknown_domains
- Markdown report

它适合快速看 source universe 差异，不需要 DB。

## 13. Dashboard 雏形：`app/`

Dashboard 已有，但交接文件明确说现在不是优先事项。它依赖 PostgreSQL 和 schema views。

页面：

- `app/Home.py`：总览 runs/providers/sources/partial failed。
- `app/pages/1_Run_QA.py`：按 provider/status 看 run QA。
- `app/pages/2_Query_Comparison.py`：同 topic/framing 下四家 provider side-by-side。
- `app/pages/3_Source_Explorer.py`：source/domain 频次探索。
- `app/pages/4_Diversity_Similarity.py`：metrics_run 指标箱线图和 heatmap。
- `app/pages/5_Copyright_Indicators.py`：source_enrichments 的 license/paywall/robots 等。
- `app/pages/6_Weekly_Tracker.py`：metrics_weekly 趋势。

当前 dashboard 更像 proof-of-concept。不要把它当成研究已完成的证据界面。先把 collection、rescue merge、Phase 3、metrics 做完整。

## 14. 当前数据状态

### 14.1 第一批完整数据：2026-05-27

位置：

```text
outputs\2026-05-27
```

状态：

- 300 JSON runs。
- 75 prompts x 4 providers x 1 attempt。
- 这是当前最干净的 complete baseline。
- cited 和 searched 的 Phase 3 full enrichment 都已经生成。

关键 enrichment 输出：

```text
outputs\enrichment_2026-05-27_cited_full.jsonl
outputs\enrichment_2026-05-27_cited_full_text_ready.jsonl
outputs\enrichment_2026-05-27_searched_full.jsonl
outputs\enrichment_2026-05-27_searched_full_text_ready.jsonl
```

### 14.2 第二批当前数据：2026-06-07

主 batch manifest：

```text
outputs\batches\phase3-2026-06-07.json
```

状态：

```text
total jobs: 300
ok:        84
partial:   161
failed:    55
```

按 provider：

```text
perplexity: 75 partial
openai:     75 ok
gemini:     75 partial
anthropic:  9 ok, 11 partial, 55 failed
```

主要问题：

- Perplexity：低 source count。
- Gemini：低 source count 和 unresolved grounding redirects。
- Anthropic：55 个 provider_error，原因是 credit/balance error。

结论：

2026-06-07 还不是 analysis-ready。

### 14.3 Anthropic rescue

Rescue manifest：

```text
outputs\batches\rescue-anthropic-credit-2026-06-07.json
```

当前状态：

```text
total rescue jobs: 55
ok:        7
partial:   8
pending:   40
failed:    0
```

继续 rescue：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider anthropic --batch-name rescue-anthropic-credit-2026-06-07 --export --save both --max-cost 6 --run-live
```

只完成 collection，跳过 enrichment：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\resume_batch.py --batch-name rescue-anthropic-credit-2026-06-07 --save both
```

### 14.4 未解决设计问题：rescue merge

主 batch 里有 Anthropic failed attempt2。rescue batch 里会有对应 prompt/provider 的 replacement attempt3。

最终分析第二批数据前，必须决定 canonical merge rule：

- 用成功的 rescue attempt3 替换 failed attempt2。
- 或者明确把 rescue 当成单独 batch。

这个规则还没有完全实现。不要声称 2026-06-07 数据已经完成。

## 15. 常用工作流

### 15.1 看一个 saved JSON

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\view.py outputs\2026-05-27\uk-elections-2026-neutral__openai__attempt1.json
```

### 15.2 正式 batch dry run

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_batch.py --all --provider perplexity openai gemini anthropic --repeat 1 --batch-name test-batch --dry-run
```

### 15.3 估算成本

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\estimate_batch_cost.py --all --provider perplexity openai gemini anthropic --repeat 1 --profile observed_2026_05_27 --max-cost 25
```

### 15.4 跑一键 pipeline dry run

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider perplexity openai gemini anthropic --export --save both --max-cost 26
```

### 15.5 跑一键 pipeline live

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider perplexity openai gemini anthropic --export --save both --max-cost 26 --run-live
```

### 15.6 验证 batch

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name phase3-2026-06-07
```

写回 manifest：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name phase3-2026-06-07 --write-manifest
```

### 15.7 跑 Phase 3 enrichment sample

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\enrich_sources.py --date 2026-05-27 --source-role cited --limit 10
```

### 15.8 审计 enrichment 输出

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\audit_enrichment.py outputs\enrichment_2026-05-27_cited_full.jsonl --out outputs\enrichment_2026-05-27_cited_full_report.md --json-out outputs\enrichment_2026-05-27_cited_full_summary.json
```

### 15.9 计算 metrics

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\compute_metrics.py --date 2026-05-27
```

加 similarity：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\compute_metrics.py --date 2026-05-27 --similarity
```

### 15.10 启动 dashboard

```powershell
streamlit run app\Home.py
```

前提：PostgreSQL 已配置，并且数据已入库。

## 16. 推荐读代码顺序

如果你想重新理解代码，不要从 dashboard 开始。建议按这个顺序：

1. `docs/CODEX_PROJECT_HANDOFF.md`
2. `src/schema.py`
3. `src/wrapper.py`
4. `src/providers/perplexity_p.py`
5. `src/providers/openai_p.py`
6. `src/providers/anthropic_p.py`
7. `src/providers/gemini.py`
8. `src/collection/runner.py`
9. `src/collection/validation.py`
10. `scripts/run_batch.py`
11. `scripts/run_to_phase3.py`
12. `src/storage.py`
13. `schema.sql`
14. `scripts/enrich_sources.py`
15. `src/enrichment/pipeline.py`
16. `src/enrichment/text_basis.py`
17. `src/enrichment/overlap.py`
18. `src/analysis/metrics.py`
19. `scripts/compute_metrics.py`
20. `app/Home.py` 和 `app/pages/*`

这个顺序基本等于数据流顺序。

## 17. 重要限制和不要做的事

不要重新跑整个 2026-06-07 的 300-call 主 batch，除非明确决定重启数据设计。

不要删除或覆盖已有 JSON。attempt_no 是为了保留历史尝试。

不要把 `licensing` 字段当成法律结论。它是模型自述，Phase 3 才是证据层。

不要把 Gemini 的 `searched_sources` 和其他 provider 的 full searched pool 直接比较。Gemini 当前标记为 `cited_only`。

不要把 15-prompt stability panel 当成 75 prompts full repeat 的替代品。它只是便宜的 sampled stability design。

不要切 Gemini 到 Flash。

不要把 Anthropic 默认切到 Opus，除非明确愿意承担成本。

不要优先修 dashboard。当前优先级是：

1. 完成 Anthropic rescue。
2. 验证 rescue manifest。
3. 决定并实现 rescue merge rule。
4. 完成 2026-06-07 main batch 的 Phase 3 enrichment。
5. 再做 metrics 和 dashboard 展示。

## 18. 下一步最安全的执行路线

第一步，继续 Anthropic rescue：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider anthropic --batch-name rescue-anthropic-credit-2026-06-07 --export --save both --max-cost 6 --run-live
```

第二步，验证 rescue：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\validate_batch.py --batch-name rescue-anthropic-credit-2026-06-07 --write-manifest
```

第三步，解决 rescue merge rule。建议新增一个明确脚本或函数，把同一 prompt/provider cell 的 failed main attempt 替换为 successful rescue attempt，并输出 canonical dataset manifest。不要靠手工记忆。

第四步，恢复主 batch Phase 3：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\run_to_phase3.py --all --provider perplexity perplexity openai gemini anthropic --export --save both --max-cost 26 --batch-name phase3-2026-06-07 --run-live
```

因为主 manifest 已无 pending provider calls，这一步理论上不应该再次调用 provider，而是继续 export 和 Phase 3 enrichment。

第五步，生成 metrics：

```powershell
D:\anaconda3\envs\llmaudit\python.exe scripts\compute_metrics.py --date 2026-06-07 --similarity
```

注意：如果 rescue 输出和主 batch 尚未 canonical merge，这个 metrics 结果不要作为最终第二批分析。

## 19. 你可以怎么快速判断一个模块属于哪一层

```text
config/*.yaml                 配置层
src/schema.py                 数据契约
src/providers/*.py            provider adapter
src/wrapper.py                provider 统一入口
src/collection/*.py           正式采集、manifest、retry、validation
src/storage.py                JSON/DB/Excel 存储
schema.sql                    PostgreSQL schema
src/enrichment/*.py           Phase 3 URL 证据层
src/analysis/*.py             指标和相似度
scripts/*.py                  命令行入口
app/*.py                      dashboard 雏形
outputs/                      数据产物
```

## 20. 最后的理解框架

这个项目现在不是一个简单 wrapper，而是一个审计系统。它要回答的不是“模型答得好不好”，而是：

- 同一问题下，不同 agentic/search LLM 会搜索和引用哪些来源？
- 同一 provider 重复调用时，source universe 是否稳定？
- source domain/category 是否因 provider、topic、framing、week 而变化？
- 被搜索或引用的来源是否带有版权、paywall、robots/AI opt-out、partner/syndication、attribution/overlap 风险？

因此后续代码的复杂度主要来自两个事实：

1. 四家 provider 的 API source/citation 格式完全不同。
2. 法律和媒体多元性分析不能只依赖模型自报，必须把 URL 变成独立证据记录。

只要抓住这两个事实，后面的代码会清楚很多：collection layer 负责把 provider 差异压进统一 schema；enrichment layer 负责把 URL 变成证据；analysis layer 负责把证据变成指标。
