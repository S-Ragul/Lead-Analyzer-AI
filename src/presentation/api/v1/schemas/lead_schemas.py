from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, model_validator


class AnalyzeLeadRequest(BaseModel):
    lead_id: str
    company_url: str | None = None
    contact_email: str | None = None
    linkedin_url: str | None = None
    company_name: str | None = None
    prospect_name: str | None = None
    job_title: str | None = None
    force_refresh: bool = False

    @model_validator(mode="after")
    def at_least_one_identifier(self) -> "AnalyzeLeadRequest":
        if not any([self.company_url, self.contact_email, self.linkedin_url, self.company_name]):
            raise ValueError(
                "At least one of company_url, contact_email, linkedin_url, or company_name "
                "must be provided."
            )
        return self


class SourceCitationResponse(BaseModel):
    url: str
    title: str | None = None
    tool: str = ""
    relevance_score: float = 0.0
    snippet: str | None = None
    category: str | None = None


class CompanyInfoResponse(BaseModel):
    name: str | None = None
    domain: str | None = None
    industry: str | None = None
    employee_count_range: str | None = None
    estimated_revenue: str | None = None
    funding_stage: str | None = None
    total_funding: str | None = None
    headquarters: str | None = None
    founded_year: int | None = None
    products_services: list[str] = []
    tech_stack: list[str] = []
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class RecentActivityResponse(BaseModel):
    recent_hires: list[str] = []
    product_launches: list[str] = []
    expansions: list[str] = []
    press_mentions: list[str] = []
    job_openings_count: int | None = None
    last_funding_date: str | None = None
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class BuyingSignalResponse(BaseModel):
    has_recent_funding: bool = False
    funding_amount: str | None = None
    has_hiring_spree: bool = False
    open_roles_count: int | None = None
    has_crm_job_opening: bool = False
    has_expansion: bool = False
    pain_points: list[str] = []
    urgency_level: str = "Low"
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class DecisionHierarchyResponse(BaseModel):
    ceo: str | None = None
    cto: str | None = None
    cfo: str | None = None
    vp_engineering: str | None = None
    budget_owners: list[str] = []
    decision_process: str | None = None
    committee_buying: bool = False
    c_suite_change_recent: bool = False
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class CompetitiveContextResponse(BaseModel):
    main_competitors: list[str] = []
    market_position: str | None = None
    industry_trends: list[str] = []
    differentiation: list[str] = []
    market_size_estimate: str | None = None
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class ProspectProfileResponse(BaseModel):
    full_name: str | None = None
    current_title: str | None = None
    seniority_level: str | None = None
    department: str | None = None
    years_at_company: int | None = None
    career_summary: str | None = None
    linkedin_url: str | None = None
    education: list[str] = []
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class PersonalInterestsResponse(BaseModel):
    speaking_topics: list[str] = []
    publications: list[str] = []
    community_involvement: list[str] = []
    social_causes: list[str] = []
    hobbies_inferred: list[str] = []
    confidence: float = 0.0
    field_sources: dict[str, list[str]] = {}


class EngagementHistoryResponse(BaseModel):
    past_interactions: list[dict] = []
    last_contact_date: str | None = None
    interaction_count: int = 0
    overall_sentiment: str = "neutral"
    key_themes: list[str] = []
    retrieved_doc_count: int = 0
    confidence: float = 0.0


class ResponseMetadata(BaseModel):
    sources_used: list[str] = []
    confidence: float = 0.0
    resolved_domain: str = ""
    cached: bool = False
    analyzed_at: datetime


class SignalScoreResponse(BaseModel):
    raw_score: int = 0
    normalized_score: int = 0
    breakdown: dict[str, int] = {}


class LeadSummary(BaseModel):
    lead_id: str
    domain: str
    status: str
    company_name: str | None = None
    industry: str | None = None
    opportunity_score: int | None = None
    sources_used: list[str] = []
    analyzed_at: str | None = None


class LeadListResponse(BaseModel):
    leads: list[LeadSummary]
    total: int
    limit: int
    offset: int


class LeadAnalysisResponse(BaseModel):
    report_id: str | None = None
    lead_id: str
    status: str
    errors: list[str] = []
    company_info: CompanyInfoResponse | None = None
    prospect_profile: ProspectProfileResponse | None = None
    recent_activity: RecentActivityResponse | None = None
    buying_signals: BuyingSignalResponse | None = None
    decision_hierarchy: DecisionHierarchyResponse | None = None
    competitive_context: CompetitiveContextResponse | None = None
    engagement_history: EngagementHistoryResponse | None = None
    personal_interests: PersonalInterestsResponse | None = None
    opportunity_score: SignalScoreResponse | None = None
    metadata: ResponseMetadata | None = None
    source_citations: list[SourceCitationResponse] = []
