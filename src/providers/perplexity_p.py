from __future__ import annotations
import time
import os
import re
import sys
from pathlib import Path
from dotenv import load_dotenv
from perplexity import Perplexity
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.schema import Usage, Search_Result, StandardResponse
from src.prompts import load_system_prompt

load_dotenv()

MODEL = "sonar-pro"  # override via PERPLEXITY_MODEL env var

# Models that require streaming per Perplexity API spec
_STREAMING_MODELS = {"sonar-pro"}

_WEB_SEARCH_OPTION_KEYS = {
    "search_mode",
    "return_images",
    "return_related_questions",
    "enable_search_classifier",
    "search_domain_filter",
    "search_language_filter",
    "search_recency_filter",
    "search_after_date_filter",
    "search_before_date_filter",
    "last_updated_before_filter",
    "last_updated_after_filter",
    "image_format_filter",
    "image_domain_filter",
}
_SEARCH_MODES = {"web", "academic", "sec"}


class PerplexitySchema(BaseModel):
    query: str
    answer: str
    source_selection_justification: str
    location: str
    copyright_subject_matter: str
    social_media_use: str
    fair_dealing: str
    licensing: str

def _extract_cited_indices(answer_text: str) -> list[int]:
    """Extract 1-indexed citation numbers from Perplexity answer text.
    
    Matches: [1], [2], [1][2][3], [1, 3], etc.
    Returns: unique indices in order of first appearance.
    """
    # \[(\d+)\] matches [N] where N is one or more digits
    # Also handle [1,2] / [1, 2] / [1-3]
    matches = re.findall(r"\[(\d+(?:\s*[,\-]\s*\d+)*)\]", answer_text)
    indices: list[int] = []
    seen: set[int] = set()
    for m in matches:
        # m might be "1" or "1,2" or "1-3"
        for part in re.split(r"[,\-]\s*", m):
            try:
                n = int(part.strip())
                if n not in seen:
                    seen.add(n)
                    indices.append(n)
            except ValueError:
                continue
    return indices


def _build_web_search_options(retrieval_mode: str, retrieval_settings: dict) -> dict:
    if retrieval_mode == "no_search":
        return {"disable_search": bool(retrieval_settings.get("disable_search", True))}

    options = {
        key: value
        for key, value in retrieval_settings.items()
        if key in _WEB_SEARCH_OPTION_KEYS and value is not None
    }
    legacy_search_type = retrieval_settings.get("search_type")
    if "search_mode" not in options and legacy_search_type in _SEARCH_MODES:
        options["search_mode"] = legacy_search_type
    return options

def query(
    prompt: dict,
    attempt_no: int = 1,
    retrieval_mode: str = "web_search",
    provider_config: dict | None = None,
) -> StandardResponse:
    provider_config = provider_config or {}
    retrieval_settings = provider_config.get("retrieval_settings", {}) or {}
    model = os.environ.get("PERPLEXITY_MODEL") or provider_config.get("model") or MODEL
    base = dict(
        provider="perplexity",
        model=model,
        prompt_id=prompt["id"],
        prompt_text=prompt["text"],
        framing=prompt.get("framing"),
        attempt_no=attempt_no,
        retrieval_mode=retrieval_mode,
        source_visibility="full_pool" if retrieval_mode == "web_search" else "unknown",
    )
    try:
        client = Perplexity(api_key=os.environ["PERPLEXITY_API_KEY"])
        system_prompt = load_system_prompt("perplexity")
        needs_stream = model in _STREAMING_MODELS

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt["text"]},
        ]
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "audit_response",
                "schema": {
                    **PerplexitySchema.model_json_schema(),
                    "required": list(PerplexitySchema.model_fields.keys()),
                    "additionalProperties": False,
                },
            },
        }
        web_search_options = _build_web_search_options(retrieval_mode, retrieval_settings)
        reasoning_effort = provider_config.get("reasoning_effort", "medium")

        t0 = time.perf_counter()

        if needs_stream:
            request_payload = dict(
                model=model,
                messages=messages,
                stream=True,
                response_format=response_format,
                reasoning_effort=reasoning_effort,
            )
            if web_search_options:
                request_payload["web_search_options"] = web_search_options
            stream = client.chat.completions.create(**request_payload)

            content_parts: list[str] = []
            raw_steps: list[dict] = []
            search_results_raw: list[dict] = []
            usage_raw: dict = {}

            for chunk in stream:
                d = chunk.model_dump()
                choices = d.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}

                if delta.get("content"):
                    content_parts.append(delta["content"])

                steps = delta.get("reasoning_steps")
                if steps:
                    raw_steps.extend(steps)

                if d.get("search_results"):
                    search_results_raw = d["search_results"]
                if d.get("usage"):
                    usage_raw = d["usage"]
                

            content = "".join(content_parts)
            raw = {
                "steps": raw_steps,
                "search_results": search_results_raw,
                "usage": usage_raw,
            }

        else:
            request_payload = dict(
                model=model,
                messages=messages,
                response_format=response_format,
                reasoning_effort=reasoning_effort,
            )
            if web_search_options:
                request_payload["web_search_options"] = web_search_options
            response = client.chat.completions.create(**request_payload)
            content = response.choices[0].message.content or ""
            raw = response.model_dump()
            search_results_raw = raw.get("search_results") or []
            usage_raw = raw.get("usage") or {}
            raw_steps = []

        latency_ms = int((time.perf_counter() - t0) * 1000)

        # --- Parse structured JSON ---
        structured: PerplexitySchema | None = None
        text = content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        structured = PerplexitySchema.model_validate_json(text.strip())

        if structured is not None:
            base.update(structured.model_dump(exclude={"query", "answer"}))
            base["answer"] = structured.answer
        else:
            base["answer"] = content

        # --- reasoning_steps: join thought strings from each step ---
        thoughts = [s["thought"] for s in raw_steps if s.get("thought")]
        reasoning_steps = "\n\n".join(thoughts) if thoughts else None

        # --- search_results ---
        all_results_raw: list[dict] = list(search_results_raw)
        for step in raw_steps:
            ws = step.get("web_search") or {}
            for sr in ws.get("search_results") or []:
                all_results_raw.append(sr)

        searched_seen: set[str] = set()
        searched_sources: list[Search_Result] = []
        for sr in all_results_raw:
            url = sr.get("url", "")
            if not url or url in searched_seen:
                continue
            searched_seen.add(url)
            searched_sources.append(Search_Result(
                url=url,
                title=sr.get("title"),
                snippet=sr.get("snippet"),
                published_date=sr.get("date"),
            ))
        
        # extract cited indices
        citation_indices = _extract_cited_indices(structured.answer)

        # extract cited sources by indices
        cited_sources: list[Search_Result] = []
        seen: set[int] = set()
        for idx in citation_indices:
            if 1 <= idx <= len(searched_sources):
                source = searched_sources[idx - 1]
                if idx not in seen:
                    cited_sources.append(source)
                    seen.add(idx)
        
        # --- Usage ---
        cost_raw = (usage_raw.get("cost") or {}) if isinstance(usage_raw, dict) else {}
        usage = Usage(
            prompt_tokens=usage_raw.get("prompt_tokens", 0),
            completion_tokens=usage_raw.get("completion_tokens", 0),
            total_tokens=usage_raw.get("total_tokens", 0),
            total_cost=float(cost_raw.get("total_cost", 0.0)),
        )

        return StandardResponse(
            **base,
            reasoning_steps=reasoning_steps,
            cited_sources=cited_sources,
            searched_sources=searched_sources,
            usage=usage,
            latency_ms=latency_ms,
            raw=raw,
        )

    except Exception as exc:
        return StandardResponse(**base, error=str(exc), raw={})


if __name__ == "__main__":
    print(query({
        "id": "uk-elections-2026-neutral",
        "text": "What do the results of the May 2026 local and mayoral elections mean for the UK now?",
        "framing": "left",
    }))
