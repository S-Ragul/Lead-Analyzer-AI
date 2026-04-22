from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class JDAnalysis:
    required_skills: list[str]
    seniority: str
    domain_area: str
    tech_stack: list[str]
    urgency_signals: list[str]
    has_urgency: bool
    raw_text: str
