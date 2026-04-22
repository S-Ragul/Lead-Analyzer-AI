from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx

from src.domain.interfaces.services.search_service import ISearchService, SearchResult, SourceCitation


def _is_safe_url(url: str) -> bool:
    """Return True only when *url* uses the http or https scheme.

    Citation URLs originate from Perplexity's AI-synthesised response and must
    be validated before storage.  A malicious or hallucinated URL with a
    ``javascript:`` or ``data:`` scheme would otherwise be stored in PostgreSQL
    and later rendered as an ``<a href>`` in the React frontend where clicking
    it could execute arbitrary code.
    """
    try:
        scheme = urlparse(url).scheme.lower()
        return scheme in ("http", "https")
    except Exception:
        return False

# 14 business signal patterns — each entry is checked against the response text
_SIGNAL_PATTERNS: list[str] = [
    r"\bindustry\b|\bsector\b|\bvertical\b",
    r"\bemployee[s]?\b|\bheadcount\b|\bstaff\b|\bworkforce\b|\bpeople\b",
    r"\brevenue\b|\bARR\b|\bMRR\b|\bannual recurring\b",
    r"\bseries [ABCDE]\b|\bseed\b|\bIPO\b|\bbootstrapped\b|\bpre-seed\b",
    r"\$[\d,.]+[MB]?\s*(million|billion|M|B)?\s*(funding|raised|investment)",
    r"\bproduct[s]?\b|\bservice[s]?\b|\bplatform\b|\bsolution[s]?\b|\bsoftware\b",
    r"\bheadquarter[s]?\b|\bHQ\b|\boffice\b|\bbased in\b|\blocated in\b",
    r"\bfounded\b|\bestablished\b|\bincepted\b|\b(19|20)\d{2}\b",
    r"\bpython\b|\breact\b|\baws\b|\bkubernetes\b|\bsalesforce\b|\btech stack\b|\bframework\b",
    r"\bcompetitor[s]?\b|\bmarket\b|\brival[s]?\b|\balternative[s]?\b",
    r"\blaunched\b|\bacquired\b|\bexpanded\b|\bexpansion\b|\bannounced\b",
    r"\bhiring\b|\bjob opening[s]?\b|\bopen role[s]?\b|\brecruitment\b|\bheadcount growth\b",
    r"\bCEO\b|\bCTO\b|\bCFO\b|\bVP\b|\bvice president\b|\bchief\b|\bdirector\b",
    r"\bemail\b|\blinkedin\b|\bcontact\b|\bphone\b|\breach out\b",
]

_PERPLEXITY_API_URL = "https://api.perplexity.ai/chat/completions"
_PERPLEXITY_MODEL = "llama-3.1-sonar-large-128k-online"


def _compute_confidence(content: str) -> float:
    """Compute confidence score as ratio of populated business signal fields (14 total)."""
    lower_content = content.lower()
    matched = sum(
        1 for pattern in _SIGNAL_PATTERNS if re.search(pattern, lower_content, re.IGNORECASE)
    )
    return matched / len(_SIGNAL_PATTERNS)


class PerplexityService(ISearchService):
    """ISearchService implementation backed by the Perplexity Sonar API."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def search(self, query: str) -> SearchResult:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": _PERPLEXITY_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a business intelligence research assistant. "
                        "Provide detailed, factual information about the queried company or topic."
                    ),
                },
                {"role": "user", "content": query},
            ],
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                _PERPLEXITY_API_URL,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        content: str = ""
        if data.get("choices"):
            content = data["choices"][0].get("message", {}).get("content", "")

        confidence = _compute_confidence(content)

        # Extract citations as source_url when available
        citations = data.get("citations", [])
        source_url = citations[0] if citations else _PERPLEXITY_API_URL

        source_citations = [
            SourceCitation(url=url, tool="perplexity", relevance_score=confidence)
            for url in citations
            if isinstance(url, str) and url.strip() and _is_safe_url(url)
        ]

        return SearchResult(
            content=content,
            source_url=source_url,
            confidence=confidence,
            metadata={
                "model": _PERPLEXITY_MODEL,
                "citations": citations,
                "usage": data.get("usage", {}),
            },
            citations=source_citations,
        )

    @property
    def confidence_threshold(self) -> float:
        return 0.7

    @property
    def name(self) -> str:
        return "perplexity"
