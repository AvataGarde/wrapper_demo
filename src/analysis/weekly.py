from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone

from src.domains import extract_domain, is_internal_source
from src.schema import StandardResponse


def week_start(value: str | None = None) -> date:
    if value:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        dt = datetime.now(timezone.utc)
    return dt.date()


def weekly_domain_counts(responses: list[StandardResponse]) -> list[dict]:
    counts: dict[tuple[date, str, str, str, str], Counter] = defaultdict(Counter)
    ranks: dict[tuple[date, str, str, str, str], list[int]] = defaultdict(list)
    for response in responses:
        ws = week_start(response.timestamp)
        topic = response.prompt_id.rsplit("-", 1)[0]
        framing = response.framing or "unknown"
        for idx, source in enumerate(response.cited_sources, start=1):
            url = source.resolved_url or source.url
            if is_internal_source(url):
                continue
            domain = extract_domain(url)
            if not domain:
                continue
            key = (ws, topic, response.provider, framing, domain)
            counts[key]["appearances"] += 1
            ranks[key].append(idx)
    rows = []
    for key, counter in counts.items():
        ws, topic, provider, framing, domain = key
        rank_values = ranks[key]
        rows.append({
            "week_start": ws.isoformat(),
            "topic": topic,
            "provider": provider,
            "framing": framing,
            "domain": domain,
            "appearances": counter["appearances"],
            "avg_rank": sum(rank_values) / len(rank_values) if rank_values else None,
        })
    return rows
