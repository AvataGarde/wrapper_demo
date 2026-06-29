from __future__ import annotations

import re
from typing import Any

from src.enrichment.extract import extract_json_ld, extract_links, extract_meta_tags


CC_RE = re.compile(
    r"creative\s+commons|creativecommons\.org|cc\s*[- ]?\s*by|cc\s*[- ]?\s*by\s*[- ]?\s*sa",
    re.I,
)
RIGHTS_RESERVED_RE = re.compile(
    r"all\s+rights\s+reserved|copyright\s+(?:\u00a9|\(c\))?|"
    r"no\s+part\s+of\s+this\s+(?:article|publication|site)|"
    r"may\s+not\s+be\s+(?:reproduced|republished|redistributed)",
    re.I,
)
RESTRICTED_RE = re.compile(
    r"not\s+(?:be\s+)?(?:copied|scraped|mined|reproduced|redistributed)|"
    r"prohibited\s+without\s+(?:prior\s+)?(?:written\s+)?permission|"
    r"commercial\s+use\s+is\s+prohibited",
    re.I,
)


def _first_license_url(html: str, meta_tags: dict[str, list[str]], links: list[dict]) -> str | None:
    for link in links:
        if "license" in (link.get("rel") or []) and link.get("href"):
            return link["href"]

    for key in ("license", "usageinfo", "dc.rights", "rights"):
        values = meta_tags.get(key)
        if values:
            return values[0]

    for block in extract_json_ld(html):
        value = block.get("license") or block.get("usageInfo")
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            candidate = value.get("url") or value.get("@id")
            if candidate:
                return str(candidate)
    return None


def _evidence(pattern: re.Pattern, text: str, label: str, limit: int = 4) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    for match in pattern.finditer(text):
        start = max(match.start() - 80, 0)
        end = min(match.end() + 160, len(text))
        evidence.append({
            "type": label,
            "match": match.group(0)[:160],
            "context": re.sub(r"\s+", " ", text[start:end]).strip()[:320],
        })
        if len(evidence) >= limit:
            break
    return evidence


def detect_license_signals(html: str, text: str = "") -> dict:
    combined = f"{html}\n{text}"
    meta_tags = extract_meta_tags(html) if html else {}
    links = extract_links(html) if html else []
    license_url = _first_license_url(html, meta_tags, links) if html else None

    cc_match = CC_RE.search(combined)
    restricted_evidence = _evidence(RESTRICTED_RE, combined, "restricted_terms")
    rights_evidence = _evidence(RIGHTS_RESERVED_RE, combined, "rights_reserved")
    cc_evidence = _evidence(CC_RE, combined, "creative_commons")

    terms_links = [
        link for link in links
        if re.search(r"terms|copyright|rights|permissions|licen[cs]e", link.get("text", ""), re.I)
        or re.search(r"terms|copyright|rights|permissions|licen[cs]e", link.get("href", ""), re.I)
    ][:10]

    license_type = None
    if cc_match:
        license_type = "creative_commons"
    elif license_url:
        license_type = "structured_license"

    if cc_match:
        license_status = "open_license"
    elif restricted_evidence:
        license_status = "restricted_terms_signal"
    elif license_url:
        license_status = "structured_license_signal"
    elif rights_evidence:
        license_status = "copyright_notice_no_open_license"
    else:
        license_status = "unknown"

    copyright_notice = None
    if rights_evidence:
        copyright_notice = rights_evidence[0]["context"]

    return {
        "copyright_notice": copyright_notice,
        "license_url": license_url,
        "license_type": license_type,
        "cc_license": bool(cc_match),
        "license_status": license_status,
        "license_evidence": {
            "creative_commons": cc_evidence,
            "restricted_terms": restricted_evidence,
            "rights_reserved": rights_evidence,
            "terms_links": terms_links,
        },
    }
