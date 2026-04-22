from __future__ import annotations

from src.domain.entities.intelligence_report import IntelligenceReport
from src.domain.interfaces.repositories.opportunity_repository import IOpportunityRepository


class GetOpportunityReportUseCase:
    """
    Application use case for retrieving a completed opportunity intelligence report.

    Returns the IntelligenceReport domain entity, or None if not found.
    The caller is responsible for mapping to the API response schema.
    """

    def __init__(self, opportunity_repository: IOpportunityRepository) -> None:
        self._repo = opportunity_repository

    async def execute(self, opportunity_id: str) -> IntelligenceReport | None:
        """
        Retrieve an opportunity intelligence report by opportunity_id.

        Args:
            opportunity_id: The opportunity's unique identifier.

        Returns:
            IntelligenceReport if found, None otherwise.
        """
        return await self._repo.get_by_opportunity_id(opportunity_id)
