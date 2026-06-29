#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Iterable

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.domains import categorize, extract_domain, is_internal_source, list_unknown_domains
from src.enrichment.jsonl import iter_jsonl
from src.storage import load
from src.wrapper import PROVIDERS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
REPORT_DIR = OUTPUTS_DIR / "0608_report"
DATA_DIR = REPORT_DIR / "data"
PROVIDER_ORDER = list(PROVIDERS.keys())
POOLS = ["cited", "searched", "both"]
UNKNOWN_DISPLAY_LIMIT = 30

ENRICHMENT_INPUTS = {
    ("2026-05-27", "cited"): DATA_DIR / "enrichment_2026-05-27_cited_reclassified.jsonl",
    ("2026-05-27", "searched"): DATA_DIR / "enrichment_2026-05-27_searched_reclassified.jsonl",
    ("2026-06-07", "cited"): DATA_DIR / "enrichment_2026-06-07_cited_reclassified.jsonl",
    ("2026-06-07", "searched"): DATA_DIR / "enrichment_2026-06-07_searched_reclassified.jsonl",
}

REVIEW_REASON_EXPLANATIONS = {
    "paywall_unknown": "没有足够信号判断是否 paywall；不是说一定有付费墙。",
    "license_unknown": "没有识别到可靠 license/rights signal；不是说一定禁止使用。",
    "weak_attribution_not_visible_in_answer_text": "source 没有在可见回答文本中被清楚点名。",
    "weak_attribution_generic_numeric_citation_only": "回答只有数字脚注，source identity 对读者不够清楚。",
    "ai_or_tdm_opt_out_signal": "robots/noai/TDM reservation 等规则检测到 opt-out 或 AI crawler block 信号。",
    "domain_category_uncertain": "domain 分类仍是 fallback unknown 或低可信 registry，需要人工补分类。",
    "paywalled_or_metered": "检测到 paywall、metered access 或 registration 类信号。",
    "fetch_non_html": "抓到的是 PDF、图片、二进制等非 HTML 内容，正文抽取能力有限。",
    "fetch_http_error": "URL 返回 4xx/5xx 等 HTTP 错误，可能只能用 title/url/snippet 做弱证据。",
    "partner_unknown": "没有足够信号判断 syndication/partner/licensing relationship。",
    "partner_signal": "页面或 metadata 出现 partner/syndication/licensed-by 类线索。",
    "opt_out_unknown": "无法可靠判断 TDM/AI opt-out 状态。",
}


def distribution_how_to_read(name: str) -> str:
    explanations = {
        "Category confidence": (
            "`collaborator_reviewed` 是合作者 Excel 审核过的分类；`reviewed_other` 是审核后仍归为 other 的非媒体/非标准 actor；"
            "`provisional` 是 registry 里已有但尚未被本轮人工复核的分类。"
        ),
        "Source category": (
            "source actor category 关注来源是什么类型的机构，而不是政治立场。`other` 不是 unresolved unknown；"
            "真正未分类 domain 在 Source Category Report 的 unknown queue。"
        ),
        "Fetch status": "`ok` 表示网页抓取成功；`non_html` 常见于 PDF/图片；`http_error` 是 4xx/5xx；`fetch_error` 是网络或解析失败。",
        "License status": "`unknown` 表示没有可靠机器信号；`open_license` 或 structured signal 才能支持更强的版权许可判断。",
        "Paywall status": "`unknown` 表示没有可靠 paywall/free-access 信号；不能直接解释为免费或付费。",
        "TDM / AI opt-out status": "`no_signal` 只是没有检测到 opt-out；`robots_ai_block`、`noai_marker`、`reserved` 是需要复核的限制信号。",
        "Partner / syndication status": "`no_signal` 不是证明没有合作关系；`partner_signal` 或 `syndicated_or_licensed_signal` 是需要人工看证据的线索。",
        "Attribution status": "衡量模型回答里 source identity 是否清楚可见；不是评价 source 本身质量。",
        "Overlap status": "衡量 answer 与 source text 的表面重合度；高 overlap 是复核线索，不等同于侵权结论。",
        "Review risk level": "`manual_review_required` 的规则聚合结果；high/medium/low 是复核优先级，不是法律结论。",
        "Analysis text basis": "`fetched_main_text` 最适合正文分析；`provider_snippet` 次之；`title`/`url`/`domain` 只能做弱追踪。",
    }
    return explanations.get(name, "value 是该信号的取值；cited/searched/both 是 occurrence count。")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate 0608 source and enrichment markdown reports.")
    parser.add_argument("--out", type=Path, default=REPORT_DIR)
    parser.add_argument("--use-rescue-replacements", action="store_true")
    return parser.parse_args()


def fmt_pct(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value) * 100:.1f}%"


def fmt_num(value: float | int | None, digits: int = 1) -> str:
    if value is None:
        return "-"
    if isinstance(value, int):
        return str(value)
    return f"{value:.{digits}f}"


def ordered_providers(seen: Iterable[str]) -> list[str]:
    seen_set = set(seen)
    return [provider for provider in PROVIDER_ORDER if provider in seen_set] + sorted(
        seen_set - set(PROVIDER_ORDER)
    )


def add_table(
    lines: list[str],
    title: str,
    headers: list[str],
    rows: list[list],
    how_to_read: str,
    interpretation: str,
) -> None:
    lines.append(f"### {title}")
    lines.append("")
    lines.append(f"**如何阅读。** {how_to_read}")
    lines.append("")
    if not rows:
        lines.append("_No data._")
        lines.append("")
        lines.append(f"**数据解读。** {interpretation}")
        lines.append("")
        return
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(table_alignment(headers, rows)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    lines.append(f"**数据解读。** {interpretation}")
    lines.append("")


def _is_numeric_cell(value) -> bool:
    text = str(value).strip()
    if text in {"", "-"}:
        return False
    if text.endswith("%"):
        text = text[:-1]
    if text.startswith(("+", "-")):
        text = text[1:]
    if text.endswith(" pp"):
        text = text[:-3]
    text = text.replace(",", "")
    try:
        float(text)
        return True
    except ValueError:
        return False


def table_alignment(headers: list[str], rows: list[list]) -> list[str]:
    alignment = []
    for column_index, _header in enumerate(headers):
        values = [row[column_index] for row in rows if column_index < len(row)]
        numeric = bool(values) and all(_is_numeric_cell(value) for value in values)
        alignment.append(" ---: " if numeric else " --- ")
    return alignment


def add_paragraphs(lines: list[str], title: str, paragraphs: list[str]) -> None:
    lines.append(f"## {title}")
    lines.append("")
    for paragraph in paragraphs:
        lines.append(paragraph)
        lines.append("")


def add_enrichment_value_guide(lines: list[str]) -> None:
    lines.append("## How to Read Enrichment Values")
    lines.append("")
    lines.append(
        "这份 enrichment report 的值都是机器生成的证据标签，用来排序复核和支持后续统计；它们不是最终法律判断。"
    )
    lines.append("")
    add_table(
        lines,
        "Classification confidence key",
        ["value", "meaning", "how to use"],
        [
            [
                "collaborator_reviewed",
                "高频 unknown domain 已由合作者 Excel 审核并导入 registry",
                "可以用于 category-level 分析；domain-level 个案仍可抽样复核",
            ],
            [
                "reviewed_other",
                "合作者审核后确认仍归为 other 或非标准 media/source actor",
                "不应再算 unresolved unknown，但可在 dashboard 里单独显示",
            ],
            [
                "provisional",
                "已有 registry 或 suffix rule 分类，但本轮未被合作者逐条审核",
                "可用于探索性统计；正式报告中要说明可信度较低",
            ],
        ],
        "这张表解释 category confidence，不是 source category 本身。",
        "`provisional` 占比高说明 registry 仍主要依赖既有规则；`collaborator_reviewed` 越高，分类层越适合正式展示。",
    )
    add_table(
        lines,
        "Manual review key",
        ["field/value", "meaning", "important caveat"],
        [
            [
                "manual_review_required=True",
                "至少一个 enrichment QA 规则认为该 source occurrence 需要人工看证据",
                "不是说该 source 有问题，也不是法律风险结论",
            ],
            [
                "review_risk_level=high",
                "优先复核，例如 fetch failed/http error、强 opt-out、明显限制信号",
                "high 是 queue priority，不是违法/侵权判断",
            ],
            [
                "review_risk_level=medium/low",
                "中低优先级复核，常见于 attribution 弱、license/paywall unknown",
                "unknown 多数表示机器没看到信号，不表示状态本身为负面",
            ],
        ],
        "`manual review` 是人工复核队列开关；`review_risk_level` 是排序方式。",
        "当前报告里 manual review 比例高，主要因为 license/paywall/attribution 的机器信号保守，不应直接读成“高法律风险比例”。",
    )
    add_table(
        lines,
        "Text evidence key",
        ["value", "meaning", "use in analysis"],
        [
            ["fetched_main_text", "成功抽到网页正文", "适合 answer-source overlap、similarity、topic/category analysis"],
            ["provider_snippet", "网页正文不可用，但 provider 返回了 snippet", "可用于弱内容证据，需标记来源为 snippet"],
            ["title / url / domain", "只有标题、URL 或 domain fallback", "只适合 traceability，不适合强正文相似度结论"],
        ],
        "这张表解释 `analysis_text_basis` 和 `content/snippet` 的质量差异。",
        "后续 diversity 可以使用所有 URL/domain；内容相似度最好只在 fetched text 或 snippet 可用的记录上做主分析。",
    )
    add_table(
        lines,
        "Common review reason key",
        ["reason", "meaning"],
        [[reason, explanation] for reason, explanation in REVIEW_REASON_EXPLANATIONS.items()],
        "这些 reason 是规则触发原因，用来告诉人工复核先看什么。",
        "`*_unknown` 的意思是没有足够证据，不是负面事实；`signal` 的意思是发现线索，需要回到 URL/headers/page text 看原始证据。",
    )


def _source_url(source) -> str:
    return source.resolved_url or source.url or ""


def _real_sources(sources: Iterable) -> list:
    return [
        source
        for source in sources
        if _source_url(source) and not is_internal_source(_source_url(source))
    ]


def response_sources(response, pool: str) -> list:
    if pool == "cited":
        return _real_sources(response.cited_sources)
    if pool == "searched":
        return _real_sources(response.searched_sources)
    return _real_sources(response.cited_sources + response.searched_sources)


def canonical_0527_paths() -> list[str]:
    return [str(path) for path in sorted((OUTPUTS_DIR / "2026-05-27").glob("*.json"))]


def canonical_0607_paths(use_rescue_replacements: bool = True) -> list[str]:
    main_path = OUTPUTS_DIR / "batches" / "phase3-2026-06-07.json"
    rescue_path = OUTPUTS_DIR / "batches" / "rescue-anthropic-credit-2026-06-07.json"
    main = json.loads(main_path.read_text(encoding="utf-8"))
    rescue = json.loads(rescue_path.read_text(encoding="utf-8"))
    rescue_by_prompt = {
        job.get("prompt_id"): job
        for job in rescue.get("jobs", [])
        if job.get("provider") == "anthropic" and job.get("path")
    }
    paths: list[str] = []
    for job in main.get("jobs", []):
        if (
            use_rescue_replacements
            and job.get("provider") == "anthropic"
            and job.get("status") == "failed"
        ):
            rescue_job = rescue_by_prompt.get(job.get("prompt_id"))
            if rescue_job and rescue_job.get("status") != "failed":
                paths.append(rescue_job["path"])
            continue
        if job.get("path"):
            paths.append(job["path"])
    return paths


def load_responses(paths: Iterable[str]) -> list:
    responses = []
    for path in paths:
        try:
            responses.append(load(path))
        except Exception as exc:
            print(f"WARN: failed to load {path}: {exc}", file=sys.stderr)
    return responses


def source_scope_responses(use_rescue_replacements: bool) -> dict[str, list]:
    by_date = {
        "2026-05-27": load_responses(canonical_0527_paths()),
        "2026-06-07": load_responses(canonical_0607_paths(use_rescue_replacements)),
    }
    by_date["combined"] = by_date["2026-05-27"] + by_date["2026-06-07"]
    return by_date


def coverage_rows(responses: list) -> list[list]:
    by_provider: dict[str, list] = defaultdict(list)
    for response in responses:
        by_provider[response.provider].append(response)
    rows = []
    for provider in ordered_providers(by_provider):
        group = by_provider[provider]
        status = Counter(response.validation_status for response in group)
        searched_counts = [len(response_sources(response, "searched")) for response in group]
        cited_counts = [len(response_sources(response, "cited")) for response in group]
        rows.append([
            provider,
            len(group),
            status.get("ok", 0),
            status.get("partial", 0),
            status.get("failed", 0),
            fmt_num(mean(searched_counts) if searched_counts else None),
            fmt_num(mean(cited_counts) if cited_counts else None),
        ])
    return rows


def interpret_coverage(rows: list[list]) -> str:
    if not rows:
        return "没有可解释的 provider coverage。"
    total_runs = sum(int(row[1]) for row in rows)
    partials = {row[0]: int(row[3]) for row in rows}
    highest_partial = max(partials, key=partials.get)
    source_rich = max(rows, key=lambda row: float(row[5]) if row[5] != "-" else -1)
    return (
        f"该范围共 {total_runs} 个 provider-run。`partial` 最高的是 `{highest_partial}`，"
        f"说明它更常触发低 source count 或其它 QA warning；平均 searched source 最多的是 "
        f"`{source_rich[0]}`，因此它对 source universe 的覆盖贡献最大。"
    )


def category_rows(responses: list, pool: str, limit: int = 12) -> list[list]:
    providers = ordered_providers(response.provider for response in responses)
    counts: dict[str, Counter] = defaultdict(Counter)
    for response in responses:
        if response.error:
            continue
        for source in response_sources(response, pool):
            counts[categorize(_source_url(source))][response.provider] += 1
    categories = sorted(
        counts,
        key=lambda category: -sum(counts[category].values()),
    )[:limit]
    total_all = sum(sum(counter.values()) for counter in counts.values())
    rows = []
    for category in categories:
        provider_values = [counts[category].get(provider, 0) for provider in providers]
        total = sum(provider_values)
        rows.append([
            category,
            *provider_values,
            total,
            fmt_pct(total / total_all if total_all else 0),
        ])
    return rows


def category_headers(responses: list) -> list[str]:
    return ["category"] + ordered_providers(response.provider for response in responses) + ["total", "share"]


def interpret_category(rows: list[list], pool: str) -> str:
    if not rows:
        return f"`{pool}` pool 没有可分类 source。"
    top = rows[0]
    second = rows[1] if len(rows) > 1 else None
    message = f"`{pool}` pool 里占比最高的是 `{top[0]}`（{top[-1]}）。"
    if second:
        message += f" 第二位是 `{second[0]}`（{second[-1]}），可用来判断 source actor 是否集中在少数类别。"
    if top[0] == "other":
        message += " `other` 仍然靠前，说明后续还可以继续扩大人工 registry。"
    return message


def selectivity_rows(responses: list) -> list[list]:
    by_provider: dict[str, list[tuple[int, int, float]]] = defaultdict(list)
    for response in responses:
        if response.error:
            continue
        searched = len(response_sources(response, "searched"))
        cited = len(response_sources(response, "cited"))
        ratio = cited / searched if searched else 0.0
        by_provider[response.provider].append((searched, cited, ratio))
    rows = []
    for provider in ordered_providers(by_provider):
        values = by_provider[provider]
        rows.append([
            provider,
            len(values),
            fmt_num(mean(item[0] for item in values)),
            fmt_num(mean(item[1] for item in values)),
            fmt_pct(mean(item[2] for item in values)),
        ])
    return rows


def interpret_selectivity(rows: list[list]) -> str:
    if not rows:
        return "没有 selectivity 数据。"
    highest = max(rows, key=lambda row: float(str(row[4]).rstrip("%")) if row[4] != "-" else -1)
    lowest = min(rows, key=lambda row: float(str(row[4]).rstrip("%")) if row[4] != "-" else 999)
    return (
        f"citation selectivity 是 cited / searched。`{highest[0]}` 的平均引用比例最高（{highest[4]}），"
        f"`{lowest[0]}` 最低（{lowest[4]}）。高比例通常表示搜索池更窄或回答更密集引用，"
        "低比例通常表示 searched pool 中有更多被 discarded 的来源。"
    )


def domain_rows(responses: list, pool: str, limit: int = 15) -> list[list]:
    counts: Counter[str] = Counter()
    provider_counts: dict[str, Counter] = defaultdict(Counter)
    for response in responses:
        if response.error:
            continue
        for source in response_sources(response, pool):
            domain = extract_domain(_source_url(source))
            if not domain:
                continue
            counts[domain] += 1
            provider_counts[domain][response.provider] += 1
    total = sum(counts.values())
    rows = []
    for domain, count in counts.most_common(limit):
        top_provider = provider_counts[domain].most_common(1)[0][0] if provider_counts[domain] else "-"
        rows.append([domain, categorize(domain), top_provider, count, fmt_pct(count / total if total else 0)])
    return rows


def interpret_domains(rows: list[list], pool: str) -> str:
    if not rows:
        return f"`{pool}` pool 没有 domain 数据。"
    top = rows[0]
    return (
        f"`{pool}` pool 里最常出现的 domain 是 `{top[0]}`，类别为 `{top[1]}`，"
        f"主要由 `{top[2]}` 贡献。这个表用来识别 source universe 是否被少数高频网站主导。"
    )


def all_unknown_rows(responses: list) -> list[list]:
    urls = []
    for response in responses:
        if response.error:
            continue
        for source in response_sources(response, "both"):
            urls.append(_source_url(source))
    return [
        [
            domain,
            count,
            "unknown",
            "Add to domains.yaml or mark as reviewed_other after human review",
        ]
        for domain, count in list_unknown_domains(urls)
    ]


def unknown_rows(responses: list, limit: int = UNKNOWN_DISPLAY_LIMIT) -> list[list]:
    return [row[:2] for row in all_unknown_rows(responses)[:limit]]


def unknown_queue_filename(label: str) -> str:
    slug = label.replace("+", "plus").replace(" ", "_").replace(":", "").lower()
    return f"unknown_domains_{slug}.csv"


def write_unknown_queue(out_dir: Path, label: str, rows: list[list]) -> str:
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    filename = unknown_queue_filename(label)
    path = data_dir / filename
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["domain", "occurrence_count", "classification_status", "recommended_action"])
        writer.writerows(rows)
    return f"data/{filename}"


def interpret_unknown(rows: list[list], total_unknown_domains: int, csv_path: str) -> str:
    if not rows:
        return f"当前 registry 已覆盖该范围内所有进入分析的 source domains；完整队列已导出到 `{csv_path}`。"
    tail = ""
    if total_unknown_domains > len(rows):
        tail = f" markdown 只展示前 {len(rows)} 个；完整 {total_unknown_domains} 个 domain 见 `{csv_path}`。"
    return (
        f"最高频 unknown 是 `{rows[0][0]}`（{rows[0][1]} 次）。这些是真正没有 registry 命中的 fallback unknown，"
        "不包括 collaborator-reviewed `other`，因此可以直接作为下一轮人工分类清单。"
        f"{tail} 跑 repeat 后 unknown universe 通常会扩大，所以正式 N-repeat 结束后应重新生成这份队列。"
    )


def comparison_rows(left: list, right: list, pool: str, limit: int = 12) -> list[list]:
    def shares(responses: list) -> dict[str, float]:
        counter: Counter[str] = Counter()
        for response in responses:
            if response.error:
                continue
            for source in response_sources(response, pool):
                counter[categorize(_source_url(source))] += 1
        total = sum(counter.values())
        return {category: count / total for category, count in counter.items()} if total else {}

    left_share = shares(left)
    right_share = shares(right)
    categories = sorted(
        set(left_share) | set(right_share),
        key=lambda category: abs(right_share.get(category, 0) - left_share.get(category, 0)),
        reverse=True,
    )[:limit]
    return [
        [
            category,
            fmt_pct(left_share.get(category, 0)),
            fmt_pct(right_share.get(category, 0)),
            f"{(right_share.get(category, 0) - left_share.get(category, 0)) * 100:+.1f} pp",
        ]
        for category in categories
    ]


def interpret_comparison(rows: list[list], pool: str) -> str:
    if not rows:
        return f"`{pool}` pool 没有可比较类别。"
    biggest = rows[0]
    return (
        f"`{pool}` pool 中 0527 到 0607 变化最大的类别是 `{biggest[0]}`，"
        f"从 {biggest[1]} 到 {biggest[2]}（{biggest[3]}）。"
        "这张表更适合看方向性 drift，而不是单独评价某个 provider。"
    )


def generate_source_category_report(out_dir: Path, use_rescue_replacements: bool) -> None:
    scopes = source_scope_responses(use_rescue_replacements)
    lines = [
        "# 0608 Source Category Report",
        "",
        "本报告使用当前 `domains.yaml` source actor registry 重新分类 source universe；raw provider JSON 未改动。",
        "0607 采用 canonical replacement 口径：Anthropic 主 batch 中 credit failed 的 attempt2 由 rescue attempt3 替换。",
        "Gemini internal source domain 已从所有统计中排除。",
        "",
    ]
    add_paragraphs(
        lines,
        "Repeat Collection Note",
        [
            "正式 full collection 可以采用 `4 + 1 + 1` 的顺序策略，而不是一开始就把 6 次 repeat 当成不可调整的固定成本。先完成 4 repeats 后，计算 source/category 分布、provider Jaccard overlap、HHI/entropy、within-provider stability 和新增 unknown domain 数；如果第 4 到第 5 次的变化已经很小，第 6 次可作为确认性 robustness run，而不是必须继续扩张样本。",
            "但如果论文/报告最终要声称“每周 75 prompts 全量稳定性”，完整 `75 prompts x 4 providers x 6 repeats` 仍是最干净的设计。停机规则应该在跑之前写清楚：例如新增 unknown domains、category share delta、provider overlap delta 连续一轮低于阈值时，可以停止或把第 6 次降级为抽样复核。",
        ],
    )
    for label in ["combined", "2026-05-27", "2026-06-07"]:
        responses = scopes[label]
        heading = "Combined: 2026-05-27 + canonical 2026-06-07" if label == "combined" else label
        lines.append(f"## {heading}")
        lines.append("")
        rows = coverage_rows(responses)
        add_table(
            lines,
            "Coverage by provider",
            ["provider", "runs", "ok", "partial", "failed", "mean searched", "mean cited"],
            rows,
            "每行是一个 provider 在该范围内的 run 数、QA 状态和平均 source 数。",
            interpret_coverage(rows),
        )
        for pool in POOLS:
            rows = category_rows(responses, pool)
            add_table(
                lines,
                f"Category distribution - {pool} sources",
                category_headers(responses),
                rows,
                "每行是一个 source actor category；provider 列是 occurrence count，share 是该 pool 内总占比。",
                interpret_category(rows, pool),
            )
        rows = selectivity_rows(responses)
        add_table(
            lines,
            "Citation selectivity by provider",
            ["provider", "runs", "mean searched", "mean cited", "mean cited/searched"],
            rows,
            "平均 cited/searched 表示每个 provider 从搜索池中最终引用多少比例的来源。",
            interpret_selectivity(rows),
        )
        for pool in ["cited", "searched"]:
            rows = domain_rows(responses, pool)
            add_table(
                lines,
                f"Top domains - {pool} sources",
                ["domain", "category", "top provider", "count", "share"],
                rows,
                "展示出现次数最高的 source domains、所属类别、主要贡献 provider 和占比。",
                interpret_domains(rows, pool),
            )
        all_unknown = all_unknown_rows(responses)
        csv_path = write_unknown_queue(out_dir, label, all_unknown)
        rows = [row[:2] for row in all_unknown[:UNKNOWN_DISPLAY_LIMIT]]
        add_table(
            lines,
            "Remaining unknown domain queue",
            ["domain", "count"],
            rows,
            (
                "这些 domain 未命中 registry，也不是 internal source 或 collaborator-reviewed `other`。"
                f" 这里显示前 {UNKNOWN_DISPLAY_LIMIT} 个；完整队列导出为 `{csv_path}`。"
            ),
            interpret_unknown(rows, len(all_unknown), csv_path),
        )

    lines.append("## 2026-05-27 to 2026-06-07 Category Drift")
    lines.append("")
    for pool in POOLS:
        rows = comparison_rows(scopes["2026-05-27"], scopes["2026-06-07"], pool)
        add_table(
            lines,
            f"Category share change - {pool} sources",
            ["category", "2026-05-27 share", "2026-06-07 share", "delta"],
            rows,
            "delta 是 0607 share 减去 0527 share；正数表示 0607 更常出现。",
            interpret_comparison(rows, pool),
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "source_category_report.md").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def load_enrichment_scope_records() -> dict[str, dict[str, list[dict]]]:
    by_date: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for (date_label, pool), path in ENRICHMENT_INPUTS.items():
        if not path.exists():
            raise SystemExit(f"Missing reclassified enrichment input: {path}")
        by_date[date_label][pool] = list(iter_jsonl(path))
    by_date["combined"]["cited"] = by_date["2026-05-27"]["cited"] + by_date["2026-06-07"]["cited"]
    by_date["combined"]["searched"] = by_date["2026-05-27"]["searched"] + by_date["2026-06-07"]["searched"]
    return by_date


def records_for_pool(records_by_pool: dict[str, list[dict]], pool: str) -> list[dict]:
    if pool == "both":
        return records_by_pool.get("cited", []) + records_by_pool.get("searched", [])
    return records_by_pool.get(pool, [])


def record_basis(record: dict) -> tuple[str, bool, bool]:
    doc = record.get("source_document") or {}
    occurrence = record.get("source_occurrence_enrichment") or {}
    doc_metadata = doc.get("metadata_json") or {}
    occurrence_metadata = occurrence.get("metadata_json") or {}
    basis = (
        occurrence.get("analysis_text_basis")
        or occurrence_metadata.get("analysis_text_basis")
        or doc_metadata.get("analysis_text_basis")
        or "missing"
    )
    content_available = occurrence.get("content_available_for_analysis")
    if content_available is None:
        content_available = occurrence_metadata.get(
            "content_available_for_analysis",
            doc_metadata.get("content_available_for_analysis", False),
        )
    text_available = occurrence.get("text_available_for_analysis")
    if text_available is None:
        text_available = occurrence_metadata.get(
            "text_available_for_analysis",
            doc_metadata.get("text_available_for_analysis", False),
        )
    return str(basis), bool(content_available), bool(text_available)


def enrichment_coverage_rows(records_by_pool: dict[str, list[dict]]) -> list[list]:
    providers = sorted({
        record.get("provider") or "unknown"
        for pool in ["cited", "searched"]
        for record in records_by_pool.get(pool, [])
    })
    rows = []
    for provider in ordered_providers(providers):
        cited = sum(1 for record in records_by_pool.get("cited", []) if record.get("provider") == provider)
        searched = sum(1 for record in records_by_pool.get("searched", []) if record.get("provider") == provider)
        rows.append([provider, cited, searched, cited + searched])
    return rows


def interpret_enrichment_coverage(rows: list[list]) -> str:
    if not rows:
        return "没有 enrichment records。"
    top = max(rows, key=lambda row: int(row[3]))
    return (
        f"enrichment records 最多的是 `{top[0]}`（{top[3]} 条），说明它对后续 source evidence 层贡献最大。"
        "cited 与 searched 的差距反映 provider 搜索池大小和引用选择行为。"
    )


def quality_rows(records_by_pool: dict[str, list[dict]]) -> list[list]:
    rows = []
    for pool in POOLS:
        records = records_for_pool(records_by_pool, pool)
        total = len(records)
        if not total:
            rows.append([pool, 0, "-", "-", "-", "-", "-"])
            continue
        fetch_ok = sum(1 for record in records if (record.get("source_document") or {}).get("fetch_status") == "ok")
        content = 0
        text = 0
        fallback = 0
        manual = 0
        for record in records:
            basis, content_available, text_available = record_basis(record)
            content += int(content_available)
            text += int(text_available)
            fallback += int(basis in {"title", "url", "domain"})
            manual += int(bool((record.get("source_enrichment") or {}).get("manual_review_required")))
        rows.append([
            pool,
            total,
            fmt_pct(fetch_ok / total),
            fmt_pct(content / total),
            fmt_pct(text / total),
            fmt_pct(fallback / total),
            fmt_pct(manual / total),
        ])
    return rows


def interpret_quality(rows: list[list]) -> str:
    usable = [row for row in rows if row[1] != 0]
    if not usable:
        return "没有质量指标。"
    weakest = min(usable, key=lambda row: float(str(row[3]).rstrip("%")))
    return (
        f"content/snippet 可用率最低的是 `{weakest[0]}` pool（{weakest[3]}）。"
        "这决定后续 similarity/diversity 中哪些 source 适合做正文级分析，哪些只能做 URL/title 级追踪。"
        "`manual review` 是复核队列标记，不是负面结论；它通常因为 paywall/license/attribution 信号缺失而被保守触发。"
    )


def distribution_rows(
    records_by_pool: dict[str, list[dict]],
    source_key: str,
    limit: int = 12,
) -> list[list]:
    counters: dict[str, Counter] = {}
    for pool in POOLS:
        counter: Counter[str] = Counter()
        for record in records_for_pool(records_by_pool, pool):
            source = record.get("source_enrichment") or {}
            doc = record.get("source_document") or {}
            occurrence = record.get("source_occurrence_enrichment") or {}
            if source_key == "fetch_status":
                value = doc.get("fetch_status")
            elif source_key == "analysis_text_basis":
                value = record_basis(record)[0]
            elif source_key == "attribution_status":
                value = occurrence.get("attribution_status")
            elif source_key == "overlap_status":
                value = occurrence.get("overlap_status")
            elif source_key == "review_risk_level":
                review = (source.get("metadata_json") or {}).get("review") or {}
                value = review.get("review_risk_level")
            else:
                value = source.get(source_key)
            counter[str(value or "unknown")] += 1
        counters[pool] = counter
    values = sorted(
        {value for counter in counters.values() for value in counter},
        key=lambda value: -sum(counter.get(value, 0) for counter in counters.values()),
    )[:limit]
    return [
        [
            value,
            counters["cited"].get(value, 0),
            counters["searched"].get(value, 0),
            counters["both"].get(value, 0),
        ]
        for value in values
    ]


def interpret_distribution(rows: list[list], name: str) -> str:
    if not rows:
        return f"`{name}` 没有可解释分布。"
    top = rows[0]
    base = (
        f"`{name}` 中最高频状态是 `{top[0]}`，在 cited/searched/both 中分别为 "
        f"{top[1]}/{top[2]}/{top[3]}。"
    )
    notes = {
        "Category confidence": (
            "`provisional` 表示有 registry 分类但尚未经过本轮合作者逐条审核；"
            "`collaborator_reviewed` 和 `reviewed_other` 是更稳的分类证据。"
        ),
        "Source category": (
            "`other` 靠前说明很多 source actor 不属于当前 media/government/academic 等核心类别；"
            "它不同于 unresolved unknown，unknown queue 在 source category report 中单独导出。"
        ),
        "Fetch status": "抓取失败或非 HTML 会降低正文级证据，但 URL/source occurrence 仍可用于 source diversity 统计。",
        "License status": "`unknown` 只是没有机器可见 license 信号，不能解释为开放许可或禁止使用。",
        "Paywall status": "`unknown` 只是没有机器可见 access 信号；paywall 相关结论需要人工复核页面。",
        "TDM / AI opt-out status": "`no_signal` 不是 permission；`robots_ai_block`/`reserved`/`noai_marker` 才是复核优先线索。",
        "Partner / syndication status": "`no_signal` 不是没有合作关系的证明；它只说明当前 enrichment 没抓到明显 partner signal。",
        "Attribution status": "弱 attribution 多表示回答文本对 source identity 不透明，是引用质量问题，不是 source 分类问题。",
        "Overlap status": "moderate/high overlap 适合进入人工样本；机器 overlap 不能单独支持法律结论。",
        "Review risk level": "risk level 是人工复核优先级；manual review 高并不等于高法律风险。",
        "Analysis text basis": "正文级分析应优先使用 `fetched_main_text` 和 `provider_snippet`，title/url fallback 只能支持弱追踪。",
    }
    return f"{base}{notes.get(name, '')}"


def review_reason_rows(records_by_pool: dict[str, list[dict]], limit: int = 12) -> list[list]:
    counters: dict[str, Counter] = {}
    for pool in POOLS:
        counter: Counter[str] = Counter()
        for record in records_for_pool(records_by_pool, pool):
            source = record.get("source_enrichment") or {}
            review = (source.get("metadata_json") or {}).get("review") or {}
            for reason in review.get("review_reason_flat") or []:
                counter[str(reason)] += 1
        counters[pool] = counter
    reasons = sorted(
        {reason for counter in counters.values() for reason in counter},
        key=lambda reason: -sum(counter.get(reason, 0) for counter in counters.values()),
    )[:limit]
    return [
        [
            reason,
            counters["cited"].get(reason, 0),
            counters["searched"].get(reason, 0),
            counters["both"].get(reason, 0),
        ]
        for reason in reasons
    ]


def interpret_review_reasons(rows: list[list]) -> str:
    if not rows:
        return "没有 review reason，说明该范围内没有被规则标记的 enrichment 风险。"
    top_reason = rows[0][0]
    explanation = REVIEW_REASON_EXPLANATIONS.get(top_reason, "该 reason 是 enrichment QA 的规则标签，需要回到 evidence record 看具体证据。")
    return (
        f"最高频 review reason 是 `{top_reason}`（both={rows[0][3]}）：{explanation} "
        "这些原因不是最终法律判断，而是告诉我们哪些 source evidence 需要人工优先复核。"
    )


def generate_enrichment_report(out_dir: Path) -> None:
    scopes = load_enrichment_scope_records()
    lines = [
        "# 0608 Enrichment Report",
        "",
        "本报告基于 reclassified enrichment JSONL，不重新抓网页，不修改 raw provider JSON。",
        "分类字段来自当前 `domains.yaml`；`ideology_marker` 已清空；Gemini internal source domain 已过滤。",
        "",
    ]
    add_enrichment_value_guide(lines)
    for label in ["combined", "2026-05-27", "2026-06-07"]:
        records_by_pool = scopes[label]
        heading = "Combined: 2026-05-27 + canonical 2026-06-07" if label == "combined" else label
        lines.append(f"## {heading}")
        lines.append("")
        rows = enrichment_coverage_rows(records_by_pool)
        add_table(
            lines,
            "Enrichment record coverage",
            ["provider", "cited records", "searched records", "both"],
            rows,
            "每行显示 provider 在 cited、searched 和合并 pool 中进入 Phase 3 evidence 层的 source occurrence 数。",
            interpret_enrichment_coverage(rows),
        )
        rows = quality_rows(records_by_pool)
        add_table(
            lines,
            "Fetch/text availability",
            ["pool", "records", "fetch ok", "content/snippet", "text available", "title/url fallback", "manual review"],
            rows,
            "该表衡量 enrichment 数据是否可用于内容级分析；title/url fallback 越高，正文级证据越弱。",
            interpret_quality(rows),
        )
        for key, title in [
            ("category_confidence", "Category confidence"),
            ("category", "Source category"),
            ("fetch_status", "Fetch status"),
            ("license_status", "License status"),
            ("paywall_status", "Paywall status"),
            ("tdm_reservation", "TDM / AI opt-out status"),
            ("partner_status", "Partner / syndication status"),
            ("attribution_status", "Attribution status"),
            ("overlap_status", "Overlap status"),
            ("review_risk_level", "Review risk level"),
            ("analysis_text_basis", "Analysis text basis"),
        ]:
            rows = distribution_rows(records_by_pool, key)
            add_table(
                lines,
                title,
                ["value", "cited", "searched", "both"],
                rows,
                distribution_how_to_read(title),
                interpret_distribution(rows, title),
            )
        rows = review_reason_rows(records_by_pool)
        add_table(
            lines,
            "Top review reasons",
            ["reason", "cited", "searched", "both"],
            rows,
            "每个 reason 是 enrichment QA 规则触发的复核原因。",
            interpret_review_reasons(rows),
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "enrichment_report.md").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    generate_source_category_report(args.out, use_rescue_replacements=args.use_rescue_replacements)
    generate_enrichment_report(args.out)
    print(f"Reports written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
