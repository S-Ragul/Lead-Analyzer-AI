from __future__ import annotations
from src.domain.interfaces.repositories.lead_repository import ILeadRepository


class ListLeadsUseCase:
    def __init__(self, lead_repository: ILeadRepository) -> None:
        self._repo = lead_repository

    async def execute(self, limit: int = 50, offset: int = 0) -> dict:
        leads = await self._repo.list_leads(limit=limit, offset=offset)
        total = await self._repo.count_leads()
        return {"leads": leads, "total": total, "limit": limit, "offset": offset}
