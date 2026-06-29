from __future__ import annotations

from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from src.config import provider_config as load_provider_config
from src.schema import StandardResponse
from src.wrapper import run_one


class ProviderCallError(Exception):
    def __init__(self, response: StandardResponse):
        self.response = response
        super().__init__(response.error or "provider call failed")


def run_with_retry(
    prompt: dict,
    provider: str,
    attempt_no: int,
    retrieval_mode: str = "web_search",
    batch_id: str | None = None,
) -> StandardResponse:
    config = load_provider_config(provider, retrieval_mode=retrieval_mode)
    max_retries = int(config.get("max_retries", 3))
    last_response: StandardResponse | None = None

    retrying = Retrying(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=2, min=4, max=60),
        retry=retry_if_exception_type(ProviderCallError),
        reraise=True,
    )

    try:
        for attempt in retrying:
            with attempt:
                response = run_one(
                    prompt,
                    provider,
                    attempt_no=attempt_no,
                    retrieval_mode=retrieval_mode,
                    provider_config=config,
                    batch_id=batch_id,
                )
                last_response = response
                if response.error:
                    raise ProviderCallError(response)
                return response
    except ProviderCallError as exc:
        return exc.response

    if last_response is not None:
        return last_response

    return StandardResponse(
        provider=provider,
        model=str(config.get("model", "unknown")),
        prompt_id=prompt["id"],
        prompt_text=prompt["text"],
        framing=prompt.get("framing"),
        attempt_no=attempt_no,
        retrieval_mode=retrieval_mode,
        batch_id=batch_id,
        error="provider call did not return a response",
        validation_status="failed",
        validation_errors=["missing_response"],
    )
