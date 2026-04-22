"""
Unit tests for GapAnalyzer.analyze().

Covers:
  - All categories populated above threshold → no gaps
  - All categories None → all 8 are gaps
  - Categories below confidence threshold → treated as gaps
  - Categories exactly at threshold → NOT gaps (threshold is strict <)
  - Mixed: some None, some low, some good
  - Custom threshold override
  - Engagement history included in gap detection
"""

from __future__ import annotations

import pytest
from dataclasses import dataclass, field
from typing import Any

from src.application.pipelines.gap_analyzer import GapAnalyzer, CATEGORY_FIELDS
from src.domain.entities.intelligence_report import IntelligenceReport, ReportMetadata
from datetime import datetime, timezone


# ── Fake category VO ─────────────────────────────────────────────────────────

@dataclass
class FakeCategory:
    confidence: float


# ── Report factory ───────────────────────────────────────────────────────────

def make_report(**category_overrides) -> IntelligenceReport:
    """
    Build a minimal IntelligenceReport. By default all categories are None.
    Pass keyword args with category name → FakeCategory(confidence=x) or None.
    """
    defaults: dict[str, Any] = {c: None for c in CATEGORY_FIELDS}
    defaults.update(category_overrides)
    return IntelligenceReport(
        report_id="test-report",
        lead_id="test-lead",
        prospect_id=None,
        opportunity_id=None,
        company_info=defaults.get("company_info"),
        recent_activity=defaults.get("recent_activity"),
        competitive_context=defaults.get("competitive_context"),
        prospect_profile=defaults.get("prospect_profile"),
        personal_interests=defaults.get("personal_interests"),
        buying_signals=defaults.get("buying_signals"),
        decision_hierarchy=defaults.get("decision_hierarchy"),
        engagement_history=defaults.get("engagement_history"),
        opportunity_score=None,
        jd_analysis=None,
        metadata=ReportMetadata(
            sources_used=[],
            confidence=0.0,
            resolved_domain="example.com",
            cached=False,
            analyzed_at=datetime.now(timezone.utc),
        ),
    )


# ── Tests: all present and above threshold ───────────────────────────────────

class TestNoGaps:
    def test_all_above_threshold_returns_empty_list(self):
        report = make_report(**{
            c: FakeCategory(confidence=0.8) for c in CATEGORY_FIELDS
        })
        gaps = GapAnalyzer().analyze(report)
        assert gaps == []

    def test_exactly_at_threshold_is_not_a_gap(self):
        # Threshold default is 0.5; confidence == 0.5 is NOT a gap
        report = make_report(**{
            c: FakeCategory(confidence=0.5) for c in CATEGORY_FIELDS
        })
        gaps = GapAnalyzer().analyze(report)
        assert gaps == []

    def test_confidence_1_0_is_not_a_gap(self):
        report = make_report(**{
            c: FakeCategory(confidence=1.0) for c in CATEGORY_FIELDS
        })
        gaps = GapAnalyzer().analyze(report)
        assert gaps == []


# ── Tests: all missing ────────────────────────────────────────────────────────

class TestAllMissing:
    def test_all_none_returns_all_eight_gaps(self):
        report = make_report()  # all None by default
        gaps = GapAnalyzer().analyze(report)
        assert set(gaps) == set(CATEGORY_FIELDS)
        assert len(gaps) == len(CATEGORY_FIELDS)

    def test_all_gaps_includes_engagement_history(self):
        report = make_report()
        gaps = GapAnalyzer().analyze(report)
        assert "engagement_history" in gaps


# ── Tests: below threshold ────────────────────────────────────────────────────

class TestBelowThreshold:
    def test_confidence_just_below_threshold_is_a_gap(self):
        report = make_report(company_info=FakeCategory(confidence=0.49))
        gaps = GapAnalyzer().analyze(report)
        assert "company_info" in gaps

    def test_confidence_zero_is_a_gap(self):
        report = make_report(buying_signals=FakeCategory(confidence=0.0))
        gaps = GapAnalyzer().analyze(report)
        assert "buying_signals" in gaps

    def test_non_gap_categories_not_in_list(self):
        report = make_report(
            company_info=FakeCategory(confidence=0.9),   # fine
            buying_signals=FakeCategory(confidence=0.1), # gap
        )
        gaps = GapAnalyzer().analyze(report)
        assert "buying_signals" in gaps
        assert "company_info" not in gaps


# ── Tests: mixed scenarios ────────────────────────────────────────────────────

class TestMixedScenarios:
    def test_partial_gaps(self):
        report = make_report(
            company_info=FakeCategory(confidence=0.8),
            recent_activity=FakeCategory(confidence=0.3),   # gap
            competitive_context=None,                        # gap
            prospect_profile=FakeCategory(confidence=0.9),
            personal_interests=FakeCategory(confidence=0.6),
            buying_signals=FakeCategory(confidence=0.49),    # gap (< 0.5)
            decision_hierarchy=FakeCategory(confidence=0.7),
            engagement_history=None,                         # gap
        )
        gaps = GapAnalyzer().analyze(report)
        assert set(gaps) == {
            "recent_activity", "competitive_context",
            "buying_signals", "engagement_history",
        }

    def test_only_one_gap(self):
        overrides = {c: FakeCategory(confidence=0.8) for c in CATEGORY_FIELDS}
        overrides["decision_hierarchy"] = FakeCategory(confidence=0.1)
        report = make_report(**overrides)
        gaps = GapAnalyzer().analyze(report)
        assert gaps == ["decision_hierarchy"]

    def test_category_without_confidence_attribute_not_in_gaps(self):
        # A VO that has no .confidence attribute should not be treated as a gap
        @dataclass
        class NoConfidenceVO:
            data: str = "some data"

        report = make_report(company_info=NoConfidenceVO())
        gaps = GapAnalyzer().analyze(report)
        assert "company_info" not in gaps


# ── Tests: custom threshold ───────────────────────────────────────────────────

class TestCustomThreshold:
    def test_higher_threshold_catches_more_gaps(self):
        report = make_report(**{
            c: FakeCategory(confidence=0.6) for c in CATEGORY_FIELDS
        })
        # Default threshold 0.5: no gaps (0.6 >= 0.5)
        gaps_default = GapAnalyzer(threshold=0.5).analyze(report)
        assert gaps_default == []

        # Higher threshold 0.8: all are gaps (0.6 < 0.8)
        gaps_strict = GapAnalyzer(threshold=0.8).analyze(report)
        assert len(gaps_strict) == len(CATEGORY_FIELDS)

    def test_zero_threshold_never_gaps_on_present_categories(self):
        report = make_report(**{
            c: FakeCategory(confidence=0.0) for c in CATEGORY_FIELDS
        })
        gaps = GapAnalyzer(threshold=0.0).analyze(report)
        assert gaps == []  # 0.0 is not < 0.0

    def test_threshold_one_means_everything_is_a_gap_unless_perfect(self):
        report = make_report(**{
            c: FakeCategory(confidence=0.99) for c in CATEGORY_FIELDS
        })
        gaps = GapAnalyzer(threshold=1.0).analyze(report)
        assert set(gaps) == set(CATEGORY_FIELDS)


# ── Tests: CATEGORY_FIELDS completeness ──────────────────────────────────────

class TestCategoryFieldsList:
    def test_all_eight_expected_categories_present(self):
        expected = {
            "company_info", "recent_activity", "competitive_context",
            "prospect_profile", "personal_interests", "buying_signals",
            "decision_hierarchy", "engagement_history",
        }
        assert set(CATEGORY_FIELDS) == expected

    def test_no_duplicate_fields(self):
        assert len(CATEGORY_FIELDS) == len(set(CATEGORY_FIELDS))
