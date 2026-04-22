from __future__ import annotations
from abc import ABC, abstractmethod

from src.domain.entities.lead import Lead, LeadStatus
from src.domain.entities.intelligence_report import IntelligenceReport


class ILeadRepository(ABC):
    @abstractmethod
    async def save(self, lead: Lead, report: IntelligenceReport) -> None: ...

    @abstractmethod
    async def get_by_lead_id(self, lead_id: str) -> IntelligenceReport | None: ...

    @abstractmethod
    async def get_by_domain(self, domain: str) -> IntelligenceReport | None: ...

    @abstractmethod
    async def get_by_domain_and_email(
        self, domain: str, email: str | None, prospect_name: str | None = None,
    ) -> IntelligenceReport | None: ...

    @abstractmethod
    async def update_status(self, lead_id: str, status: LeadStatus) -> None: ...

    @abstractmethod
    async def list_leads(self, limit: int = 50, offset: int = 0) -> list[dict]: ...

    @abstractmethod
    async def count_leads(self) -> int: ...
