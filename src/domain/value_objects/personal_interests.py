from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PersonalInterests:
    speaking_topics: list[str]
    publications: list[str]
    community_involvement: list[str]
    social_causes: list[str]
    hobbies_inferred: list[str]
    field_sources: dict = field(default_factory=dict)
    confidence: float = 0.0
