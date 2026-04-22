from __future__ import annotations

from src.application.orchestrators.opportunity_orchestrator import OpportunityOrchestrator
from src.application.orchestrators.agent_state import AgentState


class AnalyzeOpportunityUseCase:
    """
    Application use case for Stage 3 opportunity intelligence analysis.

    Accepts a raw request dict (lead_id, prospect_id, opportunity_id, region_scope)
    and runs the full Stage 3 LangGraph pipeline via the OpportunityOrchestrator.

    Returns the final AgentState dict after the graph completes.
    Access `result["formatted_response"]` for the summary output.
    """

    def __init__(self, opportunity_orchestrator: OpportunityOrchestrator) -> None:
        self._orchestrator = opportunity_orchestrator

    async def execute(self, request: dict) -> dict:
        """
        Execute the Stage 3 pipeline for the given opportunity request.

        Args:
            request: Input dict with:
                - lead_id (str)          — required; Stage 1 origin lead
                - prospect_id (str)      — required; Stage 2 prospect
                - opportunity_id (str)   — required; this opportunity's ID
                - region_scope (list[str]) — optional; e.g. ["SEA", "APAC"]

        Returns:
            Final AgentState dict after graph completion, including
            formatted_response, similar_leads, market_insights, and rag_queries_used.
        """
        initial_state: AgentState = {
            "lead_id": request.get("lead_id", ""),
            "prospect_id": request.get("prospect_id", ""),
            "opportunity_id": request.get("opportunity_id", ""),
            "domain": "",
            "cache_hit": False,
            "errors": [],
            "sources_used": [],
            "raw_inputs": request,
        }
        result = await self._orchestrator.compiled_graph.ainvoke(initial_state)
        return result
