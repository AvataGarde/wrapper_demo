from __future__ import annotations

from dataclasses import dataclass

from src.config import minimum_web_sources
from src.schema import StandardResponse


@dataclass(frozen=True)
class ValidationResult:
    status: str
    errors: list[str]


def validate_response(response: StandardResponse, min_web_sources: int | None = None) -> ValidationResult:
    errors: list[str] = []
    min_sources = minimum_web_sources() if min_web_sources is None else min_web_sources

    if response.error:
        errors.append(f"provider_error:{response.error[:200]}")
        return ValidationResult(status="failed", errors=errors)

    if not response.answer or not response.answer.strip():
        errors.append("empty_answer")

    if response.retrieval_mode == "web_search":
        if response.provider == "gemini":
            if not response.cited_sources and not response.searched_sources:
                errors.append("empty_gemini_grounding")
            if response.source_visibility != "cited_only":
                errors.append("gemini_visibility_not_cited_only")
            source_count = max(len(response.searched_sources), len(response.cited_sources))
        else:
            if not response.searched_sources:
                errors.append("empty_searched_sources")
            if not response.cited_sources:
                errors.append("empty_cited_sources")
            source_count = len(response.searched_sources)
        if min_sources > 0 and source_count < min_sources:
            errors.append(f"low_source_count:{source_count}<{min_sources}")

    if response.provider == "gemini":
        unresolved = [
            src.url
            for src in response.searched_sources + response.cited_sources
            if "vertexaisearch.cloud.google.com" in (src.url or "") and not src.resolved_url
        ]
        if unresolved:
            errors.append("gemini_unresolved_grounding_redirect")

    if response.validation_errors:
        for error in response.validation_errors:
            if error not in errors:
                errors.append(error)

    status = "ok" if not errors else "partial"
    return ValidationResult(status=status, errors=errors)


def apply_validation(response: StandardResponse) -> StandardResponse:
    result = validate_response(response)
    response.validation_status = result.status
    response.validation_errors = result.errors
    return response
