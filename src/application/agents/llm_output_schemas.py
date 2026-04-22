from __future__ import annotations
from pydantic import BaseModel


class CompanyInfoOutput(BaseModel):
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


class RecentActivityOutput(BaseModel):
    recent_hires: list[str] = []
    product_launches: list[str] = []
    expansions: list[str] = []
    press_mentions: list[str] = []
    job_openings_count: int | None = None
    last_funding_date: str | None = None
    confidence: float = 0.0


class CompetitiveContextOutput(BaseModel):
    main_competitors: list[str] = []
    market_position: str | None = None
    industry_trends: list[str] = []
    differentiation: list[str] = []   # list[str] — CRITICAL: matches VO, NOT string
    market_size_estimate: str | None = None
    confidence: float = 0.0


class CompanyResearchLLMOutput(BaseModel):
    company_info: CompanyInfoOutput
    recent_activity: RecentActivityOutput
    competitive_context: CompetitiveContextOutput


class ProspectProfileOutput(BaseModel):
    full_name: str | None = None
    current_title: str | None = None
    seniority_level: str | None = None
    department: str | None = None
    years_at_company: int | None = None
    career_summary: str | None = None
    linkedin_url: str | None = None
    education: list[str] = []
    confidence: float = 0.0


class PersonalInterestsOutput(BaseModel):
    speaking_topics: list[str] = []
    publications: list[str] = []
    community_involvement: list[str] = []
    social_causes: list[str] = []
    hobbies_inferred: list[str] = []
    confidence: float = 0.0


class ProspectProfileLLMOutput(BaseModel):
    prospect_profile: ProspectProfileOutput
    personal_interests: PersonalInterestsOutput


class BuyingSignalsOutput(BaseModel):
    has_recent_funding: bool = False
    funding_amount: str | None = None
    has_hiring_spree: bool = False
    open_roles_count: int | None = None
    has_crm_job_opening: bool = False
    has_expansion: bool = False
    pain_points: list[str] = []
    urgency_level: str = "Low"
    confidence: float = 0.0


class SignalDetectionLLMOutput(BaseModel):
    buying_signals: BuyingSignalsOutput


class DecisionHierarchyOutput(BaseModel):
    ceo: str | None = None
    cto: str | None = None
    cfo: str | None = None
    vp_engineering: str | None = None
    budget_owners: list[str] = []
    decision_process: str | None = None
    committee_buying: bool = False
    c_suite_change_recent: bool = False
    confidence: float = 0.0


class DecisionHierarchyLLMOutput(BaseModel):
    decision_hierarchy: DecisionHierarchyOutput


class JDAnalysisOutput(BaseModel):
    required_skills: list[str] = []
    seniority: str | None = None
    domain_area: str | None = None
    tech_stack: list[str] = []
    urgency_signals: list[str] = []
    has_urgency: bool = False
    raw_text: str = ""


class JDAnalyzerLLMOutput(BaseModel):
    jd_analysis: JDAnalysisOutput


class MarketInsightsOutput(BaseModel):
    market_positioning: str | None = None
    key_differentiators: list[str] = []
    recommended_talk_tracks: list[str] = []
    objection_handlers: list[str] = []
    competitive_threats: list[str] = []
    win_patterns: list[str] = []
    confidence: float = 0.0
