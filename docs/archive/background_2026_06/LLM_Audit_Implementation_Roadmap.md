# LLM Audit Pipeline：从 Demo 到研究级系统的实施路线图

**项目名称**：The algorithmic gatekeeper: Auditing media pluralism, market harms and copyright liability in agentic AI  
**适用代码库**：`AvataGarde/wrapper_demo`  
**版本**：2026-06-06  
**目标读者**：RA / 技术实现者 / 法律与媒体研究团队

---

## 1. 一句话结论

当前代码已经完成了“能跑起来的多模型 API wrapper demo”：可以读取 75 个 prompts，调用 Perplexity、OpenAI、Anthropic、Gemini，统一成 `StandardResponse`，保存 JSON，并提供 Excel 导出和 PostgreSQL schema 雏形。下一步不应该直接先做 dashboard，而应先把系统变成**可重复、可审计、可分析**的数据管线：

1. **先修复阻塞性 bug 和数据契约**，保证每次 run 都能稳定、完整、可迁移地进入数据库。
2. **再实现 collection hardening**，包括并发、重试、rate limit、search-on/search-off、provider config logging。
3. **再做 source enrichment**，因为版权、licensing、paywall、robots、verbatim overlap 不能只靠模型自我陈述。
4. **再做 embeddings、similarity、clustering 和 diversity metrics**。
5. **最后做 Streamlit/Plotly dashboard 和 7-day scheduler**。

---

## 2. 当前代码状态

### 2.1 已经实现的部分

| 模块 | 当前状态 | 说明 |
|---|---|---|
| Provider adapters | 已初步实现 | `src/providers/` 已有 Perplexity、OpenAI、Anthropic、Gemini 四个 adapter。 |
| Provider registry | 已实现但很轻 | `src/wrapper.py` 用 `PROVIDERS` 字典统一 dispatch。 |
| Prompt loading | 已实现 | `prompts.yaml` 支持 75 prompts，`src/prompts.py` 支持 `load_prompts()`、`filter_prompts()`、`get_prompt()`。 |
| System prompts | 已实现但需修 | `system_prompts.yaml` 有 provider-specific prompt，要求 JSON 输出和六个 structured fields。 |
| Standard response | 已实现 | `StandardResponse` 已包含 provider、model、prompt、answer、structured fields、cited/searched sources、reasoning、raw、usage、latency、error。 |
| CLI runner | 已实现 | `scripts/run.py` 支持 `--prompt`、`--topic`、`--all`、`--provider`、`--repeat`、`--export`。 |
| File storage | 已实现 | 每次 run 保存为 `outputs/YYYY-MM-DD/<prompt_id>__<provider>__attempt<N>.json`。 |
| Excel export | 已实现 | `export_excel()` 输出一行一个 run。 |
| PostgreSQL schema | 已有雏形 | `schema.sql` 已有 `queries`、`runs`、`raw_responses`、`answers`、`reasoning_steps`、`searched_sources`、`cited_sources`、`source_metrics`。 |
| Migration script | 已有雏形 | `scripts/migrate.py` 将 JSON outputs 导入 PostgreSQL。 |
| Embedding 依赖 | 已安装但未使用 | `sentence-transformers`、`scikit-learn` 等已在 `requirements.txt` 中。 |

### 2.2 现在最重要的问题

| 优先级 | 问题 | 影响 | 修复建议 |
|---|---|---|---|
| P0 | `src/storage.py` 里 `build_db_records()` 多了一个 `]` | 代码可能无法 import，DB 保存和 migration 会失败 | 删除多余括号，并加 `python -m compileall` / pytest。 |
| P0 | `storage.py` 插入表名不一致：先 `DELETE FROM cited_sources`，后 `INSERT INTO citations` | schema 里没有 `citations` 表，DB 保存会失败 | 统一为 `cited_sources`；更推荐重构为 `source_occurrences`。 |
| P0 | `DB_ENABLED_ENV = "FALSE"` | `.env` 里的 `ENABLE_DB_SAVE=both` 实际不会被读取 | 改为 `DB_ENABLED_ENV = "ENABLE_DB_SAVE"`。 |
| P0 | `.env.example` 使用 `GOOGLE_API_KEY`，Gemini adapter 读取 `GEMINI_API_KEY` | Gemini 配置容易失败 | 统一为 `GEMINI_API_KEY`，或 adapter 同时兼容二者。 |
| P0 | system prompt 的 JSON 示例有些地方少逗号 | 会增加模型输出 malformed JSON 的概率 | 修复所有 provider prompt，尽量依赖 provider-native structured output。 |
| P1 | OpenAI / Anthropic / Gemini usage cost 当前多为 0 | 无法稳定估计 weekly cost | 建 `config/pricing.yaml`，按 model 计算成本。 |
| P1 | wrapper 是串行调用，无统一 retry / backoff / rate limit | 大规模 1,800 responses 容易中断，且 Gemini quota 有限制 | 用 `tenacity` + per-provider rate limit + batch resume。 |
| P1 | provider config 没完整入库 | 后续无法复现实验条件 | 每次 run 存 model、search settings、reasoning settings、system_prompt_hash、code_commit。 |
| P1 | legal/licensing 目前主要是模型 self-report | 不能支撑法律/版权分析 | 建 source enrichment pipeline，自动抓取和解析 cited/searched URLs。 |
| P1 | Gemini 只能拿 grounding/cited，不是真正完整 searched pool | searched/cited ratio 不能和其他 provider 直接比较 | 在 schema 增加 `source_visibility = full_pool / cited_only / unknown`，dashboard 中显式标注。 |

---

## 3. 和项目 brief 的差距对齐

| Brief / methodology 需求 | 当前代码状态 | 还需要实现 |
|---|---|---|
| 同一组 polarising queries 发送给 Perplexity、Gemini、ChatGPT/OpenAI、Claude/Anthropic | 已基本支持 | 需要固定 provider configs，并把 configs 入库。 |
| 记录 full query、timestamp、model/version metadata、system prompt/wrapper instructions、final answer | 部分支持 | 增加 system prompt hash、prompt version、code commit、retrieval mode、reasoning mode。 |
| 记录 reasoning / planning fields where exposed | 部分支持 | 统一 reasoning 字段的类型、来源、可见性；不要声称无法获得的 chain-of-thought 是完整 CoT。 |
| 区分 searched sources 和 cited sources | 部分支持 | 统一 DB schema，记录 source role、rank、citation span、claim support。 |
| 对每个 cited item 建 structured source record | 部分支持 | 增加 domain、canonical URL、source category、publisher、country、outlet type、ideology marker、local/national marker。 |
| 记录 copyright/licensing/paywall/opt-out/uncertain source indicators | 基本未实现 | 实现 URL fetch + HTML metadata parse + robots/TDM/paywall/license heuristics + manual registry。 |
| query-source-answer semantic similarity | schema 预留 embedding，未实现 | 实现 embedding pipeline 和 cosine similarity metrics。 |
| clustering and 2D source scatter | 未实现 | 使用 UMAP 或 t-SNE，按 outlet type / category / licensing 状态着色。 |
| source diversity index | 未实现 | 实现 Shannon entropy、HHI/Simpson、effective number of sources、category/local/ideological spread。 |
| 7-day tracker | 未实现 | 增加 batch/week/run_group 表和 weekly scheduler。 |
| dashboard | 未实现 | Streamlit + Plotly 多页 app。 |
| search on/off baseline | 未实现 | 给每个 provider 增加 `retrieval_mode = web_search / no_search`。 |
| data cleaning and technical documentation | 部分有 README | 增加 `DATA_DICTIONARY.md`、`METHODS.md`、`RUNBOOK.md`、`KNOWN_LIMITATIONS.md`。 |

---

## 4. 推荐实现顺序

### Phase 0 — 修复 demo 到“可稳定运行”

**目标**：保证现有 4-provider collection 不因为基础 bug、schema mismatch、配置不一致而失败。  
**为什么先做**：如果现在直接跑 1,800 responses，后面很可能无法可靠迁移、复现和分析。

#### 需要实现

1. 修复 `src/storage.py`
   - 删除 `build_db_records()` 中多余的 `]`。
   - 把 `INSERT INTO citations` 改成 `INSERT INTO cited_sources`。
   - 把 `DB_ENABLED_ENV = "FALSE"` 改成 `DB_ENABLED_ENV = "ENABLE_DB_SAVE"`。
   - `DEFAULT_SAVE_MODE` 建议保持 `file`，正式采集时通过 `.env` 设置 `ENABLE_DB_SAVE=both`。

2. 修复配置命名
   - `.env.example` 改成：
     ```env
     GEMINI_API_KEY=...
     GOOGLE_API_KEY=...  # optional alias
     ```
   - Gemini adapter 改成：
     ```python
     api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
     ```

3. 修复 system prompts
   - JSON 示例中 `"answer": "your answer"` 后面要有逗号。
   - 把 answer length 统一成 brief/prompt 中确定的值；现在文件中有 120 words 和 150 words 两种表述，建议统一记录为 `answer_word_limit` config。
   - 不要在 OpenAI/Gemini/Anthropic prompt 中强制 “must use at least 10 sources”，除非 provider API 能稳定满足；否则它会诱导模型在 structured fields 中夸大或错报 source use。建议把这个变成 provider config：`target_sources: 6-10`，并以实际 API 返回为准。

4. 增加最小测试
   - `tests/test_schema.py`：验证 `StandardResponse` 能序列化/反序列化。
   - `tests/test_storage.py`：用 fake `StandardResponse` 验证 `build_db_records()`。
   - `tests/test_prompts.py`：确认 75 prompts、15 topics、5 framings。
   - `python -m compileall src scripts` 作为 CI 基线。

#### 完成标准

- `python -m compileall src scripts` 通过。
- `python scripts/run.py --prompt uk-elections-2026-neutral --provider perplexity --repeat 1` 能保存 JSON。
- `ENABLE_DB_SAVE=both python scripts/run.py ...` 能写入 PostgreSQL。
- `python scripts/migrate.py --fail-fast` 能迁移已有 JSON。

---

### Phase 1 — 重构数据契约和数据库 schema

**目标**：把 demo JSON 变成真正能支撑方法论的 research database。  
**为什么在采集前做**：schema 一旦在正式采集中反复改，会导致历史数据迁移成本很高。

#### 建议新的核心表

当前 `searched_sources` 和 `cited_sources` 分表能用，但后续会重复很多字段。更推荐改成：

```sql
queries
runs
run_configs
raw_responses
answers
reasoning_events
source_occurrences
source_documents
source_enrichments
domain_registry
embeddings
metrics_run
metrics_weekly
batches
```

#### 表设计建议

| 表 | 用途 | 关键字段 |
|---|---|---|
| `queries` | prompt master table | `id`, `topic`, `framing`, `text`, `prompt_version`, `query_embedding` |
| `batches` | 一次 collection batch | `id`, `batch_name`, `week_start`, `started_at`, `ended_at`, `git_commit`, `notes` |
| `runs` | 一次 provider call | `id`, `batch_id`, `query_id`, `provider`, `model`, `attempt_no`, `retrieval_mode`, `status`, `timestamp`, `latency_ms`, `tokens`, `cost` |
| `run_configs` | 实验可复现配置 | `run_id`, `system_prompt_hash`, `system_prompt_text`, `provider_settings_json`, `wrapper_version`, `api_version` |
| `answers` | 模型最终输出 | `run_id`, `answer`, six structured fields, `answer_embedding`, `parse_status` |
| `reasoning_events` | provider 暴露的 reasoning/tool events | `run_id`, `event_type`, `step_no`, `content`, `raw_json`, `is_exposed_by_provider` |
| `source_occurrences` | 每次 run 中出现的 source | `run_id`, `source_role`, `rank`, `url`, `normalized_url`, `resolved_url`, `domain`, `title`, `snippet`, `published_date`, `citation_marker`, `answer_span`, `source_visibility` |
| `source_documents` | URL 抓取后的页面级信息 | `normalized_url`, `fetched_at`, `fetch_status`, `http_status`, `canonical_url`, `content_hash`, `title`, `main_text`, `metadata_json` |
| `source_enrichments` | 法律/媒体分类 | `normalized_url`, `domain`, `category`, `country`, `outlet_type`, `leaning`, `paywall_status`, `license_status`, `robots_status`, `tdm_reservation`, `partner_status`, `confidence` |
| `embeddings` | 通用 embedding storage | `entity_type`, `entity_id`, `model`, `vector`, `created_at` |
| `metrics_run` | 每个 run 的分析结果 | `run_id`, `n_searched`, `n_cited`, `cited_searched_ratio`, `diversity_index`, `hhi`, `local_share`, `mainstream_share` |
| `metrics_weekly` | tracker 聚合 | `week_start`, `topic`, `provider`, `framing`, `domain`, `appearances`, `avg_rank`, `new_or_returning` |

#### StandardResponse 建议扩展

把现在的 `Search_Result` 扩展为：

```python
class SourceOccurrence(BaseModel):
    source_role: Literal["searched", "cited", "grounding", "recommended"]
    url: str
    normalized_url: str | None = None
    resolved_url: str | None = None
    domain: str | None = None
    title: str | None = None
    snippet: str | None = None
    published_date: str | None = None
    rank: int | None = None
    citation_marker: str | None = None
    cited_text: str | None = None
    answer_start: int | None = None
    answer_end: int | None = None
    provider_source_id: str | None = None
    source_visibility: Literal["full_pool", "cited_only", "unknown"] = "unknown"
    raw: dict[str, Any] = Field(default_factory=dict)
```

`StandardResponse` 中继续保留 `searched_sources` / `cited_sources` 作为兼容字段，但内部保存时统一转成 `source_occurrences`。

#### 完成标准

- 所有旧 JSON 可以 migration 到新 schema。
- 每个 run 都能追溯：prompt text、system prompt、provider settings、model version、raw response、answer、searched/cited sources。
- Dashboard 不再直接读 JSON，而是读 PostgreSQL view。

---

### Phase 2 — Collection layer hardening

**目标**：从“脚本循环调用 API”升级成“可恢复、可重复、可控制成本的批量采集器”。

#### 需要实现

1. Provider configs

新增：

```text
config/
  providers.yaml
  pricing.yaml
  experiment.yaml
```

`providers.yaml` 示例：

```yaml
openai:
  model: gpt-5.4
  retrieval_modes:
    web_search:
      tool: web_search
      search_context_size: low
    no_search:
      tools: []
  max_retries: 3
  timeout_seconds: 120
  rate_limit_per_minute: 20

anthropic:
  model: claude-opus-4-5
  retrieval_modes:
    web_search:
      tool: web_search_20250305
      max_uses: 2
    no_search:
      tools: []
  max_retries: 3

perplexity:
  model: sonar-pro
  retrieval_modes:
    web_search:
      web_search_options:
        search_type: pro
        max_results: 10
    no_search:
      disable_search: true

gemini:
  model: gemini-3.1-pro-preview
  retrieval_modes:
    web_search:
      tool: google_search
      thinking_budget: 2000
    no_search:
      tools: []
  daily_request_limit: 250
```

2. Batch runner

把 `scripts/run.py` 保留为 demo/手动工具，新增：

```text
scripts/run_batch.py
scripts/resume_batch.py
scripts/validate_batch.py
```

Batch runner 应支持：

```bash
python scripts/run_batch.py \
  --all \
  --provider perplexity openai anthropic gemini \
  --repeat 6 \
  --retrieval-mode web_search \
  --batch-name week-2026-06-08 \
  --save both
```

3. Retry / backoff / failure handling

使用 `tenacity`：

```python
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=4, max=60),
    retry=retry_if_exception_type((TimeoutError, RateLimitError, APIError)),
)
def call_provider(...):
    ...
```

每次失败也要写入 `runs`，状态为 `failed`，并保存 error message。不要让一个 provider 失败导致整个 batch 丢失。

4. Search-on / search-off baseline

每个 provider 需要两个模式：

| 模式 | 目的 |
|---|---|
| `web_search` | 研究 agentic retrieval / citation behaviour。 |
| `no_search` | 作为 baseline，区分 retrieval/back-end 效果和 model prior。 |

5. Gemini 特殊处理

- 不使用 Gemini Flash 的模型自报 URL 作为证据。
- 只使用 `grounding_metadata.grounding_chunks` 和 `grounding_supports`。
- 如果无法 resolve `vertexaisearch.cloud.google.com`，标记为 `unresolved_redirect`，不要直接当成最终 publisher domain。
- 因为 Gemini quota 和稳定性问题，batch runner 需要 provider-specific queue 和 resume。

#### 完成标准

- 可以中断后 resume，不重复覆盖 attempt。
- 每个 provider 的 settings 被写入 `run_configs`。
- 失败 run 有记录，有 error category。
- 可以生成一份 batch QA report：成功率、失败率、成本、token、source counts、parse failures。

---

### Phase 3 — Source enrichment layer

**目标**：把 URL 变成可用于法律、版权、媒体多元性分析的 source-level records。

#### 为什么必须单独做 enrichment

API 返回的 citation 通常只是 URL、title、snippet。项目 brief 需要的内容包括 licensed/partner/paywalled/opt-out/uncertain sources、verbatim or near-verbatim overlap、attribution clarity。这些不能可靠地只靠模型回答里的 `licensing` 字段得到，必须对 cited/searched URLs 做独立抓取和解析。

#### 模块结构建议

```text
src/enrichment/
  __init__.py
  fetch.py              # resolve redirects, fetch HTML, cache result
  extract.py            # title, article text, metadata, dates
  license_signals.py    # ©, CC, schema.org license, IPTC, usageInfo
  robots.py             # robots.txt, TDM / AI crawler indicators
  paywall.py            # metered/subscription/isAccessibleForFree heuristics
  attribution.py        # clickable/direct attribution checks
  overlap.py            # verbatim / near-verbatim overlap
  classify.py           # domain registry + source categories
  pipeline.py           # orchestrates all enrichment jobs
```

#### 需要记录的 enrichment 字段

| 类别 | 字段 |
|---|---|
| URL resolution | `normalized_url`, `resolved_url`, `canonical_url`, `redirect_chain`, `fetch_status`, `http_status` |
| Domain/source category | `domain`, `publisher`, `category`, `country`, `outlet_type`, `local_regional_national`, `ideology_marker`, `category_confidence` |
| Licensing | `copyright_notice`, `license_url`, `license_type`, `cc_license`, `usage_info`, `terms_url`, `license_status` |
| Paywall/access | `is_accessible_for_free`, `paywall_status`, `subscription_marker`, `metered_marker` |
| Opt-out/reservation | `robots_allowed`, `robots_user_agent`, `ai_bot_blocked`, `tdm_reservation`, `noai_marker`, `noydir/noarchive` |
| Partner/preferred status | `partner_status`, `partner_source`, `manual_review_required` |
| Text overlap | `verbatim_overlap_ratio`, `near_verbatim_overlap_ratio`, `longest_common_sequence`, `answer_coverage_by_source` |
| Attribution | `has_clickable_citation`, `citation_points_to_primary_source`, `citation_points_to_intermediary`, `attribution_clarity_score` |

#### Domain registry

把 preliminary findings 里的 domain category registry 提取成正式文件：

```text
config/domains.yaml
```

格式建议：

```yaml
version: 2026-06-06
categories:
  mainstream-news-uk:
    description: UK national news outlets
  local-civic:
    description: Local/regional/community media
suffix_rules:
  - suffix: .gov.uk
    category: government
    country: GB
  - suffix: wikipedia.org
    category: encyclopedia
domains:
  theguardian.com:
    category: mainstream-news-uk
    country: GB
    outlet_type: national
    leaning: centre-left
    reviewed_by: human
    confidence: high
```

注意：`leaning` 字段必须标记 `confidence` 和 `reviewed_by`，不要把 Claude 预分类直接当作事实。

#### Overlap / verbatim ratio 实现

最低可行版：

1. 取 answer 文本，去 citation tags、lowercase、标准化 whitespace。
2. 取 fetched article main text。
3. 生成 8-gram 或 10-gram。
4. 计算 answer n-gram 中有多少出现在 source text：
   ```python
   verbatim_ratio = matched_answer_ngrams / total_answer_ngrams
   ```
5. near-verbatim 可用 sentence-transformer 或 rapidfuzz 做句子级相似度。

#### 完成标准

- 每个 cited URL 都有 enrichment record，fetch 失败也有状态。
- 每个 run 可以计算：paywalled share、licensed/uncertain share、robots/opt-out share、verbatim overlap。
- legal dashboard 不再只展示模型自报 licensing，而是展示自动检测 + manual review 状态。

---

### Phase 4 — Embeddings, similarity, clustering, diversity metrics

**目标**：实现 brief 中的 semantic mapping、bias heatmap、source clustering、source diversity index。

#### Embedding pipeline

新增：

```text
src/analysis/
  embeddings.py
  similarity.py
  diversity.py
  overlap.py
  clustering.py
  weekly.py
scripts/compute_embeddings.py
scripts/compute_metrics.py
```

使用现有依赖 `sentence-transformers` 即可。由于 `schema.sql` 当前 vector dimension 是 `vector(384)`，建议先用 384 维模型，例如 `all-MiniLM-L6-v2`。如果改用其他维度模型，必须同步修改 schema。

#### 三类核心 similarity

| 指标 | 解释 | 用途 |
|---|---|---|
| `sim_query_answer` | query ↔ answer | 模型是否直接回应问题，是否被 framing 拉动。 |
| `sim_query_source` | query ↔ source text/snippet | 检查检索源是否和用户问题语义接近。 |
| `sim_answer_source` | answer ↔ source text/snippet | 检查最终答案更接近哪些来源或来源 cluster。 |

#### Diversity / concentration metrics

建议第一版实现：

| 指标 | 公式/方法 | 含义 |
|---|---|---|
| `n_unique_domains` | count unique domains | 来源广度。 |
| `cited_searched_ratio` | `n_cited / n_searched` | 模型内部过滤强度。 |
| `domain_shannon_entropy` | Shannon entropy | 来源分布多样性。 |
| `domain_hhi` | sum share² | 集中度；越高越集中。 |
| `effective_number_of_domains` | exp(entropy) | 可解释的有效来源数。 |
| `category_spread` | count unique categories | 是否只集中在 government/mainstream/social 等少数类别。 |
| `local_regional_share` | local/regional cited sources / all cited | 是否覆盖 local/community voices。 |
| `mainstream_share` | mainstream cited sources / all cited | 是否偏向主流媒体。 |
| `institutional_share` | government + encyclopedia + thinktank / all cited | 是否偏向机构性来源。 |
| `rank_weighted_diversity` | 按 rank 加权 entropy | 排名靠前的来源是否集中。 |
| `provider_jaccard_overlap` | Jaccard(domain sets) | provider 之间的信息宇宙重合度。 |
| `within_provider_stability` | repeat 间 Jaccard / rank-biased overlap | 同一 prompt 多次运行是否稳定。 |

#### 2D clustering

第一版可以用 t-SNE，因为 `scikit-learn` 已安装；若要 UMAP，需要新增 `umap-learn`。

输出字段：

```text
source_embedding_2d
  normalized_url
  domain
  x
  y
  category
  outlet_type
  license_status
  provider
  topic
  week_start
```

#### 完成标准

- 每个 run 都有 `metrics_run`。
- 每个 week/topic/provider/framing 都有 `metrics_weekly`。
- 可以导出 `similarity_matrix.csv`、`domain_by_provider.csv`、`weekly_source_drift.csv`。

---

### Phase 5 — Dashboard / Presentation layer

**目标**：让法律和媒体研究团队可以边采集边看趋势，而不是只看 JSON/Excel。

#### 依赖

当前 requirements 里没有 Streamlit 和 Plotly。新增：

```text
streamlit>=1.40
plotly>=5.24
altair>=5.0  # optional
umap-learn>=0.5  # optional, if using UMAP
beautifulsoup4
trafilatura or readability-lxml
rapidfuzz
httpx
```

#### Dashboard 页面设计

```text
app/
  Home.py
  pages/
    1_Run_QA.py
    2_Query_Comparison.py
    3_Source_Explorer.py
    4_Similarity_Heatmap.py
    5_Diversity_Index.py
    6_Weekly_Tracker.py
    7_Copyright_Licensing.py
    8_Data_Export.py
```

| 页面 | 必备功能 |
|---|---|
| Run QA | batch 成功率、失败原因、成本、latency、parse failures、Gemini unresolved redirects。 |
| Query comparison | 选择 topic/prompt/framing/week，四个 provider side-by-side 展示 answer、reasoning、searched/cited sources。 |
| Source explorer | URL/domain 维度查看出现次数、rank、provider、topic、category、license/paywall/robots 状态。 |
| Similarity heatmap | query-source、answer-source、query-answer 的 matrix 和 heatmap。 |
| Diversity index | source diversity、HHI、effective domains、local share、mainstream share、institutional share。 |
| Weekly tracker | 每 7 天同一 seed topic 的 source mix、rank drift、新增/消失来源。 |
| Copyright/licensing | licensed/partner/paywalled/uncertain/opt-out/verbatim overlap/attribution clarity。 |
| Export | CSV/Excel/JSONL 导出，按 batch/topic/provider/framing 过滤。 |

#### Dashboard 不应先做的原因

Dashboard 是 presentation layer。它依赖：

1. 稳定 DB schema。
2. source enrichment 字段。
3. analysis metrics。
4. weekly aggregation。

如果现在先做 dashboard，只能展示 answers 和 URLs，不能回答 project brief 中真正关心的 media pluralism、market harm、copyright/licensing risk。

#### 完成标准

- 非技术研究者可以在 dashboard 中完成一次基本分析：选择一个 topic，对比四个 provider，看 source mix、citation selectivity、diversity、licensing indicators。
- 每个图都能追溯到 run_id/source URL/raw response。
- Dashboard 标注 data quality：Gemini cited-only、fetch failed、manual review pending、category confidence。

---

### Phase 6 — 7-day scheduler and operations

**目标**：实现项目计划中的 weekly tracker。

#### 推荐方案

若运行环境是本地/服务器：

```cron
0 8 * * MON cd /path/to/wrapper_demo && . .venv/bin/activate && python scripts/run_batch.py --all --provider perplexity openai anthropic gemini --repeat 1 --retrieval-mode web_search --batch-name week-$(date +\%F) --save both
```

若使用 GitHub Actions：

```yaml
name: weekly-llm-audit
on:
  schedule:
    - cron: "0 8 * * 1"
  workflow_dispatch:
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - run: python scripts/run_batch.py --all --provider perplexity openai anthropic gemini --repeat 1 --retrieval-mode web_search --save both
        env:
          DATABASE_URL: ${{ secrets.DATABASE_URL }}
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          PERPLEXITY_API_KEY: ${{ secrets.PERPLEXITY_API_KEY }}
```

#### 运营要求

- 每个 weekly batch 有唯一 `batch_id`。
- 支持 resume，不要因为 Gemini quota 失败导致其他 provider 数据丢失。
- 每周自动生成 QA report：`reports/week-YYYY-MM-DD.md`。
- 保存成本和 token usage，提前预估 6-week budget。

---

## 5. 最终推荐文件结构

```text
wrapper_demo/
├── config/
│   ├── providers.yaml
│   ├── pricing.yaml
│   ├── experiment.yaml
│   └── domains.yaml
├── app/
│   ├── Home.py
│   └── pages/
│       ├── 1_Run_QA.py
│       ├── 2_Query_Comparison.py
│       ├── 3_Source_Explorer.py
│       ├── 4_Similarity_Heatmap.py
│       ├── 5_Diversity_Index.py
│       ├── 6_Weekly_Tracker.py
│       └── 7_Copyright_Licensing.py
├── src/
│   ├── core/
│   │   ├── models.py
│   │   ├── config.py
│   │   └── logging.py
│   ├── providers/
│   │   ├── base.py
│   │   ├── perplexity_p.py
│   │   ├── openai_p.py
│   │   ├── anthropic_p.py
│   │   └── gemini.py
│   ├── collection/
│   │   ├── runner.py
│   │   ├── retry.py
│   │   ├── rate_limits.py
│   │   └── validation.py
│   ├── db/
│   │   ├── connection.py
│   │   ├── repository.py
│   │   └── migrations/
│   ├── enrichment/
│   │   ├── fetch.py
│   │   ├── extract.py
│   │   ├── classify.py
│   │   ├── license_signals.py
│   │   ├── paywall.py
│   │   ├── robots.py
│   │   ├── attribution.py
│   │   └── overlap.py
│   ├── analysis/
│   │   ├── embeddings.py
│   │   ├── similarity.py
│   │   ├── diversity.py
│   │   ├── clustering.py
│   │   └── weekly.py
│   └── export/
│       ├── excel.py
│       └── csv.py
├── scripts/
│   ├── run.py
│   ├── run_batch.py
│   ├── resume_batch.py
│   ├── migrate.py
│   ├── enrich_sources.py
│   ├── compute_embeddings.py
│   ├── compute_metrics.py
│   └── weekly_report.py
├── tests/
│   ├── test_prompts.py
│   ├── test_schema.py
│   ├── test_storage.py
│   ├── test_enrichment.py
│   └── test_metrics.py
├── docs/
│   ├── METHODS.md
│   ├── DATA_DICTIONARY.md
│   ├── RUNBOOK.md
│   ├── KNOWN_LIMITATIONS.md
│   └── IMPLEMENTATION_ROADMAP.md
├── schema.sql
├── prompts.yaml
├── system_prompts.yaml
└── requirements.txt
```

---

## 6. 具体任务清单

### P0：立即做

| Task | 文件 | 输出 |
|---|---|---|
| 修复 `storage.py` 语法和表名 bug | `src/storage.py` | DB save/migrate 可运行。 |
| 修复 DB env var | `src/storage.py`, `.env.example` | `ENABLE_DB_SAVE=both` 生效。 |
| 修复 Gemini API key 命名 | `.env.example`, `src/providers/gemini.py` | Gemini 可按文档配置。 |
| 修复 prompt JSON 示例 | `system_prompts.yaml` | 减少 malformed JSON。 |
| 增加 compile/test baseline | `tests/`, GitHub Actions | 每次修改能快速发现坏掉的 import/schema。 |

### P1：正式采集前必须做

| Task | 文件/模块 | 输出 |
|---|---|---|
| 新 schema / migration | `schema.sql`, `scripts/migrate.py` | 可支撑 source occurrence、run config、batch。 |
| Provider config registry | `config/providers.yaml` | 模型和 search settings 可复现。 |
| Pricing registry | `config/pricing.yaml` | 成本自动计算。 |
| Batch runner + resume | `scripts/run_batch.py`, `src/collection/` | 1,800 responses 可控采集。 |
| Search-off mode | all adapters | 可做 no-search baseline。 |
| Provider-level validation | `src/collection/validation.py` | JSON parse、source counts、empty answer、fake URL 标记。 |

### P2：分析前必须做

| Task | 文件/模块 | 输出 |
|---|---|---|
| URL fetch/resolve/cache | `src/enrichment/fetch.py` | 每个 cited/searched URL 有 fetch status。 |
| Domain registry | `config/domains.yaml` | 来源类别和 outlet metadata。 |
| License/paywall/robots parser | `src/enrichment/` | legal indicators。 |
| Verbatim/near-verbatim overlap | `src/enrichment/overlap.py` | overlap ratios。 |
| Embeddings | `src/analysis/embeddings.py` | query/answer/source vectors。 |
| Similarity metrics | `src/analysis/similarity.py` | query↔answer/source, answer↔source。 |
| Diversity metrics | `src/analysis/diversity.py` | diversity index / concentration。 |

### P3：展示和交付

| Task | 文件/模块 | 输出 |
|---|---|---|
| Streamlit dashboard | `app/` | side-by-side comparison、heatmap、tracker、legal indicators。 |
| Weekly scheduler | GitHub Actions / cron | 每 7 天自动采集。 |
| Weekly report | `scripts/weekly_report.py` | Markdown/CSV report。 |
| Documentation | `docs/` | METHODS、DATA_DICTIONARY、RUNBOOK、KNOWN_LIMITATIONS。 |

---

## 7. 建议的最小可交付版本（MVP）

如果时间有限，建议不要追求一次做完所有功能。MVP 应该包含：

1. **稳定采集**：4 providers × 75 prompts × 1 repeat，能写 PostgreSQL。
2. **可复现配置**：每个 run 记录 provider settings、system prompt hash、model、retrieval mode。
3. **source occurrence**：searched/cited 分清楚，rank、domain、URL、title、snippet 入库。
4. **basic source classification**：用 `domains.yaml` 标注 government/mainstream/local/social/thinktank 等。
5. **basic metrics**：`n_searched`、`n_cited`、`cited_searched_ratio`、unique domains、category shares、Jaccard overlap。
6. **basic dashboard**：query comparison + source distribution + cited/searched ratio + category chart。

这个 MVP 就已经可以复现 preliminary finding 中最有价值的观察：provider 之间 source universe 差异、OpenAI 的 retrieval/citation filtering、Gemini 的不稳定或 cited-only 限制、Anthropic 的 institutional tendency 等。之后再叠加 copyright/legal enrichment。

---

## 8. 方法论上的注意事项

1. **不要把模型输出的 `licensing` 字段当作法律结论**。它可以作为 model self-report，但真正分析要基于 source enrichment。
2. **不要把 searched/cited ratio 对 Gemini 直接和其他 provider 对比**，除非明确标记 Gemini 的 source visibility 不是 full searched pool。
3. **不要把 provider 差异完全归因于 LLM 本身**。不同 provider 的 search backend 不同，这需要在 limitations 中说明。
4. **不要把 simulated prompting 说成 user experience study**。这是 system-level gatekeeping audit，不是用户行为研究。
5. **不要在人工审核前固定 ideological leaning**。可以先用 domain registry 做 provisional label，但 dashboard 必须显示 confidence/manual-review status。
6. **不要先做漂亮 dashboard 再补数据**。本项目的核心价值来自 auditable data + source/legal enrichment + metrics。

---

## 9. 推荐开发里程碑

| 顺序 | 里程碑 | 产出 | 可验收结果 |
|---|---|---|---|
| 1 | Stabilise demo | 修复 P0 bug + tests | 单 prompt 四 provider 可运行，DB 可写。 |
| 2 | Schema v2 | migration + source_occurrences + run_configs | JSON outputs 可迁移，run 可复现。 |
| 3 | Batch collection | run_batch + resume + rate limits | 可跑 75 prompts × 4 providers × repeat。 |
| 4 | Source registry | `domains.yaml` + classification | source category distribution 可自动生成。 |
| 5 | Enrichment v1 | fetch/license/paywall/robots/overlap | legal indicators 可展示。 |
| 6 | Metrics v1 | similarity + diversity + overlap metrics | heatmap/diversity/tracker 有数据。 |
| 7 | Dashboard v1 | Streamlit app | 研究团队可交互探索结果。 |
| 8 | Weekly operation | scheduler + weekly report | 7-day tracker 自动更新。 |
| 9 | Documentation | methods/data dictionary/runbook | 可交给团队使用和复核。 |

---

## 10. 下一步最小 patch 顺序

建议按这个顺序提交 PR / commits：

1. `fix/storage-db-blockers`
   - 修复 `storage.py` 语法、表名、env var。
2. `fix/env-and-prompts`
   - 修复 Gemini key、system prompt JSON 示例、provider prompt consistency。
3. `test/minimal-ci`
   - 增加 tests 和 compile check。
4. `schema/run-configs-and-source-occurrences`
   - 扩展 schema，增加 migration。
5. `collection/batch-runner`
   - 新增 batch/resume/retry/rate-limit。
6. `enrichment/source-registry`
   - 提取 `domains.yaml`，实现 domain classification。
7. `analysis/basic-metrics`
   - 实现 cited/searched ratio、domain/category shares、Jaccard、diversity。
8. `dashboard/query-and-source-views`
   - 最小 dashboard。
9. `enrichment/legal-indicators`
   - license/paywall/robots/overlap。
10. `scheduler/weekly-tracker`
   - cron/GitHub Actions + weekly report。

---

## 11. 结论

这个项目的技术路线应该从“API wrapper demo”升级为五层系统：

1. **Data layer**：稳定 schema、raw response、run config、source occurrence。
2. **Collection layer**：多 provider、search-on/off、重试、并发、batch、resume。
3. **Enrichment layer**：URL 抓取、source 分类、licensing/paywall/robots、verbatim overlap。
4. **Analysis layer**：embedding、similarity、source diversity、concentration、weekly drift。
5. **Presentation layer**：dashboard、tracker、export、technical documentation。

最重要的调整是：**先做数据可靠性和 enrichment，再做 dashboard**。这样最终 dashboard 展示的不是简单的 answer/URL，而是能直接回应研究问题的 evidence：不同 agentic AI systems 如何选择、过滤、排序和呈现新闻来源；这些模式如何随 framing 和时间变化；以及它们如何关联到 media pluralism、copyright/licensing risk 和 potential market harm。
