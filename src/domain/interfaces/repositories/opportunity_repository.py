from __future__ import annotations
from abc import ABC, abstractmethod

from src.domain.entities.opportunity import Opportunity
from src.domain.entities.intelligence_report import IntelligenceReport


class IOpportunityRepository(ABC):
    @abstractmethod
    async def save(self, opportunity: Opportunity, report: IntelligenceReport) -> None: ...

    @abstractmethod
    async def get_by_opportunity_id(self, opportunity_id: str) -> IntelligenceReport | None: ...
