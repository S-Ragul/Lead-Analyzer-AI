from __future__ import annotations
from abc import ABC, abstractmethod

from pydantic import BaseModel


class ILLMService(ABC):
    @abstractmethod
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        model: str = "gpt-4o",
        temperature: float = 0.0,
    ) -> BaseModel: ...
