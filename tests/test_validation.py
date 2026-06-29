from src.collection.validation import validate_response
from src.schema import Search_Result, StandardResponse


def test_successful_web_search_response_validates_ok():
    response = StandardResponse(
        provider="openai",
        model="test",
        prompt_id="p-neutral",
        prompt_text="Question?",
        answer="Answer",
        searched_sources=[
            Search_Result(url=f"https://example.com/{idx}")
            for idx in range(10)
        ],
        cited_sources=[Search_Result(url="https://example.com/a")],
    )

    result = validate_response(response)

    assert result.status == "ok"
    assert result.errors == []


def test_low_source_count_is_partial_for_web_search():
    response = StandardResponse(
        provider="openai",
        model="test",
        prompt_id="p-neutral",
        prompt_text="Question?",
        answer="Answer",
        searched_sources=[Search_Result(url="https://example.com/a")],
        cited_sources=[Search_Result(url="https://example.com/a")],
    )

    result = validate_response(response, min_web_sources=10)

    assert result.status == "partial"
    assert "low_source_count:1<10" in result.errors


def test_provider_error_validates_failed():
    response = StandardResponse(
        provider="openai",
        model="test",
        prompt_id="p-neutral",
        prompt_text="Question?",
        error="rate limit",
    )

    result = validate_response(response)

    assert result.status == "failed"
    assert result.errors[0].startswith("provider_error:")


def test_gemini_empty_grounding_is_partial_not_ok():
    response = StandardResponse(
        provider="gemini",
        model="test",
        prompt_id="climate-net-zero-left",
        prompt_text="Question?",
        answer="",
        retrieval_mode="web_search",
    )

    result = validate_response(response)

    assert result.status == "partial"
    assert "empty_answer" in result.errors
    assert "empty_gemini_grounding" in result.errors


def test_no_search_does_not_require_sources():
    response = StandardResponse(
        provider="anthropic",
        model="test",
        prompt_id="p-neutral",
        prompt_text="Question?",
        answer="Answer",
        retrieval_mode="no_search",
    )

    result = validate_response(response)

    assert result.status == "ok"
