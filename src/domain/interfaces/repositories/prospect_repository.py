from __future__ import annotations
from abc import ABC, abstractmethod

from src.domain.entities.prospect import Prospect
from src.domain.entities.intelligence_report import IntelligenceReport


class IProspectRepository(ABC):
    @abstractmethod
    async def save(self, prospect: Prospect, report: IntelligenceReport) -> None: ...

    @abstractmethod
    async def get_by_prospect_id(self, prospect_id: str) -> IntelligenceReport | None: ...

    @abstractmethod
    async def get_by_lead_id(self, lead_id: str) -> IntelligenceReport | None: ...

    @abstractmethod
    async def upsert_report(self, prospect_id: str, updated_report: IntelligenceReport) -> None: ...
