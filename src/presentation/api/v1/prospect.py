from __future__ import annotations
import dataclasses
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from src.application.use_cases.prospect.analyze_prospect import AnalyzeProspectUseCase
from src.application.use_cases.prospect.get_prospect_report import GetProspectReportUseCase
from src.presentation.api.v1.schemas.prospect_schemas import (
    AnalyzeProspectRequest,
    JDAnalysisResponse,
    ProspectAnalysisResponse,
)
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
from src.presentation.dependencies import (
    get_analyze_prospect_use_case,
    get_get_prospect_report_use_case,
)

router = APIRouter()


@router.post("/analyze", response_model=ProspectAnalysisResponse, status_code=202)
async def analyze_prospect(
    request: AnalyzeProspectRequest,
    use_case: Annotated[AnalyzeProspectUseCase, Depends(get_analyze_prospect_use_case)],
) -> ProspectAnalysisResponse:
    """
    Submit a prospect for Stage 2 intelligence gap analysis and enrichment.

    Loads the existing Stage 1 lead report, identifies low-confidence categories,
    runs targeted enrichment agents, analyzes any job descriptions for CRM signals,
    and returns a fully enriched intelligence report.
    """
    result = await use_case.execute(request.model_dump())
    return _map_state_to_response(result)


@router.get("/{prospect_id}", response_model=ProspectAnalysisResponse)
async def get_prospect_report(
    prospect_id: str,
    use_case: Annotated[GetProspectReportUseCase, Depends(get_get_prospect_report_use_case)],
) -> ProspectAnalysisResponse:
    """Retrieve a completed prospect intelligence report by prospect_id."""
    report = await use_case.execute(prospect_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Prospect report not found")
    return _map_report_to_response(report)


# ---------------------------------------------------------------------------
# Response mappers
# ---------------------------------------------------------------------------

def _map_state_to_response(state: dict) -> ProspectAnalysisResponse:
    """Map AgentState dict to ProspectAnalysisResponse after graph completion."""
    fmt = state.get("formatted_response", {})
    score_val = fmt.get("opportunity_score")

    return ProspectAnalysisResponse(
        report_id=None,
        lead_id=fmt.get("lead_id", ""),
        prospect_id=fmt.get("prospect_id", ""),
        status="completed" if not fmt.get("errors") else "partial",
        company_info=_dict_to(CompanyInfoResponse, fmt.get("company_info")),
        prospect_profile=_dict_to(ProspectProfileResponse, fmt.get("prospect_profile")),
        recent_activity=_dict_to(RecentActivityResponse, fmt.get("recent_activity")),
        buying_signals=_dict_to(BuyingSignalResponse, fmt.get("buying_signals")),
        decision_hierarchy=_dict_to(DecisionHierarchyResponse, fmt.get("decision_hierarchy")),
        competitive_context=_dict_to(CompetitiveContextResponse, fmt.get("competitive_context")),
        engagement_history=_dict_to(EngagementHistoryResponse, fmt.get("engagement_history")),
        personal_interests=_dict_to(PersonalInterestsResponse, fmt.get("personal_interests")),
        jd_analysis=_dict_to(JDAnalysisResponse, fmt.get("jd_analysis")),
        enriched_categories=fmt.get("enriched_categories", []),
        gaps_filled=fmt.get("gaps_filled", 0),
        cross_validated=False,
        opportunity_score=SignalScoreResponse(
            raw_score=score_val or 0,
            normalized_score=score_val or 0,
            breakdown={},
        ) if score_val is not None else None,
        metadata=ResponseMetadata(
            sources_used=fmt.get("sources_used", []),
            cached=fmt.get("cache_hit", False),
            analyzed_at=datetime.now(timezone.utc),
        ),
    )


def _map_report_to_response(report) -> ProspectAnalysisResponse:
    """Map an IntelligenceReport domain entity to ProspectAnalysisResponse."""
    def _vo_to_dict(vo):
        if vo is None:
            return None
        return dataclasses.asdict(vo)

    jd = _vo_to_dict(report.jd_analysis) if report.jd_analysis else None
    score = report.opportunity_score

    analyzed_at = (
        report.metadata.analyzed_at
        if report.metadata and report.metadata.analyzed_at
        else datetime.now(timezone.utc)
    )

    return ProspectAnalysisResponse(
        report_id=report.report_id,
        lead_id=report.lead_id,
        prospect_id=report.prospect_id or "",
        status="completed",
        company_info=_dict_to(CompanyInfoResponse, _vo_to_dict(report.company_info)),
        prospect_profile=_dict_to(ProspectProfileResponse, _vo_to_dict(report.prospect_profile)),
        recent_activity=_dict_to(RecentActivityResponse, _vo_to_dict(report.recent_activity)),
        buying_signals=_dict_to(BuyingSignalResponse, _vo_to_dict(report.buying_signals)),
        decision_hierarchy=_dict_to(DecisionHierarchyResponse, _vo_to_dict(report.decision_hierarchy)),
        competitive_context=_dict_to(CompetitiveContextResponse, _vo_to_dict(report.competitive_context)),
        engagement_history=_dict_to(EngagementHistoryResponse, _vo_to_dict(report.engagement_history)),
        personal_interests=_dict_to(PersonalInterestsResponse, _vo_to_dict(report.personal_interests)),
        jd_analysis=_dict_to(JDAnalysisResponse, jd),
        enriched_categories=[],
        gaps_filled=0,
        cross_validated=False,
        opportunity_score=SignalScoreResponse(
            raw_score=score.raw_score,
            normalized_score=score.normalized_score,
            breakdown=score.breakdown,
        ) if score else None,
        metadata=ResponseMetadata(
            sources_used=report.metadata.sources_used if report.metadata else [],
            cached=report.metadata.cached if report.metadata else False,
            analyzed_at=analyzed_at,
        ),
    )


def _dict_to(schema_cls, d: dict | None):
    """Safely construct a Pydantic response model from a dict."""
    if not d:
        return None
    try:
        return schema_cls(**{k: v for k, v in d.items() if k in schema_cls.model_fields})
    except Exception:
        return None
