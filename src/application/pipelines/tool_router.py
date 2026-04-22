"""
ToolRouter — Deterministic fallback pipeline for external research tools.

Execution order:
    Perplexity Sonar  → confidence >= 0.7  → use result
                      → confidence <  0.7  → try Tavily
                                           → confidence >= 0.5  → use result
                                           → confidence <  0.5  → try Firecrawl
                                                                → merge all available

The router is confidence-driven, not exception-driven. A tool that returns a
response but with low confidence triggers the fallback — not just network errors.
Network errors and timeouts cause an immediate fallback skip to the next tool.

All agents call ``ToolRouter.fetch(query, url=None) -> ToolResult`` and receive
a single unified result regardless of which tools were invoked internally.

This file lives in the application layer. It depends only on domain interfaces
(ISearchService, IScrapingService) and the ToolResult dataclass defined here.
It must NOT import any infrastructure modules directly.

Confidence Calculation Specification
=====================================

Perplexity (threshold = 0.7)
------------------------------
Perplexity Sonar returns free-text content. Confidence is calculated as the
ratio of populated "business signal fields" found in the response text.

Business signal fields checked (14 total):
    1.  industry          — any industry/sector keyword present
    2.  employee_count    — any headcount / employees number present
    3.  revenue           — any revenue / ARR / MRR figure present
    4.  funding_stage     — Series A/B/C, Seed, IPO, bootstrapped, etc.
    5.  total_funding     — a specific dollar funding amount present
    6.  products          — product or service names mentioned
    7.  headquarters      — city, country, or HQ location mentioned
    8.  founded_year      — founding year or "founded in YYYY" present
    9.  tech_stack        — any technology, framework, or platform mentioned
    10. competitors       — any competitor or market context mentioned
    11. recent_activity   — any news, launch, expansion, or acquisition mentioned
    12. hiring_signals    — any job openings, hiring plans, or headcount growth
    13. decision_makers   — any C-suite name, title (CEO/CTO/CFO/VP), or org signal
    14. contact_info      — any email domain, LinkedIn URL, or phone present

Formula:
    confidence = count(populated fields) / 14

A field is "populated" if the response text contains at least one non-empty
signal match for that field (keyword search or regex pattern match).

Example: response contains industry + employee_count + products + headquarters
    → 4 / 14 = 0.286 → below 0.7 threshold → fall through to Tavily

Tavily (threshold = 0.5)
--------------------------
Tavily returns structured search results (list of result objects, each with
url, title, content, score). Confidence is calculated differently because
Tavily provides an explicit relevance score per result.

Fields checked (10 total):
    1.  industry
    2.  employee_count
    3.  revenue
    4.  funding_stage
    5.  products
    6.  headquarters
    7.  tech_stack
    8.  competitors
    9.  recent_activity
    10. hiring_signals

Formula:
    raw_field_confidence = count(populated fields) / 10
    tavily_score_bonus   = mean(result.score for result in results[:3])
                           clamped to [0.0, 0.3]
    confidence = min(1.0, raw_field_confidence * 0.7 + tavily_score_bonus)

The Tavily score bonus rewards cases where Tavily's own relevance scoring is
high even if field extraction is incomplete (e.g. niche companies with sparse
web presence where any relevant result is valuable).

Firecrawl (no threshold — always a fallback merge)
---------------------------------------------------
Firecrawl is a direct scraping tool. It does not participate in the confidence
gate. It is always invoked when both Perplexity and Tavily fall below threshold.
Its content is merged with whatever partial results the earlier tools returned.

The merged ToolResult:
    - content: concatenation of all available content (Perplexity + Tavily + Firecrawl)
    - sources_used: list of all tools that were called, e.g. ["perplexity", "tavily", "firecrawl"]
    - confidence: best confidence achieved across all tools (not the merged confidence)
    - merged: True

When ALL tools fail (network errors, empty responses, no URL for Firecrawl):
    The router returns a ToolResult with:
        content        = ""
        sources_used   = [list of all tools attempted]
        confidence     = 0.0
        merged         = False
        all_failed     = True
    The agent receiving this result must handle it gracefully by marking the
    category confidence as 0.0 and the category value object as None. The
    orchestrator persist_node will store the partial report. The gap_analyzer
    in Stage 2 will pick up the missing category for re-enrichment.
    The router itself MUST NOT raise an exception when all tools fail — it
    always returns a ToolResult.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from src.domain.interfaces.services.search_service import ISearchService, SourceCitation
from src.domain.interfaces.services.scraping_service import IScrapingService

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# URL normalisation + citation deduplication helpers
# ---------------------------------------------------------------------------

def _normalize_url(url: str) -> str:
    return url.rstrip("/").lower()


def _deduplicate_citations(citations: list) -> list:
    seen = {}
    for c in citations:
        key = _normalize_url(c.url)
        if key not in seen or c.relevance_score > seen[key].relevance_score:
            seen[key] = c
    return list(seen.values())


# ---------------------------------------------------------------------------
# ToolResult dataclass
# ---------------------------------------------------------------------------

@dataclass
class ToolResult:
    """
    Unified result returned by ToolRouter.fetch() regardless of which
    underlying tools were invoked.

    Fields:
        content (str):
            The research content to be passed to the agent LLM. May be the
            raw response from a single tool or a concatenated merge of multiple
            tools. Empty string if all tools failed.

        sources_used (list[str]):
            Ordered list of tool names that were called during this fetch,
            regardless of whether they passed the confidence threshold.
            Values are tool name strings: "perplexity", "tavily", "firecrawl".
            Example: ["perplexity", "tavily"] means Perplexity was tried but
            fell below threshold, then Tavily was tried and passed.

        confidence (float):
            The confidence score of the result ultimately used (or the highest
            confidence achieved if merged=True). Range: 0.0–1.0.
            - For a single-tool result: the computed confidence for that tool.
            - For a merged result: the maximum confidence across all tools.
            - For an all-failed result: 0.0.

        merged (bool):
            True if content was assembled from multiple tools (all tools were
            tried and all fell below threshold; content is their concatenation).
            False if a single tool passed the confidence threshold and was used.

        all_failed (bool):
            True if every tool either errored out or returned empty content.
            When True, content is "" and confidence is 0.0.
            Agents MUST check this flag and handle the empty result.

        tool_confidences (dict[str, float]):
            Per-tool confidence scores for observability and debugging.
            Keys match sources_used entries. Populated even for tools that
            fell below threshold. Example:
                {"perplexity": 0.43, "tavily": 0.38, "firecrawl": 0.0}
            Not populated for tools that raised network errors (they are
            omitted from this dict but still appear in sources_used).

    Constraints:
        - confidence is always in [0.0, 1.0].
        - sources_used is never empty (at least one tool is always attempted).
        - merged=True implies all_failed=False.
        - all_failed=True implies content="" and confidence=0.0.
    """

    content: str
    sources_used: list[str]
    confidence: float
    merged: bool = False
    all_failed: bool = False
    tool_confidences: dict[str, float] = field(default_factory=dict)
    citations: list[SourceCitation] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(
                f"ToolResult.confidence must be in [0.0, 1.0], got {self.confidence}"
            )
        if self.all_failed and self.content:
            raise ValueError(
                "ToolResult.all_failed=True but content is non-empty. "
                "Set content='' when all tools fail."
            )
        if self.all_failed and self.confidence != 0.0:
            raise ValueError(
                "ToolResult.all_failed=True but confidence != 0.0. "
                "Set confidence=0.0 when all tools fail."
            )
        if self.merged and self.all_failed:
            raise ValueError(
                "ToolResult cannot have both merged=True and all_failed=True."
            )
        if not self.sources_used:
            raise ValueError(
                "ToolResult.sources_used must not be empty. "
                "At least one tool must be attempted."
            )


# ---------------------------------------------------------------------------
# Confidence threshold constants
# ---------------------------------------------------------------------------

PERPLEXITY_CONFIDENCE_THRESHOLD: float = 0.7
"""
Minimum confidence required to accept a Perplexity response.
If computed confidence < 0.7, the router falls through to Tavily.
"""

TAVILY_CONFIDENCE_THRESHOLD: float = 0.5
"""
Minimum confidence required to accept a Tavily response.
If computed confidence < 0.5, the router falls through to Firecrawl.
"""

# Number of business signal fields used in Perplexity confidence calculation.
PERPLEXITY_TOTAL_FIELDS: int = 14

# Number of business signal fields used in Tavily confidence calculation.
TAVILY_TOTAL_FIELDS: int = 10

# Maximum bonus contribution from Tavily's own relevance scores.
TAVILY_SCORE_BONUS_MAX: float = 0.3

# Weight of field-based confidence in the Tavily formula.
TAVILY_FIELD_WEIGHT: float = 0.7

# Number of top Tavily results whose scores are averaged for the bonus.
TAVILY_SCORE_BONUS_TOP_N: int = 3


# ---------------------------------------------------------------------------
# ToolRouter class
# ---------------------------------------------------------------------------

class ToolRouter:
    """
    Deterministic confidence-driven fallback router for external research tools.

    Execution order:
        1. Iterate through search_services in order (Perplexity → Tavily).
           Return immediately if a service meets its confidence threshold.
        2. If all search services fall below threshold, try Firecrawl (if URL provided).
        3. Merge all available content and return a merged ToolResult.
        4. If all tools fail (network errors + empty responses), return all_failed=True.

    Network errors cause an immediate skip to the next service — they do NOT
    raise exceptions. The router always returns a ToolResult.
    """

    def __init__(
        self,
        search_services: list[ISearchService],
        scraping_service: IScrapingService,
    ) -> None:
        # search_services[0] = Perplexity, search_services[1] = Tavily
        self._search_services = search_services
        self._scraping_service = scraping_service

    async def fetch(self, query: str, url: str | None = None) -> ToolResult:
        """
        Fetch research content for the given query, applying the confidence-driven
        fallback chain. Optionally scrape a direct URL via Firecrawl.

        Args:
            query: Search query string.
            url:   Optional company URL for Firecrawl scraping. Only used when all
                   search services fall below threshold.

        Returns:
            ToolResult with unified content, sources_used, confidence, and flags.
            Never raises an exception — all failures are captured in all_failed=True.
        """
        all_results = []
        all_sources = []
        tool_confidences = {}
        all_citations: list = []

        for service in self._search_services:
            try:
                logger.info(f"[tool_router] Trying {service.name} | query: '{query[:60]}'")
                result = await service.search(query)
                all_citations.extend(result.citations)
                all_sources.append(service.name)
                tool_confidences[service.name] = result.confidence
                if result.confidence >= service.confidence_threshold:
                    logger.info(
                        f"[tool_router] {service.name} PASSED "
                        f"(confidence={result.confidence:.2f} >= threshold={service.confidence_threshold})"
                    )
                    return ToolResult(
                        content=result.content,
                        sources_used=[service.name],
                        confidence=result.confidence,
                        merged=False,
                        all_failed=False,
                        tool_confidences={service.name: result.confidence},
                        citations=_deduplicate_citations(result.citations),
                    )
                logger.info(
                    f"[tool_router] {service.name} LOW confidence "
                    f"({result.confidence:.2f} < {service.confidence_threshold}) — falling through"
                )
                all_results.append(result)
            except Exception as e:
                logger.warning(
                    f"Tool {service.name} failed for query '{query[:50]}': {e}"
                )
                all_sources.append(service.name)

        # All search services fell below threshold — try Firecrawl if URL provided
        firecrawl_content = ""
        if url:
            try:
                logger.info(f"[tool_router] Trying firecrawl | url: {url}")
                scraped = await self._scraping_service.scrape(url)
                firecrawl_content = scraped.markdown_content
                all_sources.append("firecrawl")
                tool_confidences["firecrawl"] = 0.0  # Firecrawl has no confidence score
                all_citations.append(SourceCitation(url=url, tool="firecrawl", relevance_score=0.0))
                logger.info(f"[tool_router] firecrawl scraped {len(firecrawl_content)} chars")
            except Exception as e:
                logger.warning(f"Firecrawl failed for url '{url}': {e}")
                all_sources.append("firecrawl")

        # Merge all available content
        content_parts = [r.content for r in all_results if r.content]
        if firecrawl_content:
            content_parts.append(firecrawl_content)

        if not content_parts:
            logger.warning(f"[tool_router] ALL tools failed for query '{query[:60]}'")
            return ToolResult(
                content="",
                sources_used=all_sources or ["perplexity"],
                confidence=0.0,
                merged=False,
                all_failed=True,
                tool_confidences=tool_confidences,
                citations=[],
            )

        best_confidence = max((r.confidence for r in all_results), default=0.0)
        logger.info(
            f"[tool_router] Merged result from {all_sources} | best_confidence={best_confidence:.2f}"
        )
        return ToolResult(
            content="\n\n---\n\n".join(content_parts),
            sources_used=all_sources,
            confidence=best_confidence,
            merged=True,
            all_failed=False,
            tool_confidences=tool_confidences,
            citations=_deduplicate_citations(all_citations),
        )
