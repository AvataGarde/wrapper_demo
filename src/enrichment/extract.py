from __future__ import annotations

import html
import json
import re
from hashlib import sha256
from typing import Any

from bs4 import BeautifulSoup


def soup_for(document: str) -> BeautifulSoup:
    return BeautifulSoup(document or "", "html.parser")


def _first(values: list[str | None]) -> str | None:
    for value in values:
        if value:
            return html.unescape(str(value).strip())
    return None


def _meta_content(soup: BeautifulSoup, *names: str) -> str | None:
    wanted = {name.lower() for name in names}
    for tag in soup.find_all("meta"):
        key = (tag.get("property") or tag.get("name") or tag.get("itemprop") or "").lower()
        if key in wanted and tag.get("content"):
            return str(tag.get("content")).strip()
    return None


def extract_meta_tags(document: str) -> dict[str, list[str]]:
    soup = soup_for(document)
    tags: dict[str, list[str]] = {}
    for tag in soup.find_all("meta"):
        key = tag.get("property") or tag.get("name") or tag.get("itemprop")
        content = tag.get("content")
        if not key or content is None:
            continue
        tags.setdefault(str(key).lower(), []).append(str(content).strip())
    return tags


def extract_links(document: str) -> list[dict[str, Any]]:
    soup = soup_for(document)
    links: list[dict[str, Any]] = []
    for tag in soup.find_all("a"):
        href = tag.get("href")
        if not href:
            continue
        links.append({
            "href": str(href).strip(),
            "rel": [str(x).lower() for x in (tag.get("rel") or [])],
            "text": tag.get_text(" ", strip=True)[:240],
        })
    for tag in soup.find_all("link"):
        href = tag.get("href")
        if not href:
            continue
        links.append({
            "href": str(href).strip(),
            "rel": [str(x).lower() for x in (tag.get("rel") or [])],
            "text": "",
        })
    return links


def extract_json_ld(document: str) -> list[dict[str, Any]]:
    soup = soup_for(document)
    blocks: list[dict[str, Any]] = []
    for tag in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        raw = tag.string or tag.get_text()
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            if isinstance(parsed.get("@graph"), list):
                blocks.extend(item for item in parsed["@graph"] if isinstance(item, dict))
            blocks.append(parsed)
        elif isinstance(parsed, list):
            blocks.extend(item for item in parsed if isinstance(item, dict))
    return blocks[:25]


def _json_ld_value(blocks: list[dict[str, Any]], *keys: str) -> str | bool | None:
    for block in blocks:
        for key in keys:
            value = block.get(key)
            if value is not None:
                if isinstance(value, (str, bool)):
                    return value
                if isinstance(value, dict):
                    return value.get("@id") or value.get("url") or value.get("name")
    return None


def extract_title(document: str) -> str | None:
    soup = soup_for(document)
    title_tag = soup.find("title")
    return _first([
        _meta_content(soup, "og:title", "twitter:title", "headline"),
        title_tag.get_text(" ", strip=True) if title_tag else None,
    ])


def extract_published_date(document: str) -> str | None:
    soup = soup_for(document)
    time_tag = soup.find("time", attrs={"datetime": True})
    blocks = extract_json_ld(document)
    value = _first([
        _meta_content(
            soup,
            "article:published_time",
            "date",
            "datepublished",
            "dc.date",
            "dc.date.issued",
            "pubdate",
            "publishdate",
        ),
        str(_json_ld_value(blocks, "datePublished", "dateCreated") or ""),
        str(time_tag.get("datetime")) if time_tag else None,
    ])
    return value[:10] if value else None


def extract_canonical_url(document: str) -> str | None:
    soup = soup_for(document)
    canonical = soup.find("link", rel=lambda rel: rel and "canonical" in rel)
    return _first([
        str(canonical.get("href")) if canonical and canonical.get("href") else None,
        _meta_content(soup, "og:url"),
    ])


def extract_main_text(document: str, max_chars: int = 100_000) -> str:
    soup = soup_for(document)
    for tag in soup(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()

    candidate = soup.find("article") or soup.find("main") or soup.body or soup
    chunks: list[str] = []
    for tag in candidate.find_all(["h1", "h2", "h3", "p", "li", "blockquote"], recursive=True):
        text = tag.get_text(" ", strip=True)
        if text:
            chunks.append(text)

    if not chunks:
        chunks = [candidate.get_text(" ", strip=True)]
    text = html.unescape(" ".join(chunks))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def metadata(document: str) -> dict:
    main_text = extract_main_text(document)
    json_ld = extract_json_ld(document)
    meta_tags = extract_meta_tags(document)
    links = extract_links(document)
    return {
        "title": extract_title(document),
        "published_date": extract_published_date(document),
        "canonical_url": extract_canonical_url(document),
        "main_text": main_text,
        "content_hash": sha256(main_text.encode("utf-8")).hexdigest() if main_text else None,
        "meta_tags": meta_tags,
        "json_ld": json_ld,
        "links": links,
        "json_ld_types": sorted({
            str(item.get("@type"))
            for item in json_ld
            if item.get("@type")
        }),
    }
