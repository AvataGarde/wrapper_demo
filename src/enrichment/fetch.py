from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from src.schema import normalize_url
from src.storage import OUTPUTS_DIR

CACHE_DIR = OUTPUTS_DIR / "enrichment_cache"

FETCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}


@dataclass
class FetchResult:
    url: str
    normalized_url: str
    resolved_url: str | None
    fetched_at: str
    fetch_status: str
    http_status: int | None
    content_type: str | None
    html: str
    error: str | None = None
    response_headers: dict[str, str] | None = None


def _cache_path(normalized_url: str) -> Path:
    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.json"


def fetch_url(url: str, timeout: int = 15, use_cache: bool = True) -> FetchResult:
    normalized = normalize_url(url)
    cache_path = _cache_path(normalized)
    if use_cache and cache_path.exists():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return FetchResult(**data)

    fetched_at = datetime.now(timezone.utc).isoformat()
    try:
        req = Request(url, headers=FETCH_HEADERS)
        with urlopen(req, timeout=timeout) as resp:
            body = resp.read(1_000_000)
            content_type = resp.headers.get("content-type")
            headers = {k.lower(): v for k, v in resp.headers.items()}
            if content_type and "html" not in content_type.lower():
                fetch_status = "non_html"
            else:
                fetch_status = "ok"
            result = FetchResult(
                url=url,
                normalized_url=normalized,
                resolved_url=resp.url,
                fetched_at=fetched_at,
                fetch_status=fetch_status,
                http_status=getattr(resp, "status", None),
                content_type=content_type,
                html=body.decode("utf-8", errors="replace"),
                response_headers=headers,
            )
    except HTTPError as exc:
        try:
            body = exc.read(1_000_000)
        except Exception:
            body = b""
        content_type = exc.headers.get("content-type") if exc.headers else None
        result = FetchResult(
            url=url,
            normalized_url=normalized,
            resolved_url=getattr(exc, "url", None),
            fetched_at=fetched_at,
            fetch_status="http_error",
            http_status=exc.code,
            content_type=content_type,
            html=body.decode("utf-8", errors="replace") if content_type and "html" in content_type.lower() else "",
            error=str(exc),
            response_headers={k.lower(): v for k, v in exc.headers.items()} if exc.headers else None,
        )
    except (URLError, TimeoutError, OSError) as exc:
        result = FetchResult(
            url=url,
            normalized_url=normalized,
            resolved_url=None,
            fetched_at=fetched_at,
            fetch_status="fetch_error",
            http_status=None,
            content_type=None,
            html="",
            error=str(exc),
        )

    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(asdict(result), ensure_ascii=False), encoding="utf-8")
    return result
