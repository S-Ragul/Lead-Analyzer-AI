from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx

from src.domain.interfaces.services.search_service import ISearchService, SearchResult, SourceCitation


def _is_safe_url(url: str) -> bool:
    """Return True only when *url* uses the http or https scheme.

    Tavily returns indexed search results whose URLs come from external web
    pages.  A URL with a ``javascript:`` or ``data:`` scheme must be discarded
    before the citation is stored, because it would later be rendered as an
    ``<a href>`` in the React frontend and could execute code on click.
    """
    try:
        scheme = urlparse(url).scheme.lower()
        return scheme in ("http", "https")
    except Exception:
        return False

_TAVILY_API_URL = "https://api.tavily.com/search"

# 10 business signal patterns for Tavily field-based confidence
_SIGNAL_PATTERNS: list[str] = [
    r"\bindustry\b|\bsector\b|\bvertical\b",
    r"\bemployee[s]?\b|\bheadcount\b|\bstaff\b|\bworkforce\b",
    r"\brevenue\b|\bARR\b|\bMRR\b|\bannual recurring\b",
    r"\bseries [ABCDE]\b|\bseed\b|\bIPO\b|\bbootstrapped\b",
    r"\bproduct[s]?\b|\bservice[s]?\b|\bplatform\b|\bsolution[s]?\b",
    r"\bheadquarter[s]?\b|\bHQ\b|\bbased in\b|\blocated in\b",
    r"\bpython\b|\breact\b|\baws\b|\bkubernetes\b|\bsalesforce\b|\btech stack\b",
    r"\bcompetitor[s]?\b|\brival[s]?\b|\balternative[s]?\b",
    r"\blaunched\b|\bacquired\b|\bexpanded\b|\bannounced\b",
    r"\bhiring\b|\bjob opening[s]?\b|\bopen role[s]?\b|\brecruitment\b",
]

_TAVILY_TOTAL_FIELDS = 10
_TAVILY_FIELD_WEIGHT = 0.7
_TAVILY_SCORE_BONUS_MAX = 0.3
_TAVILY_SCORE_BONUS_TOP_N = 3


def _compute_confidence(combined_content: str, results: list[dict]) -> float:
    """Compute confidence per Tavily formula: field_weight * field_ratio + score_bonus."""
    lower_content = combined_content.lower()
    matched = sum(
        1 for pattern in _SIGNAL_PATTERNS if re.search(pattern, lower_content, re.IGNORECASE)
    )
    raw_field_confidence = matched / _TAVILY_TOTAL_FIELDS

    top_scores = [r.get("score", 0.0) for r in results[:_TAVILY_SCORE_BONUS_TOP_N] if r.get("score")]
    score_bonus = (sum(top_scores) / len(top_scores)) if top_scores else 0.0
    score_bonus = min(score_bonus, _TAVILY_SCORE_BONUS_MAX)

    return min(1.0, raw_field_confidence * _TAVILY_FIELD_WEIGHT + score_bonus)


class TavilyService(ISearchService):
    """ISearchService implementation backed by the Tavily Search API."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def search(self, query: str) -> SearchResult:
        payload = {
            "api_key": self._api_key,
            "query": query,
            "search_depth": "advanced",
            "include_answer": True,
            "include_raw_content": False,
            "max_results": 10,
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                _TAVILY_API_URL,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        results: list[dict] = data.get("results", [])
        answer: str = data.get("answer", "")

        # Combine answer + all result content for field extraction
        combined_parts = [answer] if answer else []
        combined_parts.extend(r.get("content", "") for r in results)
        combined_content = "\n\n".join(p for p in combined_parts if p)

        confidence = _compute_confidence(combined_content, results)

        # Best source URL: top-scoring result
        source_url = results[0].get("url", _TAVILY_API_URL) if results else _TAVILY_API_URL

        source_citations = [
            SourceCitation(
                url=r.get("url", ""),
                title=r.get("title"),
                tool="tavily",
                relevance_score=float(r.get("score") or 0.0),
                snippet=(r.get("content") or "")[:200] if r.get("content") else None,
            )
            for r in results
            if r.get("url") and _is_safe_url(r["url"])
        ]

        return SearchResult(
            content=combined_content,
            source_url=source_url,
            confidence=confidence,
            metadata={
                "answer": answer,
                "results_count": len(results),
                "results": [
                    {"url": r.get("url"), "title": r.get("title"), "score": r.get("score")}
                    for r in results
                ],
            },
            citations=source_citations,
        )

    @property
    def confidence_threshold(self) -> float:
        return 0.5

    @property
    def name(self) -> str:
        return "tavily"
