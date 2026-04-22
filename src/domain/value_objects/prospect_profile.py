from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProspectProfileVO:
    full_name: str | None
    current_title: str | None
    seniority_level: str | None
    department: str | None
    years_at_company: int | None
    career_summary: str | None
    linkedin_url: str | None
    education: list[str]
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
