from __future__ import annotations

from pydantic import BaseModel

from src.presentation.api.v1.schemas.lead_schemas import (
    BuyingSignalResponse,
    CompanyInfoResponse,
    CompetitiveContextResponse,
    DecisionHierarchyResponse,
    EngagementHistoryResponse,
    PersonalInterestsResponse,
    ProspectProfileResponse,
    RecentActivityResponse,
    ResponseMetadata,
    SignalScoreResponse,
)
from src.presentation.api.v1.schemas.prospect_schemas import JDAnalysisResponse


class AnalyzeOpportunityRequest(BaseModel):
    lead_id: str
    prospect_id: str
    opportunity_id: str
    region_scope: list[str] | None = None


class SimilarLeadEntry(BaseModel):
    lead_id: str
    match_score: float = 0.0
    match_reasons: list[str] = []
    status: str | None = None
    region: str | None = None
    company_name: str | None = None
    industry: str | None = None
    opportunity_score: int | None = None


class OpportunityAnalysisResponse(BaseModel):
    report_id: str | None = None
    lead_id: str
    prospect_id: str
    opportunity_id: str
    status: str
    # 8 intelligence categories
    company_info: CompanyInfoResponse | None = None
    prospect_profile: ProspectProfileResponse | None = None
    recent_activity: RecentActivityResponse | None = None
    buying_signals: BuyingSignalResponse | None = None
    decision_hierarchy: DecisionHierarchyResponse | None = None
    competitive_context: CompetitiveContextResponse | None = None
    engagement_history: EngagementHistoryResponse | None = None
    personal_interests: PersonalInterestsResponse | None = None
    # Opportunity-stage additions
    jd_analysis: JDAnalysisResponse | None = None
    similar_leads: list[SimilarLeadEntry] = []
    market_insights: dict | None = None
    rag_queries_used: list[str] = []
    opportunity_score: SignalScoreResponse | None = None
    metadata: ResponseMetadata | None = None
