from __future__ import annotations
import asyncio
import dataclasses
import logging

from src.application.agents.base_agent import BaseAgent
from src.application.agents.llm_output_schemas import DecisionHierarchyLLMOutput
from src.application.agents.prompts import DECISION_HIERARCHY_SYSTEM_PROMPT, CITATION_INSTRUCTION_BLOCK
from src.application.orchestrators.agent_state import AgentState
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy

logger = logging.getLogger(__name__)


class DecisionHierarchyAgent(BaseAgent):
    async def run(self, state: AgentState) -> dict:
        domain = state["domain"]

        queries = [
            f"{domain} leadership team CEO CTO CFO",
            f"{domain} org structure executive team",
        ]

        logger.info(f"[decision_hierarchy] Fetching {len(queries)} queries for domain={domain!r}")
        try:
            results = await asyncio.gather(
                *[self.tool_router.fetch(q) for q in queries],
                return_exceptions=True,
            )
        except Exception as e:
            logger.error(f"decision_hierarchy_agent fetch failed: {e}")
            return {"errors": state.get("errors", []) + [f"decision_hierarchy: {e}"]}

        context_parts = []
        sources = list(state.get("sources_used", []))
        collected_citations = []

        for result in results:
            if isinstance(result, Exception):
                continue
            if result.content:
                context_parts.append(result.content)
            for src in result.sources_used:
                if src not in sources:
                    sources.append(src)
            collected_citations.extend(result.citations)

        context = "\n\n---\n\n".join(context_parts) if context_parts else ""

        new_citations = [
            {**dataclasses.asdict(c), "category": "decision_hierarchy"}
            for c in collected_citations
        ]

        if not context:
            return {
                "errors": state.get("errors", []) + ["decision_hierarchy: no context retrieved"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        user_prompt = f"domain: {domain}\ncontext:\n{context}"
        user_prompt += self._build_reference_block(collected_citations)

        logger.info(f"[decision_hierarchy] Calling LLM ({self.model}) with {len(context)} chars context")
        try:
            output: DecisionHierarchyLLMOutput = await self._run_llm(
                DECISION_HIERARCHY_SYSTEM_PROMPT + CITATION_INSTRUCTION_BLOCK,
                user_prompt,
                DecisionHierarchyLLMOutput,
            )
        except Exception as e:
            logger.error(f"decision_hierarchy_agent llm failed: {e}")
            return {
                "errors": state.get("errors", []) + [f"decision_hierarchy_llm: {e}"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        dh = output.decision_hierarchy
        field_sources = getattr(output, "field_sources", {}) or {}

        return {
            "decision_hierarchy": dataclasses.asdict(
                DecisionHierarchy(
                    ceo=dh.ceo,
                    cto=dh.cto,
                    cfo=dh.cfo,
                    vp_engineering=dh.vp_engineering,
                    budget_owners=dh.budget_owners,
                    decision_process=dh.decision_process,
                    committee_buying=dh.committee_buying,
                    c_suite_change_recent=dh.c_suite_change_recent,
                    field_sources=field_sources,
                    confidence=dh.confidence,
                )
            ),
            "sources_used": sources,
            "errors": state.get("errors", []),
            "source_citations": state.get("source_citations", []) + new_citations,
        }
