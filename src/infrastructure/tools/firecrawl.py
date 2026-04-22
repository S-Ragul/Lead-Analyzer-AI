from __future__ import annotations

from datetime import datetime, timezone

import httpx

from src.domain.interfaces.services.scraping_service import IScrapingService, ScrapeResult

_FIRECRAWL_API_URL = "https://api.firecrawl.dev/v1/scrape"


class FirecrawlService(IScrapingService):
    """IScrapingService implementation backed by the Firecrawl v1 scrape API."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def scrape(self, url: str) -> ScrapeResult:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "url": url,
            "formats": ["markdown"],
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                _FIRECRAWL_API_URL,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        # Firecrawl v1 response: data.data.markdown or data.markdown
        markdown_content: str = ""
        payload_data = data.get("data") or data
        if isinstance(payload_data, dict):
            markdown_content = payload_data.get("markdown", "") or ""

        scraped_url: str = ""
        if isinstance(payload_data, dict):
            metadata = payload_data.get("metadata") or {}
            scraped_url = metadata.get("url") or metadata.get("sourceURL") or url

        return ScrapeResult(
            markdown_content=markdown_content,
            page_url=scraped_url or url,
            scraped_at=datetime.now(tz=timezone.utc),
        )
