from __future__ import annotations

from pydantic import BaseModel, Field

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


class AdditionalContact(BaseModel):
    name: str | None = None
    phone: str | None = None
    linkedin_url: str | None = None  # aligned with ProspectProfileVO.linkedin_url


class AnalyzeProspectRequest(BaseModel):
    lead_id: str
    prospect_id: str = Field(min_length=1)
    additional_contact: AdditionalContact | None = None
    job_description: str | None = None
    company_url: str | None = None
    linkedin_url: str | None = None


class JDAnalysisResponse(BaseModel):
    required_skills: list[str] = []
    seniority: str = ""
    domain_area: str = ""
    tech_stack: list[str] = []
    urgency_signals: list[str] = []
    has_urgency: bool = False


class ProspectAnalysisResponse(BaseModel):
    report_id: str | None = None
    lead_id: str
    prospect_id: str
    status: str
    # 8 intelligence categories (all optional — populated based on gaps filled)
    company_info: CompanyInfoResponse | None = None
    prospect_profile: ProspectProfileResponse | None = None
    recent_activity: RecentActivityResponse | None = None
    buying_signals: BuyingSignalResponse | None = None
    decision_hierarchy: DecisionHierarchyResponse | None = None
    competitive_context: CompetitiveContextResponse | None = None
    engagement_history: EngagementHistoryResponse | None = None
    personal_interests: PersonalInterestsResponse | None = None
    # Prospect-stage additions
    jd_analysis: JDAnalysisResponse | None = None
    enriched_categories: list[str] = []
    gaps_filled: int = 0
    cross_validated: bool = False
    opportunity_score: SignalScoreResponse | None = None
    metadata: ResponseMetadata | None = None
