from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class BuyingSignal:
    has_recent_funding: bool
    funding_amount: str | None
    has_hiring_spree: bool
    open_roles_count: int | None
    has_crm_job_opening: bool
    has_expansion: bool
    pain_points: list[str]
    urgency_level: str
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
