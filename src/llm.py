from __future__ import annotations

import os
import time
from functools import lru_cache
from typing import TypeVar

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APITimeoutError,
    LengthFinishReasonError,
    OpenAI,
    RateLimitError,
)
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "gpt-4.1-mini"


@lru_cache(maxsize=1)
def get_openai_client() -> OpenAI:
    """Load .env and return a configured OpenAI client."""
    load_dotenv(override=False)
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Add it to .env or your environment before running the factory."
        )
    base_url = os.getenv("OPENAI_BASE_URL") or None
    return OpenAI(api_key=api_key, base_url=base_url)


def get_model_name(override: str | None = None) -> str:
    load_dotenv(override=False)
    return override or os.getenv("OPENAI_MODEL", DEFAULT_MODEL)


def parse_structured(
    *,
    system_prompt: str,
    user_prompt: str,
    response_model: type[T],
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
) -> T:
    """Call OpenAI Chat Completions with Pydantic structured outputs."""
    client = get_openai_client()
    chosen_model = get_model_name(model)
    last_exc: Exception | None = None
    cur_temp = temperature
    freq_penalty = 0.0
    for attempt in range(4):
        try:
            completion = client.chat.completions.parse(
                model=chosen_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=response_model,
                temperature=cur_temp,
                frequency_penalty=freq_penalty,
                max_tokens=max_tokens,
            )
            message = completion.choices[0].message
            if message.refusal:
                raise RuntimeError(f"LLM refused request: {message.refusal}")
            if message.parsed is None:
                raise RuntimeError("LLM returned empty parsed response.")
            return message.parsed
        except LengthFinishReasonError as exc:
            last_exc = exc
            if attempt == 3:
                raise
            cur_temp = min(0.7, cur_temp + 0.2)
            freq_penalty = 0.3
            max_tokens = min(max_tokens + 2048, 8192)
        except (APIConnectionError, APITimeoutError, RateLimitError) as exc:
            last_exc = exc
            if attempt == 3:
                raise
            time.sleep(2 ** (attempt + 1))
    assert last_exc is not None
    raise last_exc
