from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DecisionHierarchy:
    ceo: str | None
    cto: str | None
    cfo: str | None
    vp_engineering: str | None
    budget_owners: list[str]
    decision_process: str | None
    committee_buying: bool
    c_suite_change_recent: bool
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
