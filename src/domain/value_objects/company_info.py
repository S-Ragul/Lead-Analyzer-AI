from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CompanyInfo:
    name: str | None
    domain: str | None
    industry: str | None
    employee_count_range: str | None
    estimated_revenue: str | None
    funding_stage: str | None
    total_funding: str | None
    headquarters: str | None
    founded_year: int | None
    products_services: list[str]
    tech_stack: list[str]
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
