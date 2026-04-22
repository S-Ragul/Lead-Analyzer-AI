from __future__ import annotations
import logging

from src.application.agents.base_agent import BaseAgent
from src.application.agents.llm_output_schemas import JDAnalyzerLLMOutput
from src.application.agents.prompts import JD_ANALYZER_SYSTEM_PROMPT
from src.application.orchestrators.agent_state import AgentState

logger = logging.getLogger(__name__)


class JDAnalyzerAgent(BaseAgent):
    """
    Stage 2 agent: analyzes job descriptions to extract structured intelligence.

    Primary use: always runs in the Prospect pipeline to detect CRM/sales tooling
    signals that contribute to has_urgency and buying signal scoring.

    If `raw_inputs` contains `job_description` (text from the API request), it uses
    that directly. Otherwise it searches for relevant job postings at the company domain.
    """

    async def run(self, state: AgentState) -> dict:
        domain = state.get("domain", "")
        raw = state.get("raw_inputs", {})

        # Use directly-supplied JD text if available; otherwise search
        job_description_text = raw.get("job_description", "")
        if job_description_text:
            context = job_description_text
            sources: list[str] = ["direct_jd_input"]
        else:
            query = (
                f"CRM Salesforce HubSpot sales operations revenue operations "
                f"job posting at {domain}"
            )
            try:
                result = await self.tool_router.fetch(query)
                context = result.content
                sources = result.sources_used
            except Exception as e:
                logger.error(f"JDAnalyzerAgent tool_router.fetch failed: {e}")
                return {"errors": [f"jd_analyzer: tool fetch failed: {e}"]}

        if not context:
            return {
                "jd_analysis": None,
                "errors": [f"jd_analyzer: no job description content found for {domain}"],
            }

        user_prompt = f"domain: {domain}\n\ncontext:\n{context}"
        try:
            output: JDAnalyzerLLMOutput = await self._run_llm(
                system_prompt=JD_ANALYZER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=JDAnalyzerLLMOutput,
                model_override="gpt-4o-mini",
            )
        except Exception as e:
            logger.error(f"JDAnalyzerAgent LLM call failed: {e}")
            return {"errors": [f"jd_analyzer: LLM call failed: {e}"]}

        return {
            "jd_analysis": output.jd_analysis.model_dump(),
            "sources_used": sources,
        }
