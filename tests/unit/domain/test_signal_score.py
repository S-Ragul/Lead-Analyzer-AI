"""
Unit tests for SignalScore.compute().

Covers:
  - All signals present → raw=115, normalized=100
  - No signals → raw=0, normalized=0
  - Each signal in isolation (weight verification)
  - Partial combinations
  - None inputs for any parameter
  - Normalization capping at 100
  - Breakdown dict accuracy
"""

from __future__ import annotations

import pytest
from dataclasses import dataclass

from src.domain.value_objects.signal_score import SignalScore


# ── Lightweight fakes (no dataclass overhead, no domain imports) ──────────────

@dataclass
class FakeBuyingSignals:
    has_recent_funding: bool = False
    has_crm_job_opening: bool = False
    has_hiring_spree: bool = False
    has_expansion: bool = False


@dataclass
class FakeJDAnalysis:
    has_urgency: bool = False


@dataclass
class FakeDecisionHierarchy:
    c_suite_change_recent: bool = False


@dataclass
class FakeRecentActivity:
    pass  # currently unused in compute() but required by signature


# ── Helper ────────────────────────────────────────────────────────────────────

def compute(
    funding=False,
    crm_job=False,
    hiring=False,
    expansion=False,
    jd_urgency=False,
    csuite=False,
) -> SignalScore:
    return SignalScore.compute(
        buying_signals=FakeBuyingSignals(
            has_recent_funding=funding,
            has_crm_job_opening=crm_job,
            has_hiring_spree=hiring,
            has_expansion=expansion,
        ),
        jd_analysis=FakeJDAnalysis(has_urgency=jd_urgency),
        decision_hierarchy=FakeDecisionHierarchy(c_suite_change_recent=csuite),
        recent_activity=FakeRecentActivity(),
    )


# ── Tests: individual signal weights ─────────────────────────────────────────

class TestIndividualSignalWeights:
    def test_funding_adds_30(self):
        score = compute(funding=True)
        assert score.raw_score == 30
        assert score.breakdown == {"recent_funding": 30}

    def test_crm_job_adds_25(self):
        score = compute(crm_job=True)
        assert score.raw_score == 25
        assert score.breakdown == {"crm_job": 25}

    def test_hiring_spree_adds_20(self):
        score = compute(hiring=True)
        assert score.raw_score == 20
        assert score.breakdown == {"hiring_spree": 20}

    def test_expansion_adds_15(self):
        score = compute(expansion=True)
        assert score.raw_score == 15
        assert score.breakdown == {"expansion": 15}

    def test_jd_urgency_adds_15(self):
        score = compute(jd_urgency=True)
        assert score.raw_score == 15
        assert score.breakdown == {"jd_urgency": 15}

    def test_csuite_change_adds_10(self):
        score = compute(csuite=True)
        assert score.raw_score == 10
        assert score.breakdown == {"csuite_change": 10}


# ── Tests: all signals present ────────────────────────────────────────────────

class TestAllSignals:
    def test_all_signals_raw_equals_max_raw(self):
        score = compute(funding=True, crm_job=True, hiring=True,
                        expansion=True, jd_urgency=True, csuite=True)
        assert score.raw_score == SignalScore.MAX_RAW

    def test_all_signals_normalized_is_100(self):
        score = compute(funding=True, crm_job=True, hiring=True,
                        expansion=True, jd_urgency=True, csuite=True)
        assert score.normalized_score == 100

    def test_all_signals_breakdown_has_six_keys(self):
        score = compute(funding=True, crm_job=True, hiring=True,
                        expansion=True, jd_urgency=True, csuite=True)
        assert len(score.breakdown) == 6

    def test_all_signals_breakdown_values_sum_to_max_raw(self):
        score = compute(funding=True, crm_job=True, hiring=True,
                        expansion=True, jd_urgency=True, csuite=True)
        assert sum(score.breakdown.values()) == SignalScore.MAX_RAW


# ── Tests: no signals ────────────────────────────────────────────────────────

class TestNoSignals:
    def test_no_signals_raw_is_zero(self):
        score = compute()
        assert score.raw_score == 0

    def test_no_signals_normalized_is_zero(self):
        score = compute()
        assert score.normalized_score == 0

    def test_no_signals_breakdown_is_empty(self):
        score = compute()
        assert score.breakdown == {}


# ── Tests: partial combinations ───────────────────────────────────────────────

class TestPartialCombinations:
    def test_funding_plus_crm_job(self):
        score = compute(funding=True, crm_job=True)
        assert score.raw_score == 55  # 30 + 25
        assert "recent_funding" in score.breakdown
        assert "crm_job" in score.breakdown

    def test_high_urgency_combo_funding_crm_hiring(self):
        # Classic "hot lead" signal combination
        score = compute(funding=True, crm_job=True, hiring=True)
        assert score.raw_score == 75  # 30 + 25 + 20
        expected_normalized = min(100, int(75 * 100 / SignalScore.MAX_RAW))
        assert score.normalized_score == expected_normalized

    def test_jd_and_csuite_only(self):
        score = compute(jd_urgency=True, csuite=True)
        assert score.raw_score == 25  # 15 + 10
        assert "jd_urgency" in score.breakdown
        assert "csuite_change" in score.breakdown


# ── Tests: normalization ──────────────────────────────────────────────────────

class TestNormalization:
    def test_normalized_score_never_exceeds_100(self):
        # Even if raw somehow exceeds MAX_RAW (defensive)
        score = compute(funding=True, crm_job=True, hiring=True,
                        expansion=True, jd_urgency=True, csuite=True)
        assert score.normalized_score <= 100

    def test_normalized_score_is_integer(self):
        score = compute(funding=True, crm_job=True)
        assert isinstance(score.normalized_score, int)

    def test_normalized_formula(self):
        # normalized = min(100, int(raw * 100 / MAX_RAW))
        score = compute(funding=True)  # raw = 30
        expected = min(100, int(30 * 100 / SignalScore.MAX_RAW))
        assert score.normalized_score == expected

    def test_max_raw_constant_matches_sum_of_weights(self):
        # If this fails, MAX_RAW is out of sync with the actual weights
        assert SignalScore.MAX_RAW == 30 + 25 + 20 + 15 + 15 + 10


# ── Tests: None inputs ────────────────────────────────────────────────────────

class TestNoneInputs:
    def test_none_buying_signals_returns_zero(self):
        score = SignalScore.compute(
            buying_signals=None,
            jd_analysis=None,
            decision_hierarchy=None,
            recent_activity=None,
        )
        assert score.raw_score == 0
        assert score.normalized_score == 0

    def test_none_jd_analysis_skips_jd_urgency(self):
        score = SignalScore.compute(
            buying_signals=FakeBuyingSignals(has_recent_funding=True),
            jd_analysis=None,
            decision_hierarchy=None,
            recent_activity=None,
        )
        assert "jd_urgency" not in score.breakdown
        assert score.raw_score == 30

    def test_none_decision_hierarchy_skips_csuite(self):
        score = SignalScore.compute(
            buying_signals=FakeBuyingSignals(has_crm_job_opening=True),
            jd_analysis=None,
            decision_hierarchy=None,
            recent_activity=None,
        )
        assert "csuite_change" not in score.breakdown
        assert score.raw_score == 25

    def test_none_recent_activity_does_not_raise(self):
        # recent_activity is accepted but not yet used in compute()
        score = SignalScore.compute(
            buying_signals=FakeBuyingSignals(has_hiring_spree=True),
            jd_analysis=None,
            decision_hierarchy=None,
            recent_activity=None,
        )
        assert score.raw_score == 20


# ── Tests: SignalScore dataclass invariants ───────────────────────────────────

class TestDataclassInvariants:
    def test_score_is_frozen(self):
        score = compute(funding=True)
        with pytest.raises((AttributeError, TypeError)):
            score.raw_score = 999  # type: ignore

    def test_score_equality_by_value(self):
        s1 = compute(funding=True)
        s2 = compute(funding=True)
        assert s1 == s2

    def test_different_signals_not_equal(self):
        s1 = compute(funding=True)
        s2 = compute(crm_job=True)
        assert s1 != s2
