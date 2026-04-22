from __future__ import annotations
from src.application.orchestrators.lead_orchestrator import LeadOrchestrator
from src.application.orchestrators.agent_state import AgentState


class AnalyzeLeadUseCase:
    """
    Application use case for Stage 1 lead intelligence analysis.

    Accepts a raw request dict (company_url, contact_email, prospect_name, etc.)
    and runs the full Stage 1 LangGraph pipeline via the LeadOrchestrator.

    Returns the final AgentState dict after the graph completes. The caller
    should access `result["formatted_response"]` for the summary output, or
    individual category keys for the full intelligence data.
    """

    def __init__(self, lead_orchestrator: LeadOrchestrator) -> None:
        self._orchestrator = lead_orchestrator

    async def execute(self, request: dict) -> dict:
        """
        Execute the Stage 1 pipeline for the given lead request.

        Args:
            request: Input dict with any combination of:
                - lead_id (str)        — pre-assigned ID; generated if absent
                - company_url (str)    — used to derive domain
                - contact_email (str)  — used to derive domain if no URL
                - company_name (str)   — used to derive domain if no URL/email
                - prospect_name (str)  — for prospect profile research
                - job_title (str)      — for prospect profile context
                - linkedin_url (str)   — optional prospect LinkedIn URL

        Returns:
            Final AgentState dict after graph completion, including
            formatted_response, all category dicts, errors, and sources_used.
        """
        initial_state: AgentState = {
            "lead_id": request.get("lead_id", ""),
            "domain": "",
            "cache_hit": False,
            "errors": [],
            "sources_used": [],
            "raw_inputs": request,
            "force_refresh": bool(request.get("force_refresh", False)),
        }
        result = await self._orchestrator.compiled_graph.ainvoke(initial_state)
        return result
