from __future__ import annotations
import asyncio
import dataclasses
import logging

from src.application.agents.base_agent import BaseAgent
from src.application.agents.llm_output_schemas import ProspectProfileLLMOutput
from src.application.agents.prompts import PROSPECT_PROFILE_SYSTEM_PROMPT, CITATION_INSTRUCTION_BLOCK
from src.application.orchestrators.agent_state import AgentState
from src.domain.value_objects.prospect_profile import ProspectProfileVO
from src.domain.value_objects.personal_interests import PersonalInterests

logger = logging.getLogger(__name__)


class ProspectProfileAgent(BaseAgent):
    async def run(self, state: AgentState) -> dict:
        domain = state["domain"]
        raw = state["raw_inputs"]
        name = raw.get("prospect_name", "")
        job_title = raw.get("job_title", "")

        queries = [
            f"{name} {domain} linkedin profile",
            f"{name} {domain} speaking publications interests",
        ]

        logger.info(f"[prospect_profile] Fetching {len(queries)} queries for {name!r} @ {domain!r}")
        try:
            results = await asyncio.gather(
                *[self.tool_router.fetch(q) for q in queries],
                return_exceptions=True,
            )
        except Exception as e:
            logger.error(f"prospect_profile_agent fetch failed: {e}")
            return {"errors": state.get("errors", []) + [f"prospect_profile: {e}"]}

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
            {**dataclasses.asdict(c), "category": "prospect_profile"}
            for c in collected_citations
        ]

        if not context:
            return {
                "errors": state.get("errors", []) + ["prospect_profile: no context retrieved"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        user_prompt = (
            f"prospect_name: {name}\n"
            f"job_title: {job_title}\n"
            f"domain: {domain}\n"
            f"context:\n{context}"
        )
        user_prompt += self._build_reference_block(collected_citations)

        logger.info(f"[prospect_profile] Calling LLM ({self.model}) with {len(context)} chars context")
        try:
            output: ProspectProfileLLMOutput = await self._run_llm(
                PROSPECT_PROFILE_SYSTEM_PROMPT + CITATION_INSTRUCTION_BLOCK,
                user_prompt,
                ProspectProfileLLMOutput,
            )
        except Exception as e:
            logger.error(f"prospect_profile_agent llm failed: {e}")
            return {
                "errors": state.get("errors", []) + [f"prospect_profile_llm: {e}"],
                "sources_used": sources,
                "source_citations": state.get("source_citations", []) + new_citations,
            }

        pp = output.prospect_profile
        pi = output.personal_interests
        field_sources = getattr(output, "field_sources", {}) or {}

        return {
            "prospect_profile": dataclasses.asdict(
                ProspectProfileVO(
                    full_name=pp.full_name,
                    current_title=pp.current_title,
                    seniority_level=pp.seniority_level,
                    department=pp.department,
                    years_at_company=pp.years_at_company,
                    career_summary=pp.career_summary,
                    linkedin_url=pp.linkedin_url,
                    education=pp.education,
                    field_sources=field_sources,
                    confidence=pp.confidence,
                )
            ),
            "personal_interests": dataclasses.asdict(
                PersonalInterests(
                    speaking_topics=pi.speaking_topics,
                    publications=pi.publications,
                    community_involvement=pi.community_involvement,
                    social_causes=pi.social_causes,
                    hobbies_inferred=pi.hobbies_inferred,
                    field_sources=field_sources,
                    confidence=pi.confidence,
                )
            ),
            "sources_used": sources,
            "errors": state.get("errors", []),
            "source_citations": state.get("source_citations", []) + new_citations,
        }
