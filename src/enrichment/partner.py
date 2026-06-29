from __future__ import annotations

import re
from typing import Any

from src.schema import extract_domain
from src.enrichment.source_policy import domain_policy, load_source_policies


PARTNER_RE = re.compile(
    r"content\s+partner(?:ship)?|partner\s+content|"
    r"in\s+partnership\s+with|commercial\s+partner|paid\s+partner",
    re.I,
)
SYNDICATION_RE = re.compile(
    r"syndicated\s+(?:from|by)|licensed\s+(?:from|by|to)|"
    r"provided\s+by\s+(?:reuters|associated\s+press|ap|pa\s+media|afp|press\s+association)|"
    r"copyright\s+(?:reuters|associated\s+press|pa\s+media|afp)",
    re.I,
)


def _evidence(pattern: re.Pattern, text: str, label: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for match in pattern.finditer(text):
        start = max(match.start() - 100, 0)
        end = min(match.end() + 180, len(text))
        items.append({
            "type": label,
            "match": match.group(0)[:140],
            "context": re.sub(r"\s+", " ", text[start:end]).strip()[:360],
        })
        if len(items) >= 5:
            break
    return items


def detect_partner_status(
    url: str,
    html: str = "",
    text: str = "",
    policies: dict[str, Any] | None = None,
) -> dict:
    policies = policies if policies is not None else load_source_policies()
    domain = extract_domain(url)
    policy = domain_policy(domain, policies)
    combined = f"{html}\n{text}"

    evidence: list[dict[str, Any]] = []
    if policy.get("partner_status"):
        evidence.append({
            "type": "registry",
            "domain": domain,
            "status": policy.get("partner_status"),
            "provider": policy.get("partner_provider"),
            "source": policy.get("source"),
            "reviewed_at": policy.get("reviewed_at"),
        })
        return {
            "partner_status": policy["partner_status"],
            "partner_provider": policy.get("partner_provider"),
            "partner_evidence": evidence,
        }

    partner_evidence = _evidence(PARTNER_RE, combined, "partner_phrase")
    syndication_evidence = _evidence(SYNDICATION_RE, combined, "syndication_or_license_phrase")
    evidence.extend(partner_evidence)
    evidence.extend(syndication_evidence)

    if partner_evidence:
        status = "partner_signal"
    elif syndication_evidence:
        status = "syndicated_or_licensed_signal"
    elif html or text:
        status = "no_signal"
    else:
        status = "unknown"

    return {
        "partner_status": status,
        "partner_provider": None,
        "partner_evidence": evidence,
    }
