from __future__ import annotations

import re

from src.enrichment.extract import extract_links, extract_meta_tags


AI_OPT_OUT_RE = re.compile(r"\bnoai\b|\bnoimageai\b|\bnoindexai\b|\bnoarchiveai\b", re.I)
TDM_RE = re.compile(r"tdm[-_ ]?reservation|tdmrep|text\s+and\s+data\s+mining|data\s+mining", re.I)


def _header_value(headers: dict[str, str] | None, name: str) -> str | None:
    if not headers:
        return None
    return headers.get(name.lower())


def detect_opt_out(
    html: str,
    headers: dict[str, str] | None = None,
    robots_data: dict | None = None,
) -> dict:
    meta_tags = extract_meta_tags(html) if html else {}
    links = extract_links(html) if html else []
    robots_data = robots_data or {}

    evidence: list[dict] = []
    meta_candidates = []
    for key in ("robots", "googlebot", "gptbot", "chatgpt-user", "claudebot", "perplexitybot"):
        for value in meta_tags.get(key, []):
            meta_candidates.append((key, value))
            if AI_OPT_OUT_RE.search(value) or TDM_RE.search(value):
                evidence.append({"type": "meta", "name": key, "content": value})

    x_robots = _header_value(headers, "x-robots-tag")
    if x_robots and (AI_OPT_OUT_RE.search(x_robots) or TDM_RE.search(x_robots)):
        evidence.append({"type": "header", "name": "x-robots-tag", "content": x_robots})

    link_header = _header_value(headers, "link")
    if link_header and TDM_RE.search(link_header):
        evidence.append({"type": "header", "name": "link", "content": link_header[:500]})

    for link in links:
        joined_rel = " ".join(link.get("rel") or [])
        href = link.get("href") or ""
        if TDM_RE.search(joined_rel) or TDM_RE.search(href):
            evidence.append({"type": "link", "rel": link.get("rel"), "href": href})

    if robots_data.get("ai_bot_blocked"):
        evidence.append({
            "type": "robots_txt",
            "robots_url": robots_data.get("robots_url"),
            "blocked_ai_agents": robots_data.get("blocked_ai_agents", []),
        })

    tdm_reservation = "unknown"
    if any(item["type"] in {"meta", "header", "link"} and TDM_RE.search(str(item)) for item in evidence):
        tdm_reservation = "reserved"
    elif any(AI_OPT_OUT_RE.search(str(item)) for item in evidence):
        tdm_reservation = "noai_marker"
    elif robots_data.get("ai_bot_blocked"):
        tdm_reservation = "robots_ai_block"
    elif html or robots_data.get("robots_fetch_status") in {"ok", "not_found"}:
        tdm_reservation = "no_signal"

    if evidence:
        opt_out_status = "opt_out_signal"
    elif html or robots_data.get("robots_fetch_status") in {"ok", "not_found"}:
        opt_out_status = "no_signal"
    else:
        opt_out_status = "unknown"

    return {
        "tdm_reservation": tdm_reservation,
        "opt_out_status": opt_out_status,
        "opt_out_evidence": evidence[:20],
        "robots_meta_values": meta_candidates,
    }
