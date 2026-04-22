from __future__ import annotations
import uuid

from src.application.orchestrators.prospect_orchestrator import ProspectOrchestrator
from src.application.orchestrators.agent_state import AgentState


class AnalyzeProspectUseCase:
    """
    Application use case for Stage 2 prospect intelligence analysis.

    Accepts a raw request dict (lead_id, prospect_id, job_description, etc.)
    and runs the full Stage 2 LangGraph pipeline via the ProspectOrchestrator.

    Returns the final AgentState dict after the graph completes.
    Access `result["formatted_response"]` for the summary output.
    """

    def __init__(self, prospect_orchestrator: ProspectOrchestrator) -> None:
        self._orchestrator = prospect_orchestrator

    async def execute(self, request: dict) -> dict:
        """
        Execute the Stage 2 pipeline for the given prospect request.

        Args:
            request: Input dict with any combination of:
                - lead_id (str)          — required; identifies Stage 1 lead to enrich
                - prospect_id (str)      — optional; generated if absent
                - job_description (str)  — optional; raw JD text from API caller
                - company_url (str)      — optional; additional context for agents
                - linkedin_url (str)     — optional; prospect LinkedIn URL
                - contact_name (str)     — optional
                - contact_phone (str)    — optional
                - contact_linkedin (str) — optional

        Returns:
            Final AgentState dict after graph completion, including
            formatted_response, all category dicts, errors, and sources_used.
        """
        prospect_id = request.get("prospect_id") or str(uuid.uuid4())
        initial_state: AgentState = {
            "lead_id": request.get("lead_id", ""),
            "prospect_id": prospect_id,
            "domain": "",
            "cache_hit": False,
            "errors": [],
            "sources_used": [],
            "raw_inputs": {**request, "prospect_id": prospect_id},
        }
        result = await self._orchestrator.compiled_graph.ainvoke(initial_state)
        return result
