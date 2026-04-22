from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CompetitiveContext:
    main_competitors: list[str]
    market_position: str | None
    industry_trends: list[str]
    differentiation: list[str]
    market_size_estimate: str | None
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
