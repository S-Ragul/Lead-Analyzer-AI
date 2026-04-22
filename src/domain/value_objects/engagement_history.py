from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class EngagementHistory:
    past_interactions: list[dict]
    last_contact_date: str | None
    interaction_count: int
    overall_sentiment: str
    key_themes: list[str]
    retrieved_doc_count: int
    confidence: float
