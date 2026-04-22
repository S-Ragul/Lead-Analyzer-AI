from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class SourceCitation:
    url: str
    title: str | None = None
    tool: str = ""           # "perplexity" | "tavily" | "firecrawl"
    relevance_score: float = 0.0
    snippet: str | None = None


@dataclass
class SearchResult:
    content: str
    source_url: str
    confidence: float
    metadata: dict
    citations: list[SourceCitation] = field(default_factory=list)


class ISearchService(ABC):
    @abstractmethod
    async def search(self, query: str) -> SearchResult: ...

    @property
    @abstractmethod
    def confidence_threshold(self) -> float: ...

    @property
    @abstractmethod
    def name(self) -> str: ...
