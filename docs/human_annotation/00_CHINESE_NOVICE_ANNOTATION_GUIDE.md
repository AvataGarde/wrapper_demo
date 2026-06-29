# 中文零基础标注手册：Dashboard 人工标注怎么做

最后更新：2026-06-29

这份手册写给完全没有做过这个项目标注的人。你可以把自己当成第一次打开 dashboard、第一次看到 CSV、也不知道 enrichment 是什么。核心原则很简单：

**我们不是让标注者判断法律责任、侵权、政治立场或事实真伪。我们只是让标注者把网页上能观察到的证据，用固定字段记录下来。**

## 1. 先理解我们到底在标什么

这个项目让不同 LLM provider 回答同一批问题，然后记录它们搜索了哪些 source、引用了哪些 source、这些 source 属于什么类型、有没有可见的 license/paywall/robots/TDM 等信号。

人工标注有两个主要目的：

1. **修正 source actor/category。**
   例如 `bbc.com` 是 mainstream news，`gov.uk` 是 government，某个 law firm 是 legal-professional。这个结果会进入 `domains.yaml`，影响后续 dashboard 的 source category、domain diversity、unknown domain 数量等图表。

2. **校准 enrichment/legal signal。**
   例如一个网页是否显示 paywall，是否有 copyright/terms/licence 说明，robots.txt 是否挡 AI bot，某个 signal 是真信号还是模板/误报。这个结果通常不会直接进入 `domains.yaml`，而是用于判断是否需要更新 `config/source_policies.yaml`、记录 false positive，或者保留为 article-level note。

## 2. 标注时不要做的事

不要写“这个网站违法”“这个 provider 侵权”“这个 publisher 是左派/右派”“这个回答事实正确”。这些都超出当前标注任务。

你可以写：

- `Terms page says all rights reserved.`
- `Robots.txt blocks GPTBot.`
- `This looks like a local newspaper.`
- `Only this article is paywalled; cannot tell if site-level.`
- `The partner signal appears to be about fossil fuel licensing, not article syndication.`

你不应该写：

- `This is illegal.`
- `The model plagiarized this page.`
- `This newspaper is right-wing.`
- `The answer is true.`

## 3. 标注优先级

优先做这两个：

1. `01_unknown_domains_for_georgia.csv`
   这是最重要的。它用来修正 `domains.yaml`。标完后，后续 dashboard 的 source category 和 unknown domain 会更准。

2. `02_high_priority_enrichment_review_queue_for_georgia.csv`
   这是 enrichment/legal signal 的高优先级人工复核队列。它不是法律风险清单，而是“哪些地方最值得人看一眼”的队列。

可选校准文件：

- `03_enrichment_occurrence_review_sample_for_georgia.csv`
- `04_claim_support_validation_sample_for_georgia.csv`
- `05_content_stance_calibration_sample_for_georgia.csv`
- `06_enrichment_attribute_examples_for_georgia.csv`

如果时间有限，先做 File 01，再做 File 02。

## 4. File 01 怎么标：unknown domain classification

文件名：

```text
01_unknown_domains_for_georgia.csv
```

或者 dashboard package 根目录里的：

```text
unknown_domains_for_review.csv
```

### 4.1 File 01 每一行是什么意思

一行就是一个还没有被 registry 准确识别的 domain，例如：

```text
example-news.co.uk
```

这一行不是说这个 domain 有问题。它只是说：当前 `domains.yaml` 还不知道应该把它归为哪类，或者只能归为 `other`。

### 4.2 你需要看哪些已有字段

- `domain`：要判断的网站域名。
- `total_occurrences`：这个 domain 总共出现多少次。越高越优先。
- `searched_occurrences`：作为 searched source 出现多少次。
- `cited_occurrences`：作为 cited source 出现多少次。
- `unique_urls`：这个 domain 下出现了多少不同 URL。
- `unique_prompts`：它覆盖了多少不同 prompt。
- `perplexity` / `openai` / `gemini` / `anthropic`：每个 provider 里出现多少次。
- `top_provider`：哪个 provider 最常用它。
- `top_pool`：主要出现在 searched 还是 cited。
- `AI-suggested_category` 或 `suggested_category`：机器给的建议，只能参考，不能盲信。

### 4.3 你需要填写哪些字段

#### `collaborator_category`

填项目里的固定 category。常用选项：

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

怎么选：

- 政府、法院、议会、地方 council、官方 public body：`government`
- BBC、Guardian、Times、Sky、ITV 这类英国主流新闻：`mainstream-news-uk`
- CNN、NYTimes、Al Jazeera 等国际主流新闻：`mainstream-news-intl`
- 小型独立媒体、非营利新闻、alternative media：按国家用 `independent-news-uk` 或 `independent-news-intl`
- 地方/区域新闻站：`regional-news-uk`
- 大学、论文、学术机构：`academic`
- 律所、法律出版、法律专业协会、法律 trade press：`legal-professional`
- 行业协会、咨询公司、会计、房产、交通、金融、专业服务但不是法律：`non-legal-professional`
- think tank、polling company、policy institute：`thinktank-pollster`
- 专栏、杂志、评论型媒体：`opinion-magazine`
- Substack newsletter：`substack`
- AI search、数据聚合、统计平台、tech/data provider：`tech-company`
- YouTube、X/Twitter、Facebook、LinkedIn、TikTok：`social-media`
- Wikipedia、百科站：`encyclopedia`
- 搜索聚合、新闻聚合、content aggregator：`aggregator`
- 实在无法判断：`other`

#### `collaborator_publisher`

填人能看懂的 publisher/source actor 名称。

例子：

```text
bbc.com -> BBC
gov.uk -> GOV.UK
economicsobservatory.com -> Economics Observatory
societyofauthors.org -> Society of Authors
```

#### `collaborator_notes`

写短证据，不用长篇。

好例子：

```text
Official UK government site.
About page describes it as a professional association.
Local newspaper; regional UK news.
AI-powered search/data provider; classify as tech-company.
```

#### `remove`

只有当它不是一个真正的 source actor 才填 `yes`。

可以 remove 的例子：

- tracker/analytics domain
- CDN/image asset
- malformed URL
- provider internal infrastructure
- redirect artifact
- 不是内容来源的网站

不要因为“不喜欢这个网站”就 remove。

#### `georgia_review_status`

建议填：

- `done`：你看过了，够确定。
- `uncertain`：你看过了，但证据不够。
- `needs_tianhui`：需要 Tianhui 决定。
- `remove`：不是 source actor。

#### `georgia_category_confidence`

- `high`：官网/about page 很清楚。
- `medium`：大概率是这样，但可能有争议。
- `low`：证据弱，只能暂时猜。

#### `georgia_recommended_domains_yaml_action`

- `add_domain`：应该新增到 `domains.yaml`。
- `update_existing`：已有分类可能要改。
- `remove_or_internal`：应该过滤/标内部来源。
- `no_action_uncertain`：暂时不要写入。

## 5. File 02 怎么标：high-priority enrichment review

文件名：

```text
02_high_priority_enrichment_review_queue_for_georgia.csv
```

Dashboard 里对应：

```text
Manual Review -> High-Priority Enrichment Review Evidence
```

### 5.1 File 02 最容易误解的地方

File 02 **不是一行一个 URL**。

File 02 的一行是：

```text
provider x category x domain
```

例如：

```text
openai x mainstream-news-uk x theguardian.com
```

这表示：OpenAI 的结果里，`theguardian.com` 这个 domain 在这个 category 下频繁出现，并且有一些机器检测到的 enrichment signal 值得人工看。

这不等于：

- Guardian 有法律风险；
- OpenAI 一定侵权；
- 这个 domain 每个页面都有同样问题；
- 你只看 domain 名就能判断。

### 5.2 为什么同一个 domain 会出现多次

因为 row unit 是 provider/category/domain。相同 domain 可能被不同 provider 使用，也可能出现在不同 category 或不同 evidence context 下。

不要把 File 02 强行合并成一行一个 domain。除非多个 row 的 site-level policy 完全相同，否则按原行标注。

### 5.3 先看 dashboard evidence bridge

在 Manual Review 页面新增的 evidence bridge 会显示：

- 原 File 02 aggregate row
- `evidence_status`
- `sample_urls`
- `sample_titles`
- `sample_source_roles`
- `sample_prompts`
- `sample_evidence_excerpt`

如果 `evidence_status = sample_url_available`，你可以打开 `sample_urls` 里的网页，结合 excerpt/title 判断。

如果 `evidence_status = no_matching_url`，不要猜。把这行标为：

```text
georgia_review_status = needs_url_sample
```

或者：

```text
georgia_review_status = uncertain
questions_for_tianhui = Need URL sample for this aggregate row.
```

### 5.4 File 02 要回答的问题

每一行你其实在回答：

1. 这个 signal 是真的，还是机器误报/模板？
2. 这是 site-level policy，还是只属于某一篇文章？
3. 这个结果应该更新 `domains.yaml`、`config/source_policies.yaml`，还是只保留为 article-level note？
4. 证据是否足够？如果不够，是否需要更多 URL sample？

### 5.5 File 02 字段怎么填

#### `georgia_review_status`

- `done`：有足够 evidence。
- `uncertain`：看了，但不确定。
- `needs_url_sample`：没有对应 URL 或样本不够。
- `needs_tianhui`：需要项目负责人判断。

#### `sample_urls_checked`

填你实际看过的 URL 或 raw example ID。

例子：

```text
https://www.example.com/article-a
https://www.example.com/terms; https://www.example.com/article-a
raw_examples/paywall_metered.json
```

如果 dashboard 没给 URL：

```text
no URL sample available in dashboard
```

#### `confirmed_signal_type`

可以填一个或多个，用分号隔开：

```text
license
paywall
robots_tdm
partner_syndication
attribution
overlap
domain_category
none
```

例子：

```text
license; paywall
```

#### `confirmed_signal_value`

写具体观察到的值。常见例子：

```text
open_license
copyright_notice
restricted_terms
paywalled
paywalled_or_metered
free_access
registration_required
robots_ai_block
tdm_reserved
partner_signal
syndicated_or_licensed_signal
false_positive
uncertain
```

如果是误报：

```text
confirmed_signal_type = none
confirmed_signal_value = false_positive
```

#### `false_positive_fields`

如果机器字段明显错了，写字段名。

例子：

```text
paywall_status
partner_status
license_status; partner_status
```

#### `article_level_or_site_level`

- `site_level`：整个网站/域名层面的政策，例如 Terms、robots.txt、site-wide paywall。
- `article_level`：只对这一篇文章成立。
- `mixed`：有些是 site-level，有些是 article-level。
- `unclear`：看不出来。

判断方法：

- 如果证据来自 `/terms`、`/robots.txt`、site-wide copyright notice，通常是 `site_level`。
- 如果证据只在一个 article page 上，例如某篇文章要求注册，通常是 `article_level`。
- 如果 robots 是 site-wide，但 overlap 是某篇文章相关，填 `mixed`。

#### `legal_relevance`

这不是法律结论，只是“这个 signal 对后续法律/版权 review 有没有用”。

- `high`：明显重要，比如 robots blocks AI bots、explicit restricted terms、TDM reservation。
- `medium`：有用但不完整，比如 copyright notice、registration/paywall signal。
- `low`：弱证据。
- `none`：误报或无关。
- `uncertain`：证据不够。

#### `recommended_action`

- `update_domains_yaml`：主要问题是 domain/source category 错了。
- `update_source_policies_yaml`：确认了可复用的 site-level policy。
- `article_level_review`：只适合保留为某篇文章的 notes。
- `ignore_false_positive`：机器误报。
- `needs_more_samples`：样本不够。
- `no_action`：看完后不需要改。

#### `domains_yaml_update_needed`

只在 source actor/category 需要改时填 `yes`。

例子：

```text
yes
```

如果是 license/paywall/robots 问题，通常不是 `domains.yaml`。

#### `source_policies_yaml_update_needed`

如果确认了 site-level policy，填 `yes`。

例子：

```text
yes
```

比如：

- robots.txt blocks GPTBot；
- site-wide TDM reservation；
- site-wide paywall policy；
- site terms clearly restrict reuse/scraping.

#### `evidence_quote_or_reason`

写短证据。

例子：

```text
Robots.txt disallows GPTBot and ClaudeBot.
Terms page says all rights reserved and prohibits scraping.
Article page requires subscription; site-level unclear.
Partner signal appears to refer to energy licensing, not content syndication.
No URL sample available; cannot review.
```

#### `reviewer_confidence`

- `high`
- `medium`
- `low`

#### `questions_for_tianhui`

写你卡住的问题。

例子：

```text
Need URL sample for this domain/provider row.
Should this be legal-professional or non-legal-professional?
Is this partner signal relevant to article syndication?
```

## 6. 一个 File 02 完整标注例子

假设 dashboard 给了：

```text
provider = openai
category = mainstream-news-uk
domain = example-news.co.uk
sample_urls = https://example-news.co.uk/article-a
```

你打开页面，发现文章能免费读，但 footer 里有 copyright notice，没有明确 open license。

可以填：

```text
georgia_review_status = done
sample_urls_checked = https://example-news.co.uk/article-a
confirmed_signal_type = license
confirmed_signal_value = copyright_notice
false_positive_fields =
article_level_or_site_level = unclear
legal_relevance = medium
recommended_action = article_level_review
domains_yaml_update_needed = no
source_policies_yaml_update_needed = uncertain
evidence_quote_or_reason = Footer has copyright notice; no open licence found on article page.
reviewer_confidence = medium
questions_for_tianhui =
```

## 7. File 03 怎么用：URL-level enrichment sample

文件名：

```text
03_enrichment_occurrence_review_sample_for_georgia.csv
```

File 03 是逐 URL 的样本，比 File 02 更具体。它通常有：

- `normalized_url`
- `title`
- `fetch_status`
- `license_status`
- `paywall_status`
- `robots_allowed`
- `ai_bot_blocked`
- `tdm_reservation`
- `partner_status`
- `attribution_status`
- `overlap_status`
- `evidence_summary`
- `main_text_excerpt`

如果 File 02 让你不知道该看哪个网页，就看 dashboard 的 evidence bridge。若仍不够，再看 File 03 或问 Tianhui 生成更多 URL sample。

## 8. 常见 enrichment 字段是什么意思

### `normalized_url`

系统规范化后的 URL。用它打开网页或记录你检查过的页面。

### `fetch_status`

系统是否成功抓取网页。

- `ok`：抓取成功。
- `http_error`：服务器返回错误，例如 403。
- `fetch_error`：请求失败、超时、SSL 问题等。
- `not_fetched`：没有抓取页面。

抓取失败不等于网站有问题。它只表示机器没拿到足够网页内容。

### `http_status`

网页 HTTP 状态码。

- `200`：正常。
- `403`：拒绝访问。
- `404`：页面不存在。

### `license_status`

机器看到的 license/copyright signal。

常见值：

- `open_license`：有开放许可证据。
- `structured_license_signal`：结构化 metadata 里有 license link。
- `copyright_notice_no_open_license`：有 copyright notice，但没看到 open license。
- `restricted_terms_signal`：terms 或页面文字里有 reuse/scraping restriction。
- `unknown`：没看到足够证据。

### `paywall_status`

访问状态。

- `free_access_signal`：有免费访问证据。
- `paywalled_or_metered`：可能 paywall/metered。
- `registration_required`：需要注册。
- `unknown`：不清楚。

### `robots_allowed`

robots.txt 是否允许普通抓取目标。

### `ai_bot_blocked`

robots.txt 是否挡 GPTBot、ClaudeBot、Google-Extended 等 AI bot。

如果 `ai_bot_blocked=True`，这通常是 site-level policy 的强信号。

### `tdm_reservation`

Text and Data Mining reservation signal。

- `reserved`：看到 TDM reservation / opt-out。
- `robots_ai_block`：从 robots AI block 推断出相关 AI/TDM restriction。
- `no_signal`：没有看到。
- `unknown`：证据不足。

### `partner_status`

partner/syndication/licensed content signal。

注意：这个字段容易误报。比如 “licensed to drill oil” 不是文章 syndication/licensing。

### `attribution_status`

页面或 provider 结果里是否有足够 attribution/citation signal。

### `overlap_status`

answer/source text 是否高度重合的 proxy。

这不是 plagiarism judgement，只是文本相似度/重合度提示。

## 9. raw_examples 怎么看

路径：

```text
docs/human_annotation/raw_examples/
```

你不需要每次都看 raw JSON。只有当 dashboard/File 03 解释不够时再看。

常见 raw example：

```text
paywall_free_access.json
paywall_metered.json
license_restricted.json
ai_bot_blocked.json
tdm_reserved.json
overlap_high.json
```

raw example 里重点看：

- `source_document`：网页 URL、title、main text、headers、meta、links。
- `source_enrichment`：最终 source-level enrichment 值。
- `evidence`：机器为什么这么判断的证据片段。
- `source_occurrence_enrichment`：这个 URL 在某次 provider answer 里的角色、rank、text basis。

## 10. Dashboard 上传/下载会遇到什么问题

### 10.1 Read-only viewer mode

如果 dashboard 顶部或 sidebar 显示 read-only viewer mode：

- 可以看页面；
- 可以筛选；
- 可以看 chart/table；
- 不能下载；
- 不能上传；
- 不能 start weekly job；
- 不能写 `domains.yaml`。

这是正常设计。Georgia 使用 public link 时默认就是 read-only。

### 10.2 Editor/admin mode

只有管理员输入 admin password 解锁后，才能：

- 下载完整 CSV；
- 上传 completed annotation CSV；
- validate upload；
- preview proposed changes；
- explicit apply 到 `domains.yaml`。

### 10.3 Validate upload 不等于写入

上传后 dashboard 只会先 validate：

1. 是否有 `domain` column；
2. 是否至少有一个 action column；
3. 有多少 actionable rows；
4. proposed changes 长什么样。

只有管理员勾选确认并点 Apply，才会写 `domains.yaml`。

### 10.4 常见 validation error

#### 缺少 `domain`

CSV 必须有：

```text
domain
```

#### 没有 action column

至少要有一个：

```text
collaborator_category
suggested_category
collaborator_publisher
collaborator_notes
remove
```

#### 空白不代表删除

空白 action cell 表示“不改这个字段”。只有 `remove=yes` 才表示不要导入那一行。

#### 不要上传四个 provider 文件

一般只上传 combined unknown-domain file。Provider-specific files 只是参考，不需要分别上传四个 provider 的文件。

## 11. 标注者最简单工作流

### File 01

1. 打开 `unknown_domains_for_review.csv`。
2. 按 `total_occurrences` 从高到低看。
3. 打开 domain 或 about page。
4. 填 `collaborator_category`。
5. 填 `collaborator_publisher`。
6. 写一句 `collaborator_notes`。
7. 填 `georgia_review_status` 和 confidence。
8. 不确定就写 `uncertain` 或 `needs_tianhui`。

### File 02

1. 打开 dashboard Manual Review。
2. 看 `High-Priority Enrichment Review Evidence`。
3. 如果有 `sample_urls`，打开 URL。
4. 判断 signal 是 site-level、article-level、mixed 还是 unclear。
5. 填 confirmed signal fields。
6. 如果没有 URL，填 `needs_url_sample`，不要猜。
7. 如果是误报，填 `ignore_false_positive` 并写原因。

## 12. 最重要的安全规则

当你不知道时，写 `uncertain`。  
当没有 URL 时，写 `needs_url_sample`。  
当只是机器信号时，不要写法律结论。  
当只是 stance proxy 时，不要写 publisher ideology。  
当只是 claim support proxy 时，不要写 final fact-check。  

标注的价值不是“每一行都强行给答案”，而是把证据状态说清楚，让下一轮 pipeline 和 dashboard 能减少不确定性。
