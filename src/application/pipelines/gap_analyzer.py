from __future__ import annotations
from src.domain.entities.intelligence_report import IntelligenceReport


CATEGORY_FIELDS = [
    "company_info",
    "recent_activity",
    "competitive_context",
    "prospect_profile",
    "personal_interests",
    "buying_signals",
    "decision_hierarchy",
    "engagement_history",
]


class GapAnalyzer:
    """
    Identifies missing or low-confidence intelligence categories in a completed
    IntelligenceReport. Used by Stage 2 to determine which categories need
    re-enrichment.

    A category is considered a gap if:
        - The field is None on the report (not populated), or
        - The category VO has a `confidence` attribute below the configured threshold.
    """

    def __init__(self, threshold: float = 0.5) -> None:
        self._threshold = threshold

    def analyze(self, report: IntelligenceReport) -> list[str]:
        """
        Return a list of category field names that are missing or under-threshold.

        Args:
            report: A completed IntelligenceReport from Stage 1.

        Returns:
            List of category names (strings) that are gaps, e.g.
            ["personal_interests", "engagement_history"].
            Empty list means all categories are populated above threshold.
        """
        gaps = []
        for field_name in CATEGORY_FIELDS:
            category = getattr(report, field_name, None)
            if category is None:
                gaps.append(field_name)
            elif hasattr(category, "confidence") and category.confidence < self._threshold:
                gaps.append(field_name)
        return gaps
