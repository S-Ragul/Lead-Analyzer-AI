from __future__ import annotations
from src.domain.interfaces.repositories.lead_repository import ILeadRepository
from src.domain.entities.intelligence_report import IntelligenceReport


class GetLeadReportUseCase:
    """
    Application use case for retrieving a completed IntelligenceReport by lead ID.

    Returns the full IntelligenceReport domain entity, or None if no report
    exists for the given lead_id.
    """

    def __init__(self, lead_repository: ILeadRepository) -> None:
        self._repo = lead_repository

    async def execute(self, report_id: str) -> IntelligenceReport | None:
        """
        Retrieve an IntelligenceReport by lead ID.

        Args:
            report_id: The lead_id whose report should be fetched.

        Returns:
            IntelligenceReport if found, None otherwise.
        """
        return await self._repo.get_by_lead_id(report_id)
