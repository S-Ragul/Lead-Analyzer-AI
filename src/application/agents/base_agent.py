from __future__ import annotations
from abc import ABC, abstractmethod
from src.domain.interfaces.services.llm_service import ILLMService
from src.application.orchestrators.agent_state import AgentState

# ToolRouter imported lazily to avoid circular import — concrete type from tool_router.py
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from src.application.pipelines.tool_router import ToolRouter


class BaseAgent(ABC):
    def __init__(
        self,
        llm: ILLMService,
        tool_router: "ToolRouter",
        model: str = "gpt-4o-mini",
    ) -> None:
        self.llm = llm
        self.tool_router = tool_router
        self.model = model

    async def _run_llm(self, system_prompt, user_prompt, response_schema, model_override=None):
        return await self.llm.complete(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=response_schema,
            model=model_override or self.model,
            temperature=0.0,
        )

    @staticmethod
    def _build_reference_block(citations: list) -> str:
        seen = []
        for c in citations:
            url = c.url if hasattr(c, "url") else (c.get("url", "") if isinstance(c, dict) else "")
            if url and url not in seen:
                seen.append(url)
        if not seen:
            return ""
        lines = [f"[{i+1}] {url}" for i, url in enumerate(seen)]
        return "\n\n## SOURCE REFERENCES\n" + "\n".join(lines)

    @abstractmethod
    async def run(self, state: AgentState) -> dict:
        """Return a partial AgentState update dict. Never mutate state."""
        ...
