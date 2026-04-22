from __future__ import annotations

import asyncio
import logging
import time

from openai import AsyncOpenAI
from pydantic import BaseModel

from src.domain.interfaces.services.llm_service import ILLMService

logger = logging.getLogger(__name__)


class OpenAIClient(ILLMService):
    def __init__(self, api_key: str) -> None:
        self._client = AsyncOpenAI(api_key=api_key)

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        model: str = "gpt-4o",
        temperature: float = 0.0,
    ) -> BaseModel:
        max_retries = 3
        for attempt in range(max_retries):
            try:
                start = time.monotonic()
                response = await self._client.beta.chat.completions.parse(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format=response_schema,
                    temperature=temperature,
                )
                latency_ms = int((time.monotonic() - start) * 1000)
                usage = response.usage
                logger.info(
                    "llm_call",
                    extra={
                        "model": model,
                        "prompt_tokens": usage.prompt_tokens if usage else None,
                        "completion_tokens": usage.completion_tokens if usage else None,
                        "latency_ms": latency_ms,
                    },
                )
                return response.choices[0].message.parsed
            except Exception as e:
                if "rate_limit" in str(e).lower() and attempt < max_retries - 1:
                    await asyncio.sleep(2**attempt)
                    continue
                raise
        raise RuntimeError(f"OpenAI call failed after {max_retries} retries")
