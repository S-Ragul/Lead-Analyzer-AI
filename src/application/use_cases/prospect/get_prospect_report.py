from __future__ import annotations

from src.domain.entities.intelligence_report import IntelligenceReport
from src.domain.interfaces.repositories.prospect_repository import IProspectRepository


class GetProspectReportUseCase:
    """
    Application use case for retrieving a completed prospect intelligence report.

    Returns the IntelligenceReport domain entity, or None if not found.
    The caller is responsible for mapping to the API response schema.
    """

    def __init__(self, prospect_repository: IProspectRepository) -> None:
        self._repo = prospect_repository

    async def execute(self, prospect_id: str) -> IntelligenceReport | None:
        """
        Retrieve a prospect intelligence report by prospect_id.

        Args:
            prospect_id: The prospect's unique identifier.

        Returns:
            IntelligenceReport if found, None otherwise.
        """
        return await self._repo.get_by_prospect_id(prospect_id)
