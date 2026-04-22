from __future__ import annotations
import asyncio
import dataclasses
import logging

from src.application.agents.base_agent import BaseAgent
from src.application.agents.llm_output_schemas import SignalDetectionLLMOutput
from src.application.agents.prompts import SIGNAL_DETECTION_SYSTEM_PROMPT, CITATION_INSTRUCTION_BLOCK
from src.application.orchestrators.agent_state import AgentState
from src.domain.value_objects.buying_signal import BuyingSignal

logger = logging.getLogger(__name__)


class SignalDetectionAgent(BaseAgent):
    async def run(self, state: AgentState) -> dict:
        domain = state["domain"]

        queries = [
            f"{domain} hiring recent funding expansion",
            f"{domain} job openings CRM salesforce",
        ]

        logger.info(f"[signal_detection] Fetching {len(queries)} queries for domain={domain!r}")
        try:
            results = await asyncio.gather(
                *[self.tool_router.fetch(q) for q in queries],
                return_exceptions=True,
            )
        except Exception as e:
            logger.error(f"signal_detection_agent fetch failed: {e}")
            return {"errors": state.get("errors", []) + [f"signal_detection: {e}"]}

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
            {**dataclasses.asdict(c), "category": "buying_signals"}
            for c in collected_citations
        ]

        if not context:
            return {
                "errors": state.get("errors", []) + ["signal_detection: no context retrieved"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        user_prompt = f"domain: {domain}\ncontext:\n{context}"
        user_prompt += self._build_reference_block(collected_citations)

        logger.info(f"[signal_detection] Calling LLM ({self.model}) with {len(context)} chars context")
        try:
            output: SignalDetectionLLMOutput = await self._run_llm(
                SIGNAL_DETECTION_SYSTEM_PROMPT + CITATION_INSTRUCTION_BLOCK,
                user_prompt,
                SignalDetectionLLMOutput,
            )
        except Exception as e:
            logger.error(f"signal_detection_agent llm failed: {e}")
            return {
                "errors": state.get("errors", []) + [f"signal_detection_llm: {e}"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        bs = output.buying_signals
        field_sources = getattr(output, "field_sources", {}) or {}

        return {
            "buying_signals": dataclasses.asdict(
                BuyingSignal(
                    has_recent_funding=bs.has_recent_funding,
                    funding_amount=bs.funding_amount,
                    has_hiring_spree=bs.has_hiring_spree,
                    open_roles_count=bs.open_roles_count,
                    has_crm_job_opening=bs.has_crm_job_opening,
                    has_expansion=bs.has_expansion,
                    pain_points=bs.pain_points,
                    urgency_level=bs.urgency_level,
                    field_sources=field_sources,
                    confidence=bs.confidence,
                )
            ),
            "sources_used": sources,
            "errors": state.get("errors", []),
            "source_citations": state.get("source_citations", []) + new_citations,
        }
