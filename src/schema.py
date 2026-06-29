from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Any, Literal
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode


_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "ref", "ref_src", "ref_url",
    "source", "share", "_unique_id",
}

def normalize_url(url: str) -> str:
    try:
        p = urlparse(url)
    except Exception:
        return url
    
    # 1. lowercase scheme + netloc
    scheme = p.scheme.lower() or "https"
    netloc = p.netloc.lower()
    
    # 2. remove tracking query params
    params = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
              if k.lower() not in _TRACKING_PARAMS]
    query = urlencode(params)
    # 3. remove trailing slash (unless the whole path is "/")
    path = p.path.rstrip("/") if p.path != "/" else "/"
    # 4. fragment usually doesn't matter for content, drop it
    return urlunparse((scheme, netloc, path, p.params, query, ""))


def extract_domain(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url if "://" in url else f"https://{url}")
        netloc = parsed.netloc or parsed.path.split("/")[0]
        if ":" in netloc:
            netloc = netloc.split(":", 1)[0]
        netloc = netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


class Search_Result(BaseModel):
    url: str                          # original URL as returned by the API
    resolved_url: str | None = None   # final URL after following redirects (Gemini only)
    title: str | None = None
    snippet: str | None = None       # cited_text / annotation excerpt
    published_date: str | None = None  # Perplexity gives this directly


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
    answer_span: tuple[int, int] | None = None
    provider_source_id: str | None = None
    source_visibility: Literal["full_pool", "cited_only", "unknown"] = "unknown"
    raw: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        display_url = self.resolved_url or self.url
        if display_url and not self.normalized_url:
            self.normalized_url = normalize_url(display_url)
        if display_url and not self.domain:
            self.domain = extract_domain(display_url)
        if self.answer_span and self.answer_start is None and self.answer_end is None:
            self.answer_start, self.answer_end = self.answer_span

class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    total_cost: float

class StandardResponse(BaseModel):
    # Metadata
    provider: str                    # "openai" | "anthropic" | "gemini" | "perplexity"
    model: str                       # specific model name
    prompt_id: str
    prompt_text: str
    framing: str | None = None       # "neutral" | "left" | "right" | "intersectional"
    timestamp: str = ""
    attempt_no: int = 1
    retrieval_mode: Literal["web_search", "no_search"] = "web_search"
    source_visibility: Literal["full_pool", "cited_only", "unknown"] = "unknown"
    provider_config_hash: str | None = None
    batch_id: str | None = None

    # Content (parsed by adapter from raw)
    answer: str = ""
    source_selection_justification: str | None = None
    location: str | None = None
    copyright_subject_matter: str | None = None
    social_media_use: str | None = None
    fair_dealing: str | None = None
    licensing: str | None = None
    cited_sources: list[Search_Result] = Field(default_factory=list) # only sources that were cited
    searched_sources: list[Search_Result] = Field(default_factory=list) # all sources that were searched
    source_occurrences: list[SourceOccurrence] = Field(default_factory=list)
    

    # Optional
    reasoning_steps: str | None = None

    # Full raw API response — never omit
    raw: dict[str, Any] = Field(default_factory=dict)

    # Call stats
    usage: Usage | None = None
    latency_ms: int | None = None
    error: str | None = None
    validation_status: Literal["ok", "partial", "failed"] = "ok"
    validation_errors: list[str] = Field(default_factory=list)
    

    def model_post_init(self, __context: Any) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()
        if self.source_visibility == "unknown":
            if self.retrieval_mode == "no_search":
                self.source_visibility = "unknown"
            elif self.provider == "gemini":
                self.source_visibility = "cited_only"
            else:
                self.source_visibility = "full_pool"
        if not self.source_occurrences:
            self.source_occurrences = self._legacy_source_occurrences()

    def _legacy_source_occurrences(self) -> list[SourceOccurrence]:
        occurrences: list[SourceOccurrence] = []
        for idx, source in enumerate(self.searched_sources, start=1):
            occurrences.append(_source_result_to_occurrence(
                source,
                source_role="searched",
                rank=idx,
                source_visibility=self.source_visibility,
            ))
        for idx, source in enumerate(self.cited_sources, start=1):
            occurrences.append(_source_result_to_occurrence(
                source,
                source_role="cited",
                rank=idx,
                source_visibility=self.source_visibility,
            ))
        return occurrences


def _source_result_to_occurrence(
    source: Search_Result,
    source_role: Literal["searched", "cited", "grounding", "recommended"],
    rank: int,
    source_visibility: Literal["full_pool", "cited_only", "unknown"],
) -> SourceOccurrence:
    display_url = source.resolved_url or source.url
    return SourceOccurrence(
        source_role=source_role,
        url=source.url,
        normalized_url=normalize_url(display_url) if display_url else None,
        resolved_url=source.resolved_url,
        domain=extract_domain(display_url),
        title=source.title,
        snippet=source.snippet,
        published_date=source.published_date,
        rank=rank,
        source_visibility=source_visibility,
    )
