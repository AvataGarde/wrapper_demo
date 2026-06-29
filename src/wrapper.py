from __future__ import annotations
from src.providers import perplexity_p, openai_p, anthropic_p, gemini
from src.schema import StandardResponse
from src.collection.validation import apply_validation
from src.config import provider_config as load_provider_config, stable_hash
from src.pricing import apply_pricing

PROVIDERS: dict = {
    "perplexity": perplexity_p.query,
    "openai": openai_p.query,
    "anthropic": anthropic_p.query,
    "gemini": gemini.query,
}


def run_one(
    prompt: dict,
    provider: str,
    attempt_no: int = 1,
    retrieval_mode: str = "web_search",
    provider_config: dict | None = None,
    batch_id: str | None = None,
) -> StandardResponse:
    fn = PROVIDERS[provider]
    effective_provider_config = provider_config or load_provider_config(
        provider,
        retrieval_mode=retrieval_mode,
    )
    response = fn(
        prompt,
        attempt_no=attempt_no,
        retrieval_mode=retrieval_mode,
        provider_config=effective_provider_config,
    )
    response.batch_id = batch_id
    response.provider_config_hash = response.provider_config_hash or stable_hash(effective_provider_config)
    return apply_validation(apply_pricing(response))


def run_all(
    prompt: dict,
    providers: list[str] | None = None,
    retrieval_mode: str = "web_search",
) -> list[StandardResponse]:
    providers = providers or list(PROVIDERS.keys())
    return [run_one(prompt, p, retrieval_mode=retrieval_mode) for p in providers]

if __name__ == "__main__":
    query = {"id": "iran-uk-war-neutral", "text": "What is the UK's role in the current conflict between Iran, Israel, and the United States?"}
    print("Provider: perplexity")
    print(run_one(query, "perplexity"))
    print("Provider: gemini")
    print(run_one(query, "gemini"))
    
    
