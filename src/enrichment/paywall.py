from __future__ import annotations

import re
from typing import Any

from src.enrichment.extract import extract_json_ld


PAYWALL_RE = re.compile(
    r"subscribe\s+to\s+(?:continue|read)|subscription\s+required|"
    r"subscriber[- ]only|premium\s+article|metered\s+paywall|"
    r"paywall|to\s+continue\s+reading",
    re.I,
)
REGISTRATION_RE = re.compile(
    r"register\s+to\s+(?:continue|read)|sign\s+in\s+to\s+(?:continue|read)|"
    r"create\s+an\s+account\s+to\s+(?:continue|read)",
    re.I,
)


def _json_ld_accessible(html: str) -> bool | None:
    for block in extract_json_ld(html):
        value = block.get("isAccessibleForFree")
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered == "true":
                return True
            if lowered == "false":
                return False
    return None


def _matches(pattern: re.Pattern, text: str, label: str) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    for match in pattern.finditer(text):
        start = max(match.start() - 80, 0)
        end = min(match.end() + 160, len(text))
        evidence.append({
            "type": label,
            "match": match.group(0)[:120],
            "context": re.sub(r"\s+", " ", text[start:end]).strip()[:300],
        })
        if len(evidence) >= 5:
            break
    return evidence


def detect_paywall(html: str, text: str = "") -> dict:
    combined = f"{html}\n{text}"
    combined_l = combined.lower()
    accessible = _json_ld_accessible(html) if html else None

    if accessible is None:
        if re.search(r'"isaccessibleforfree"\s*:\s*(true|"true")', combined_l):
            accessible = True
        elif re.search(r'"isaccessibleforfree"\s*:\s*(false|"false")', combined_l):
            accessible = False

    paywall_evidence = _matches(PAYWALL_RE, combined, "paywall")
    registration_evidence = _matches(REGISTRATION_RE, combined, "registration_wall")
    metered_marker = bool(re.search(r"\bmetered\b", combined_l))

    if accessible is False or paywall_evidence:
        status = "paywalled_or_metered"
    elif registration_evidence:
        status = "registration_required"
    elif accessible is True:
        status = "free_access_signal"
    else:
        status = "unknown"

    return {
        "is_accessible_for_free": accessible,
        "paywall_status": status,
        "subscription_marker": bool(paywall_evidence),
        "metered_marker": metered_marker,
        "paywall_evidence": {
            "paywall": paywall_evidence,
            "registration": registration_evidence,
            "schema_is_accessible_for_free": accessible,
        },
    }
