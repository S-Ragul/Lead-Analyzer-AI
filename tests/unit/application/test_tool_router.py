"""
Unit tests for ToolRouter.fetch().

Covers:
  - Perplexity passes threshold → immediate return, Tavily not called
  - Perplexity fails threshold → Tavily called
  - Tavily passes threshold → return, Firecrawl not called
  - Both fail threshold, URL provided → Firecrawl called, merged result
  - Both fail threshold, no URL → all_failed=True
  - Network error on Perplexity → skip to Tavily
  - Network error on all search services, URL → merge with firecrawl only
  - Network error on all tools → all_failed=True
  - ToolResult invariants verified on each branch
"""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.application.pipelines.tool_router import (
    ToolRouter,
    ToolResult,
    PERPLEXITY_CONFIDENCE_THRESHOLD,
    TAVILY_CONFIDENCE_THRESHOLD,
)
from src.domain.interfaces.services.search_service import SearchResult


# ── Fake service factories ────────────────────────────────────────────────────

def make_search_service(
    name: str,
    confidence: float,
    threshold: float,
    content: str = "mock content",
    raises: Exception | None = None,
) -> MagicMock:
    svc = MagicMock()
    svc.name = name
    svc.confidence_threshold = threshold
    result = SearchResult(
        content=content,
        source_url=f"https://{name}.example.com",
        confidence=confidence,
        metadata={},
    )
    if raises:
        svc.search = AsyncMock(side_effect=raises)
    else:
        svc.search = AsyncMock(return_value=result)
    return svc


def make_scraping_service(content: str = "scraped content", raises: Exception | None = None):
    svc = MagicMock()
    from src.domain.interfaces.services.scraping_service import ScrapeResult
    from datetime import datetime, timezone
    result = ScrapeResult(
        markdown_content=content,
        page_url="https://example.com",
        scraped_at=datetime.now(timezone.utc),
    )
    if raises:
        svc.scrape = AsyncMock(side_effect=raises)
    else:
        svc.scrape = AsyncMock(return_value=result)
    return svc


def make_router(perplexity_conf, tavily_conf, scraper_content="scraped",
                perplexity_raises=None, tavily_raises=None, scraper_raises=None):
    perplexity = make_search_service(
        "perplexity", perplexity_conf, PERPLEXITY_CONFIDENCE_THRESHOLD,
        content="perplexity content", raises=perplexity_raises,
    )
    tavily = make_search_service(
        "tavily", tavily_conf, TAVILY_CONFIDENCE_THRESHOLD,
        content="tavily content", raises=tavily_raises,
    )
    scraper = make_scraping_service(content=scraper_content, raises=scraper_raises)
    return ToolRouter(
        search_services=[perplexity, tavily],
        scraping_service=scraper,
    ), perplexity, tavily, scraper


# ── Tests: Perplexity passes threshold ───────────────────────────────────────

class TestPerplexityPassesThreshold:
    async def test_returns_perplexity_result(self):
        router, perplexity, tavily, _ = make_router(
            perplexity_conf=0.8,  # above 0.7 threshold
            tavily_conf=0.0,
        )
        result = await router.fetch("test query")
        assert result.content == "perplexity content"
        assert result.sources_used == ["perplexity"]
        assert result.confidence == 0.8
        assert result.merged is False
        assert result.all_failed is False

    async def test_tavily_not_called_when_perplexity_passes(self):
        router, perplexity, tavily, _ = make_router(
            perplexity_conf=0.9,
            tavily_conf=0.0,
        )
        await router.fetch("test query")
        tavily.search.assert_not_called()

    async def test_exact_threshold_passes(self):
        router, _, _, _ = make_router(
            perplexity_conf=PERPLEXITY_CONFIDENCE_THRESHOLD,
            tavily_conf=0.0,
        )
        result = await router.fetch("test query")
        assert result.sources_used == ["perplexity"]


# ── Tests: Perplexity fails, Tavily passes ────────────────────────────────────

class TestTavilyPassesThreshold:
    async def test_returns_tavily_result(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.4,  # below 0.7
            tavily_conf=0.6,      # above 0.5
        )
        result = await router.fetch("test query")
        assert result.content == "tavily content"
        assert result.sources_used == ["tavily"]
        assert result.confidence == 0.6
        assert result.merged is False

    async def test_both_services_called(self):
        router, perplexity, tavily, _ = make_router(
            perplexity_conf=0.3,
            tavily_conf=0.7,
        )
        await router.fetch("test query")
        perplexity.search.assert_called_once()
        tavily.search.assert_called_once()

    async def test_firecrawl_not_called_when_tavily_passes(self):
        router, _, _, scraper = make_router(
            perplexity_conf=0.3,
            tavily_conf=0.6,
        )
        await router.fetch("test query", url="https://example.com")
        scraper.scrape.assert_not_called()

    async def test_exact_tavily_threshold_passes(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.3,
            tavily_conf=TAVILY_CONFIDENCE_THRESHOLD,
        )
        result = await router.fetch("test query")
        assert result.sources_used == ["tavily"]


# ── Tests: Both fail, Firecrawl invoked ──────────────────────────────────────

class TestBothFailFirecrawlMerge:
    async def test_merged_result_when_both_fail_with_url(self):
        router, _, _, scraper = make_router(
            perplexity_conf=0.3,
            tavily_conf=0.2,
            scraper_content="firecrawl content",
        )
        result = await router.fetch("test query", url="https://example.com")
        scraper.scrape.assert_called_once_with("https://example.com")
        assert result.merged is True
        assert result.all_failed is False
        assert "firecrawl content" in result.content

    async def test_merged_content_includes_all_sources(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.3,
            tavily_conf=0.2,
            scraper_content="scraped page",
        )
        result = await router.fetch("test query", url="https://example.com")
        assert "perplexity content" in result.content
        assert "tavily content" in result.content
        assert "scraped page" in result.content

    async def test_sources_used_lists_all_three(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.3,
            tavily_conf=0.2,
        )
        result = await router.fetch("test query", url="https://example.com")
        assert "perplexity" in result.sources_used
        assert "tavily" in result.sources_used
        assert "firecrawl" in result.sources_used

    async def test_merged_confidence_is_best_of_search_services(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.3,
            tavily_conf=0.4,  # higher, but both below threshold
        )
        result = await router.fetch("test query", url="https://example.com")
        assert result.confidence == 0.4  # max of (0.3, 0.4)


# ── Tests: All fail, no URL ───────────────────────────────────────────────────

class TestAllFailNoUrl:
    async def test_all_failed_when_no_url_and_both_below_threshold(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.1,
            tavily_conf=0.2,
        )
        result = await router.fetch("test query")  # no url
        assert result.all_failed is True
        assert result.content == ""
        assert result.confidence == 0.0
        assert result.merged is False

    async def test_sources_used_not_empty_on_all_failed(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.1,
            tavily_conf=0.2,
        )
        result = await router.fetch("test query")
        assert len(result.sources_used) > 0


# ── Tests: Network errors ─────────────────────────────────────────────────────

class TestNetworkErrors:
    async def test_perplexity_error_falls_through_to_tavily(self):
        router, _, tavily, _ = make_router(
            perplexity_conf=0.9,
            tavily_conf=0.7,  # tavily passes threshold
            perplexity_raises=ConnectionError("timeout"),
        )
        result = await router.fetch("test query")
        tavily.search.assert_called_once()
        assert result.sources_used == ["perplexity", "tavily"]

    async def test_both_services_error_with_url_returns_firecrawl_only(self):
        router, _, _, scraper = make_router(
            perplexity_conf=0.9,
            tavily_conf=0.9,
            scraper_content="only scraped content",
            perplexity_raises=ConnectionError("timeout"),
            tavily_raises=ConnectionError("timeout"),
        )
        result = await router.fetch("test query", url="https://example.com")
        scraper.scrape.assert_called_once()
        assert result.merged is True
        assert "only scraped content" in result.content

    async def test_all_tools_error_returns_all_failed(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.9,
            tavily_conf=0.9,
            perplexity_raises=ConnectionError("timeout"),
            tavily_raises=ConnectionError("timeout"),
            scraper_raises=ConnectionError("scrape failed"),
        )
        result = await router.fetch("test query", url="https://example.com")
        assert result.all_failed is True
        assert result.content == ""
        assert result.confidence == 0.0

    async def test_error_does_not_raise_exception(self):
        router, _, _, _ = make_router(
            perplexity_conf=0.9,
            tavily_conf=0.9,
            perplexity_raises=RuntimeError("unexpected"),
            tavily_raises=RuntimeError("unexpected"),
        )
        # Must not raise
        result = await router.fetch("test query")
        assert isinstance(result, ToolResult)


# ── Tests: ToolResult invariants ─────────────────────────────────────────────

class TestToolResultInvariants:
    def test_confidence_must_be_in_range(self):
        with pytest.raises(ValueError):
            ToolResult(content="x", sources_used=["p"], confidence=1.5)

    def test_confidence_below_zero_raises(self):
        with pytest.raises(ValueError):
            ToolResult(content="x", sources_used=["p"], confidence=-0.1)

    def test_all_failed_with_content_raises(self):
        with pytest.raises(ValueError):
            ToolResult(content="some content", sources_used=["p"],
                       confidence=0.0, all_failed=True)

    def test_all_failed_with_nonzero_confidence_raises(self):
        with pytest.raises(ValueError):
            ToolResult(content="", sources_used=["p"],
                       confidence=0.5, all_failed=True)

    def test_merged_and_all_failed_raises(self):
        with pytest.raises(ValueError):
            ToolResult(content="", sources_used=["p"],
                       confidence=0.0, merged=True, all_failed=True)

    def test_empty_sources_used_raises(self):
        with pytest.raises(ValueError):
            ToolResult(content="x", sources_used=[], confidence=0.5)

    def test_valid_all_failed_result(self):
        result = ToolResult(content="", sources_used=["perplexity"],
                            confidence=0.0, all_failed=True)
        assert result.all_failed is True
        assert result.content == ""

    def test_valid_merged_result(self):
        result = ToolResult(content="merged", sources_used=["p", "t"],
                            confidence=0.4, merged=True)
        assert result.merged is True
