from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime

from src.domain.value_objects.company_info import CompanyInfo
from src.domain.value_objects.prospect_profile import ProspectProfileVO
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.value_objects.buying_signal import BuyingSignal
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy
from src.domain.value_objects.competitive_context import CompetitiveContext
from src.domain.value_objects.engagement_history import EngagementHistory
from src.domain.value_objects.personal_interests import PersonalInterests
from src.domain.value_objects.signal_score import SignalScore
from src.domain.entities.jd_analysis import JDAnalysis


@dataclass(frozen=True)
class ReportMetadata:
    sources_used: list[str]
    confidence: float
    resolved_domain: str
    cached: bool
    analyzed_at: datetime


@dataclass(frozen=True)
class IntelligenceReport:
    report_id: str
    lead_id: str
    prospect_id: str | None
    opportunity_id: str | None
    company_info: CompanyInfo | None
    prospect_profile: ProspectProfileVO | None
    recent_activity: RecentActivity | None
    buying_signals: BuyingSignal | None
    decision_hierarchy: DecisionHierarchy | None
    competitive_context: CompetitiveContext | None
    engagement_history: EngagementHistory | None
    personal_interests: PersonalInterests | None
    opportunity_score: SignalScore | None
    jd_analysis: JDAnalysis | None
    metadata: ReportMetadata
