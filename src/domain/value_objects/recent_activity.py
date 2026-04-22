from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RecentActivity:
    recent_hires: list[str]
    product_launches: list[str]
    expansions: list[str]
    press_mentions: list[str]
    job_openings_count: int | None
    last_funding_date: str | None
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
