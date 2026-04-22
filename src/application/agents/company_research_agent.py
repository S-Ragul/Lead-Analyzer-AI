from __future__ import annotations
import asyncio
import dataclasses
import logging

from src.application.agents.base_agent import BaseAgent
from src.application.agents.llm_output_schemas import CompanyResearchLLMOutput
from src.application.agents.prompts import COMPANY_RESEARCH_SYSTEM_PROMPT, CITATION_INSTRUCTION_BLOCK
from src.application.orchestrators.agent_state import AgentState
from src.domain.value_objects.company_info import CompanyInfo
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.value_objects.competitive_context import CompetitiveContext

logger = logging.getLogger(__name__)


class CompanyResearchAgent(BaseAgent):
    async def run(self, state: AgentState) -> dict:
        domain = state["domain"]
        url = state["raw_inputs"].get("company_url")

        queries = [
            f"{domain} company industry size revenue funding",
            f"{domain} recent news product launches hiring",
            f"{domain} competitors market position",
        ]

        logger.info(f"[company_research] Fetching {len(queries)} queries for domain={domain!r}")
        try:
            results = await asyncio.gather(
                *[
                    self.tool_router.fetch(q, url=url if i == 0 else None)
                    for i, q in enumerate(queries)
                ],
                return_exceptions=True,
            )
        except Exception as e:
            logger.error(f"company_research_agent fetch failed: {e}")
            return {"errors": state.get("errors", []) + [f"company_research: {e}"]}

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
            {**dataclasses.asdict(c), "category": "company_info"}
            for c in collected_citations
        ]

        if not context:
            return {
                "errors": state.get("errors", []) + ["company_research: no context retrieved"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        user_prompt = f"domain: {domain}\ncontext:\n{context}"
        user_prompt += self._build_reference_block(collected_citations)

        logger.info(f"[company_research] Calling LLM ({self.model}) with {len(context)} chars context")
        try:
            output: CompanyResearchLLMOutput = await self._run_llm(
                COMPANY_RESEARCH_SYSTEM_PROMPT + CITATION_INSTRUCTION_BLOCK,
                user_prompt,
                CompanyResearchLLMOutput,
            )
        except Exception as e:
            logger.error(f"company_research_agent llm failed: {e}")
            return {
                "errors": state.get("errors", []) + [f"company_research_llm: {e}"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        ci = output.company_info
        ra = output.recent_activity
        cc = output.competitive_context
        field_sources = getattr(output, "field_sources", {}) or {}

        return {
            "company_info": dataclasses.asdict(
                CompanyInfo(
                    name=ci.name,
                    domain=ci.domain,
                    industry=ci.industry,
                    employee_count_range=ci.employee_count_range,
                    estimated_revenue=ci.estimated_revenue,
                    funding_stage=ci.funding_stage,
                    total_funding=ci.total_funding,
                    headquarters=ci.headquarters,
                    founded_year=ci.founded_year,
                    products_services=ci.products_services,
                    tech_stack=ci.tech_stack,
                    field_sources=field_sources,
                    confidence=ci.confidence,
                )
            ),
            "recent_activity": dataclasses.asdict(
                RecentActivity(
                    recent_hires=ra.recent_hires,
                    product_launches=ra.product_launches,
                    expansions=ra.expansions,
                    press_mentions=ra.press_mentions,
                    job_openings_count=ra.job_openings_count,
                    last_funding_date=ra.last_funding_date,
                    field_sources=field_sources,
                    confidence=ra.confidence,
                )
            ),
            "competitive_context": dataclasses.asdict(
                CompetitiveContext(
                    main_competitors=cc.main_competitors,
                    market_position=cc.market_position,
                    industry_trends=cc.industry_trends,
                    differentiation=cc.differentiation,
                    market_size_estimate=cc.market_size_estimate,
                    field_sources=field_sources,
                    confidence=cc.confidence,
                )
            ),
            "sources_used": sources,
            "errors": state.get("errors", []),
            "source_citations": state.get("source_citations", []) + new_citations,
        }
