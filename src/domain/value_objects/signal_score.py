from __future__ import annotations
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class SignalScore:
    raw_score: int
    normalized_score: int  # 0-100
    breakdown: dict[str, int]
    MAX_RAW: ClassVar[int] = 115  # sum of all signal weights: 30+25+20+15+15+10

    @classmethod
    def compute(
        cls,
        buying_signals,
        jd_analysis,
        decision_hierarchy,
        recent_activity,
    ) -> "SignalScore":
        breakdown: dict[str, int] = {}
        raw = 0

        if buying_signals:
            if buying_signals.has_recent_funding:
                breakdown["recent_funding"] = 30
                raw += 30
            if buying_signals.has_crm_job_opening:
                breakdown["crm_job"] = 25
                raw += 25
            if buying_signals.has_hiring_spree:
                breakdown["hiring_spree"] = 20
                raw += 20
            if buying_signals.has_expansion:
                breakdown["expansion"] = 15
                raw += 15

        if jd_analysis and jd_analysis.has_urgency:
            breakdown["jd_urgency"] = 15
            raw += 15

        if decision_hierarchy and decision_hierarchy.c_suite_change_recent:
            breakdown["csuite_change"] = 10
            raw += 10

        normalized = min(100, int(raw * 100 / cls.MAX_RAW))
        return cls(raw_score=raw, normalized_score=normalized, breakdown=breakdown)
