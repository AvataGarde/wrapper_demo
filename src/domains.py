"""Domain registry loader and URL categorizer.

Usage:
    from src.domains import categorize, get_metadata, extract_domain

    categorize("https://www.theguardian.com/politics/...")
    # -> "mainstream-news-uk"

    get_metadata("https://www.theguardian.com/politics/...")
    # -> {"category": "mainstream-news-uk", "country": "GB",
    #     "outlet_type": "national"}

Static lookup only: no LLM call, no network access. Registry lives in
``domains.yaml`` at the project root and is hot-reloadable via
``reload_registry()``.

Used by analysis, metrics, and enrichment to produce source-actor/category
distributions without re-querying any LLM.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

_REGISTRY_PATH = Path(__file__).parent.parent / "domains.yaml"
_registry_cache: dict[str, Any] | None = None


def _load_registry() -> dict[str, Any]:
    global _registry_cache
    if _registry_cache is None:
        if not _REGISTRY_PATH.exists():
            # Fail soft: empty registry means everything is classified as other.
            _registry_cache = {
                "domains": {},
                "suffix_rules": [],
                "categories": {},
                "internal_sources": {},
            }
        else:
            with open(_REGISTRY_PATH, "r", encoding="utf-8") as handle:
                _registry_cache = yaml.safe_load(handle) or {}
    return _registry_cache


def _lookup_domain_entry(
    domain: str,
    entries: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    """Return exact or parent-domain registry entry."""
    if not domain:
        return None, None
    if domain in entries:
        meta = dict(entries[domain] or {})
        meta.setdefault("_matched_via", f"exact:{domain}")
        return domain, meta

    parts = domain.split(".")
    for i in range(1, len(parts) - 1):
        parent = ".".join(parts[i:])
        if parent in entries:
            meta = dict(entries[parent] or {})
            meta["_matched_via"] = f"parent:{parent}"
            return parent, meta

    return None, None


def extract_domain(url_or_domain: str) -> str:
    """Return bare domain (lowercase, no www, no scheme, no port, no path)."""
    if not url_or_domain:
        return ""
    value = url_or_domain.strip().lower()
    if "://" not in value and "/" not in value and ":" not in value:
        return value[4:] if value.startswith("www.") else value
    try:
        parsed = urlparse(value if "://" in value else f"https://{value}")
        netloc = parsed.netloc
        if not netloc and parsed.path:
            netloc = parsed.path.split("/")[0]
        if ":" in netloc:
            netloc = netloc.split(":")[0]
        if netloc.startswith("www."):
            netloc = netloc[4:]
        return netloc
    except Exception:
        return value


def get_metadata(url_or_domain: str) -> dict[str, Any]:
    """Look up metadata for a URL or bare domain.

    Match order:
        1. Internal source registry
        2. Exact/parent match against source registry
        3. Suffix rules (.gov.uk, wikipedia.org, etc.)
        4. Fallback to {"category": "other"}
    """
    registry = _load_registry()
    domain = extract_domain(url_or_domain)

    internal_match, internal_meta = _lookup_domain_entry(
        domain,
        registry.get("internal_sources", {}) or {},
    )
    if internal_match:
        return {
            **(internal_meta or {}),
            "category": "internal",
            "internal_source": True,
            "internal_domain": internal_match,
        }

    matched_domain, matched_meta = _lookup_domain_entry(
        domain,
        registry.get("domains", {}) or {},
    )
    if matched_domain:
        return matched_meta or {}

    for rule in registry.get("suffix_rules", []) or []:
        suffix = rule.get("suffix", "")
        if not suffix:
            continue
        bare = suffix.lstrip(".")
        if domain.endswith(suffix) or domain == bare:
            meta = {key: value for key, value in rule.items() if key != "suffix"}
            meta["_matched_via"] = f"suffix:{suffix}"
            return meta

    return {"category": "other"}


def categorize(url_or_domain: str) -> str:
    """Return just the category string for a URL or bare domain."""
    return get_metadata(url_or_domain).get("category", "other")


def is_internal_source(url_or_domain: str) -> bool:
    """Return True when a URL/domain is provider infrastructure, not a source."""
    return bool(get_metadata(url_or_domain).get("internal_source"))


def internal_source_reason(url_or_domain: str) -> str | None:
    """Return registry reason for an internal source, if available."""
    meta = get_metadata(url_or_domain)
    if not meta.get("internal_source"):
        return None
    return meta.get("reason")


def all_categories() -> dict[str, str]:
    """Return mapping of category name to description from the registry."""
    registry = _load_registry()
    return {
        name: (info or {}).get("description", "")
        for name, info in (registry.get("categories", {}) or {}).items()
    }


def list_unknown_domains(urls: list[str]) -> list[tuple[str, int]]:
    """Return frequent domains that fell through to category ``other``.

    Internal provider infrastructure is skipped because it is not a source actor
    and should not enter unknown-domain triage.
    """
    from collections import Counter

    unknown: Counter[str] = Counter()
    for url in urls:
        if not url or is_internal_source(url):
            continue
        meta = get_metadata(url)
        if meta.get("category") == "other" and not meta.get("_matched_via"):
            domain = extract_domain(url)
            if domain:
                unknown[domain] += 1
    return unknown.most_common()


def reload_registry() -> None:
    """Force reload from disk after editing ``domains.yaml``."""
    global _registry_cache
    _registry_cache = None


if __name__ == "__main__":
    test_urls = [
        "https://www.theguardian.com/politics/article",
        "https://lewisham.gov.uk/some/page",
        "https://en.wikipedia.org/wiki/Foo",
        "https://www.unknownsite-xyz.com/page",
        "bbc.co.uk",
        "gov.uk",
        "https://vertexaisearch.cloud.google.com/grounding-api-redirect/...",
    ]
    for url in test_urls:
        print(f"{url}\n  -> {get_metadata(url)}\n")
