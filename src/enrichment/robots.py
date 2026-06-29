from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

from src.enrichment.fetch import FETCH_HEADERS
from src.storage import OUTPUTS_DIR


ROBOTS_CACHE_DIR = OUTPUTS_DIR / "enrichment_robots_cache"


AI_USER_AGENTS = (
    "GPTBot",
    "ChatGPT-User",
    "OAI-SearchBot",
    "ClaudeBot",
    "anthropic-ai",
    "Google-Extended",
    "PerplexityBot",
    "Perplexity-User",
    "CCBot",
    "Applebot-Extended",
)


def robots_url(url: str) -> str | None:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}/robots.txt"


def _cache_path(target_robots_url: str) -> Path:
    digest = hashlib.sha256(target_robots_url.encode("utf-8")).hexdigest()
    return ROBOTS_CACHE_DIR / f"{digest}.json"


def _robots_evidence(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines()]
    evidence: list[str] = []
    wanted = {agent.lower() for agent in AI_USER_AGENTS}
    include_next = 0
    for line in lines:
        lowered = line.lower()
        if lowered.startswith("user-agent:"):
            agent = lowered.split(":", 1)[1].strip()
            include_next = 4 if agent in wanted or agent == "*" else 0
        if include_next:
            if re.match(r"(?i)^(user-agent|allow|disallow|crawl-delay):", line):
                evidence.append(line[:240])
            include_next -= 1
        if len(evidence) >= 40:
            break
    return evidence


def _parse_robot_text(text: str) -> RobotFileParser:
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    return parser


def _finalize(data: dict) -> dict:
    data["robots_checked_at"] = data.get("robots_checked_at") or datetime.now(timezone.utc).isoformat()
    return data


def _fetch_robots(target_robots_url: str, timeout: int, use_cache: bool) -> dict:
    cache_path = _cache_path(target_robots_url)
    if use_cache and cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    def cached(data: dict) -> dict:
        result = _finalize(data)
        if use_cache:
            ROBOTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result

    try:
        req = Request(target_robots_url, headers=FETCH_HEADERS)
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(500_000).decode("utf-8", errors="replace")
            return cached({
                "robots_url": target_robots_url,
                "robots_fetch_status": "ok",
                "robots_text": raw,
            })
    except HTTPError as exc:
        if exc.code == 404:
            return cached({
                "robots_url": target_robots_url,
                "robots_fetch_status": "not_found",
            })
        return cached({
            "robots_url": target_robots_url,
            "robots_fetch_status": "http_error",
            "robots_error": str(exc),
        })
    except (URLError, TimeoutError, OSError) as exc:
        return cached({
            "robots_url": target_robots_url,
            "robots_fetch_status": "fetch_error",
            "robots_error": str(exc),
        })


def check_robots(
    url: str,
    user_agent: str = "GPTBot",
    timeout: int = 10,
    use_cache: bool = True,
) -> dict:
    target_robots_url = robots_url(url)
    if not target_robots_url:
        return {
            "robots_allowed": None,
            "robots_url": None,
            "ai_bot_blocked": None,
            "robots_fetch_status": "invalid_url",
        }

    fetched = _fetch_robots(target_robots_url, timeout=timeout, use_cache=use_cache)
    if fetched["robots_fetch_status"] == "not_found":
        return {
            **fetched,
            "robots_allowed": True,
            "ai_bot_blocked": False,
            "blocked_ai_agents": [],
            "robots_evidence": [],
            "robots_target_url": url,
        }
    if fetched["robots_fetch_status"] != "ok":
        return {
            **fetched,
            "robots_allowed": None,
            "ai_bot_blocked": None,
            "robots_target_url": url,
        }

    raw = fetched.get("robots_text", "")
    parser = _parse_robot_text(raw)
    blocked_agents = [
        agent for agent in AI_USER_AGENTS
        if not parser.can_fetch(agent, url)
    ]
    return {
        **{k: v for k, v in fetched.items() if k != "robots_text"},
        "robots_allowed": parser.can_fetch(user_agent, url),
        "robots_url": target_robots_url,
        "robots_target_url": url,
        "ai_bot_blocked": bool(blocked_agents),
        "robots_fetch_status": "ok",
        "blocked_ai_agents": blocked_agents,
        "robots_evidence": _robots_evidence(raw),
        "robots_text_hash": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
    }
