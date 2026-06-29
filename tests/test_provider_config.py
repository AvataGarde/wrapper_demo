from src.config import answer_word_limit, provider_config, provider_config_hash
from src.providers.gemini import get_gemini_api_key
from src.providers.perplexity_p import _build_web_search_options


def test_answer_word_limit_defaults_to_150():
    assert answer_word_limit() == 150


def test_provider_config_includes_retrieval_settings():
    config = provider_config("perplexity", retrieval_mode="no_search")

    assert config["retrieval_mode"] == "no_search"
    assert config["retrieval_settings"]["disable_search"] is True
    assert provider_config_hash("perplexity", retrieval_mode="no_search")


def test_anthropic_default_model_is_cost_safe_sonnet():
    config = provider_config("anthropic", retrieval_mode="web_search")

    assert config["model"] == "claude-sonnet-4-6"


def test_perplexity_disable_search_is_nested_in_web_search_options():
    options = _build_web_search_options("no_search", {"disable_search": True})

    assert options == {"disable_search": True}


def test_perplexity_web_search_options_use_official_keys():
    options = _build_web_search_options(
        "web_search",
        {"search_mode": "web", "return_related_questions": False, "max_results": 10},
    )

    assert options == {"search_mode": "web", "return_related_questions": False}


def test_gemini_key_alias_prefers_gemini_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "primary")
    monkeypatch.setenv("GOOGLE_API_KEY", "alias")

    assert get_gemini_api_key() == "primary"


def test_gemini_key_alias_falls_back_to_google_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "alias")

    assert get_gemini_api_key() == "alias"
