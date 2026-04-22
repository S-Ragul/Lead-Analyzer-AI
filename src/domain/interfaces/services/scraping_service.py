from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ScrapeResult:
    markdown_content: str
    page_url: str
    scraped_at: datetime


class IScrapingService(ABC):
    @abstractmethod
    async def scrape(self, url: str) -> ScrapeResult: ...
