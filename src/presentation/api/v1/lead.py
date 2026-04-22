from __future__ import annotations

import dataclasses
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from src.application.use_cases.lead.analyze_lead import AnalyzeLeadUseCase
from src.application.use_cases.lead.get_lead_report import GetLeadReportUseCase
from src.presentation.api.v1.schemas.lead_schemas import (
    AnalyzeLeadRequest,
    BuyingSignalResponse,
    CompanyInfoResponse,
    CompetitiveContextResponse,
    DecisionHierarchyResponse,
    EngagementHistoryResponse,
    LeadAnalysisResponse,
    LeadListResponse,
    PersonalInterestsResponse,
    ProspectProfileResponse,
    RecentActivityResponse,
    ResponseMetadata,
    SignalScoreResponse,
    SourceCitationResponse,
)
from src.presentation.dependencies import (
    get_analyze_lead_use_case,
    get_get_lead_report_use_case,
    get_list_leads_use_case,
)

router = APIRouter()


@router.get("", response_model=LeadListResponse)
async def list_leads(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    use_case: Annotated["ListLeadsUseCase", Depends(get_list_leads_use_case)] = None,
) -> LeadListResponse:
    """List all stored lead reports, newest first."""
    result = await use_case.execute(limit=limit, offset=offset)
    return LeadListResponse(**result)


@router.post("/analyze", response_model=LeadAnalysisResponse, status_code=202)
async def analyze_lead(
    request: AnalyzeLeadRequest,
    use_case: Annotated[AnalyzeLeadUseCase, Depends(get_analyze_lead_use_case)],
) -> LeadAnalysisResponse:
    """
    Submit a lead for Stage 1 intelligence analysis.

    Runs 4 parallel agents (company research, prospect profile, signal detection,
    decision hierarchy), retrieves engagement history from the vector store,
    computes an opportunity score, persists to PostgreSQL and Milvus, and
    returns the full 8-category intelligence report.
    """
    result = await use_case.execute(request.model_dump())
    return _map_state_to_response(result)


@router.get("/{lead_id}", response_model=LeadAnalysisResponse)
async def get_lead_report(
    lead_id: str,
    use_case: Annotated[GetLeadReportUseCase, Depends(get_get_lead_report_use_case)],
) -> LeadAnalysisResponse:
    """Retrieve a completed lead intelligence report by lead_id."""
    report = await use_case.execute(lead_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Lead report not found")
    return _map_report_to_response(report)


# ---------------------------------------------------------------------------
# Response mappers
# ---------------------------------------------------------------------------

def _map_citations(raw_list: list) -> list:
    from src.presentation.api.v1.schemas.lead_schemas import SourceCitationResponse
    if not raw_list:
        return []
    out = []
    for item in raw_list:
        if isinstance(item, dict):
            try:
                out.append(SourceCitationResponse(**{k: v for k, v in item.items() if k in SourceCitationResponse.model_fields}))
            except Exception:
                pass
    return out


def _map_state_to_response(state: dict) -> LeadAnalysisResponse:
    """
    Map the final AgentState dict to LeadAnalysisResponse.

    The lead orchestrator's format_response_node only stores summary fields in
    formatted_response (lead_id, domain, cache_hit, opportunity_score, errors,
    sources_used). Category dicts live at the top level of state.
    """
    fmt = state.get("formatted_response", {})
    score_val = fmt.get("opportunity_score")
    domain = fmt.get("domain", "")

    # score_val may be an int or a dict depending on orchestrator version
    if isinstance(score_val, dict):
        score_obj = SignalScoreResponse(
            raw_score=int(score_val.get("raw_score") or 0),
            normalized_score=int(score_val.get("normalized_score") or 0),
            breakdown=score_val.get("breakdown") or {},
        )
    elif score_val is not None:
        score_obj = SignalScoreResponse(raw_score=int(score_val), normalized_score=int(score_val), breakdown={})
    else:
        score_obj = None

    return LeadAnalysisResponse(
        report_id=None,
        lead_id=fmt.get("lead_id") or state.get("lead_id", ""),
        status="completed" if not fmt.get("errors") else "partial",
        errors=fmt.get("errors", []),
        company_info=_dict_to(CompanyInfoResponse, state.get("company_info")),
        prospect_profile=_dict_to(ProspectProfileResponse, state.get("prospect_profile")),
        recent_activity=_dict_to(RecentActivityResponse, state.get("recent_activity")),
        buying_signals=_dict_to(BuyingSignalResponse, state.get("buying_signals")),
        decision_hierarchy=_dict_to(DecisionHierarchyResponse, state.get("decision_hierarchy")),
        competitive_context=_dict_to(CompetitiveContextResponse, state.get("competitive_context")),
        engagement_history=_dict_to(EngagementHistoryResponse, state.get("engagement_history")),
        personal_interests=_dict_to(PersonalInterestsResponse, state.get("personal_interests")),
        opportunity_score=score_obj,
        metadata=ResponseMetadata(
            sources_used=fmt.get("sources_used", []),
            confidence=0.0,
            resolved_domain=domain,
            cached=fmt.get("cache_hit", False),
            analyzed_at=datetime.now(timezone.utc),
        ),
        source_citations=_map_citations(state.get("source_citations", [])),
    )


def _map_report_to_response(report) -> LeadAnalysisResponse:
    """Map an IntelligenceReport domain entity to LeadAnalysisResponse."""
    def _vo_to_dict(vo):
        if vo is None:
            return None
        return dataclasses.asdict(vo)

    score = report.opportunity_score
    analyzed_at = (
        report.metadata.analyzed_at
        if report.metadata and report.metadata.analyzed_at
        else datetime.now(timezone.utc)
    )

    return LeadAnalysisResponse(
        report_id=report.report_id,
        lead_id=report.lead_id,
        status="completed",
        company_info=_dict_to(CompanyInfoResponse, _vo_to_dict(report.company_info)),
        prospect_profile=_dict_to(ProspectProfileResponse, _vo_to_dict(report.prospect_profile)),
        recent_activity=_dict_to(RecentActivityResponse, _vo_to_dict(report.recent_activity)),
        buying_signals=_dict_to(BuyingSignalResponse, _vo_to_dict(report.buying_signals)),
        decision_hierarchy=_dict_to(DecisionHierarchyResponse, _vo_to_dict(report.decision_hierarchy)),
        competitive_context=_dict_to(CompetitiveContextResponse, _vo_to_dict(report.competitive_context)),
        engagement_history=_dict_to(EngagementHistoryResponse, _vo_to_dict(report.engagement_history)),
        personal_interests=_dict_to(PersonalInterestsResponse, _vo_to_dict(report.personal_interests)),
        opportunity_score=SignalScoreResponse(
            raw_score=score.raw_score,
            normalized_score=score.normalized_score,
            breakdown=score.breakdown,
        ) if score else None,
        metadata=ResponseMetadata(
            sources_used=report.metadata.sources_used if report.metadata else [],
            confidence=report.metadata.confidence if report.metadata else 0.0,
            resolved_domain=report.metadata.resolved_domain if report.metadata else "",
            cached=report.metadata.cached if report.metadata else False,
            analyzed_at=analyzed_at,
        ),
        source_citations=_map_citations(getattr(report, "source_citations", None) or []),
    )


def _dict_to(schema_cls, d: dict | None):
    """Safely construct a Pydantic response model from a dict, ignoring unknown fields."""
    if not d:
        return None
    try:
        return schema_cls(**{k: v for k, v in d.items() if k in schema_cls.model_fields})
    except Exception:
        return None
