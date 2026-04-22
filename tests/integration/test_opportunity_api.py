"""
Integration tests for the Opportunity API.

  POST /api/v1/opportunity/analyze
  GET  /api/v1/opportunity/{opportunity_id}

Validates:
  - Request validation (lead_id, prospect_id, opportunity_id required)
  - Similar leads list shape in response
  - Market insights dict in response
  - RAG queries list in response
  - region_scope optional field handling
  - Error propagation
  - Cache hit pass-through
"""

from __future__ import annotations

import pytest

ANALYZE_URL = "/api/v1/opportunity/analyze"
GET_URL = "/api/v1/opportunity/{opportunity_id}"

OPPORTUNITY_RESPONSE = {
    "lead_id": "lead_001",
    "prospect_id": "prospect_001",
    "opportunity_id": "opp_001",
    "status": "completed",
    "similar_leads": [
        {
            "lead_id": "lead_prev_001",
            "match_score": 0.87,
            "match_reasons": ["same industry", "recent funding", "crm job opening"],
            "status": "won",
            "region": "EMEA",
            "company_name": "Beta Inc",
            "industry": "SaaS",
            "opportunity_score": 78,
        },
        {
            "lead_id": "lead_prev_002",
            "match_score": 0.64,
            "match_reasons": ["hiring spree"],
            "status": "lost",
            "region": "AMER",
            "company_name": "Gamma LLC",
            "industry": "FinTech",
            "opportunity_score": 45,
        },
    ],
    "market_insights": {
        "market_positioning": "Acme is a mid-market SaaS challenger ripe for CRM consolidation.",
        "key_differentiators": ["AI-powered pipeline visibility", "Native Slack integration"],
        "recommended_talk_tracks": [
            "You raised a Series B — how are you scaling your sales ops to match?",
            "We see you're hiring a RevOps Manager — what tooling are they inheriting?",
        ],
        "objection_handlers": [
            "We already have a CRM → Position around the gap between having a CRM and using it for intelligence.",
        ],
        "competitive_threats": ["Salesforce", "HubSpot"],
        "win_patterns": ["4/5 won deals had has_crm_job_opening=true"],
        "confidence": 0.82,
    },
    "rag_queries_used": [
        "Acme Corp SaaS company profile funding hiring 2024",
        "CRM sales operations job opening Acme Corp",
        "Salesforce Admin Revenue Operations Acme",
    ],
    "opportunity_score": {"raw_score": 90, "normalized_score": 78, "breakdown": {
        "recent_funding": 30, "crm_job": 25, "hiring_spree": 20, "jd_urgency": 15,
    }},
    "company_info": {
        "name": "Acme Corp",
        "domain": "acme.com",
        "industry": "SaaS",
        "confidence": 0.85,
        "products_services": [],
        "tech_stack": [],
    },
    "metadata": {
        "resolved_domain": "acme.com",
        "confidence": 0.82,
        "cached": False,
        "analyzed_at": "2026-03-14T12:00:00Z",
        "sources_used": [],
    },
    "errors": [],
    "sources_used": [],
    "cache_hit": False,
}


# ── POST /api/v1/opportunity/analyze ─────────────────────────────────────────

class TestAnalyzeOpportunity:
    async def test_returns_202_on_valid_request(
        self, client, mock_analyze_opportunity_use_case
    ):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        assert resp.status_code == 202

    async def test_response_contains_all_three_ids(
        self, client, mock_analyze_opportunity_use_case
    ):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        data = resp.json()
        assert data["lead_id"] == "lead_001"
        assert data["prospect_id"] == "prospect_001"
        assert data["opportunity_id"] == "opp_001"

    async def test_422_when_lead_id_missing(self, client):
        resp = await client.post(ANALYZE_URL, json={
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        assert resp.status_code == 422

    async def test_422_when_prospect_id_missing(self, client):
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "opportunity_id": "opp_001",
        })
        assert resp.status_code == 422

    async def test_422_when_opportunity_id_missing(self, client):
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        assert resp.status_code == 422

    async def test_region_scope_accepted(self, client, mock_analyze_opportunity_use_case):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
            "region_scope": ["EMEA", "AMER"],
        })
        assert resp.status_code == 202

    async def test_similar_leads_in_response(
        self, client, mock_analyze_opportunity_use_case
    ):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        data = resp.json()
        assert len(data["similar_leads"]) == 2
        top = data["similar_leads"][0]
        assert top["lead_id"] == "lead_prev_001"
        assert top["match_score"] == 0.87
        assert "same industry" in top["match_reasons"]

    async def test_market_insights_in_response(
        self, client, mock_analyze_opportunity_use_case
    ):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        insights = resp.json()["market_insights"]
        assert insights is not None
        assert "market_positioning" in insights
        assert len(insights["recommended_talk_tracks"]) == 2
        assert len(insights["win_patterns"]) == 1

    async def test_rag_queries_in_response(
        self, client, mock_analyze_opportunity_use_case
    ):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        assert len(resp.json()["rag_queries_used"]) == 3

    async def test_opportunity_score_shape(
        self, client, mock_analyze_opportunity_use_case
    ):
        mock_analyze_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        score = resp.json()["opportunity_score"]
        assert score["normalized_score"] == 78
        assert score["raw_score"] == 90

    async def test_cache_hit_returned(self, client, mock_analyze_opportunity_use_case):
        cached = {**OPPORTUNITY_RESPONSE, "cache_hit": True}
        mock_analyze_opportunity_use_case.execute.return_value = cached
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        assert resp.json()["cache_hit"] is True

    async def test_errors_do_not_change_http_status(
        self, client, mock_analyze_opportunity_use_case
    ):
        partial = {**OPPORTUNITY_RESPONSE, "errors": ["similar_leads: milvus timeout"]}
        mock_analyze_opportunity_use_case.execute.return_value = partial
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        assert resp.status_code == 202
        assert resp.json()["errors"] == ["similar_leads: milvus timeout"]

    async def test_empty_similar_leads_is_valid(
        self, client, mock_analyze_opportunity_use_case
    ):
        no_similar = {**OPPORTUNITY_RESPONSE, "similar_leads": []}
        mock_analyze_opportunity_use_case.execute.return_value = no_similar
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "opportunity_id": "opp_001",
        })
        assert resp.status_code == 202
        assert resp.json()["similar_leads"] == []


# ── GET /api/v1/opportunity/{opportunity_id} ─────────────────────────────────

class TestGetOpportunityReport:
    async def test_returns_200_when_found(
        self, client, mock_get_opportunity_use_case
    ):
        mock_get_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.get(GET_URL.format(opportunity_id="opp_001"))
        assert resp.status_code == 200

    async def test_response_has_market_insights(
        self, client, mock_get_opportunity_use_case
    ):
        mock_get_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.get(GET_URL.format(opportunity_id="opp_001"))
        assert resp.json()["market_insights"]["confidence"] == 0.82

    async def test_response_has_similar_leads(
        self, client, mock_get_opportunity_use_case
    ):
        mock_get_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        resp = await client.get(GET_URL.format(opportunity_id="opp_001"))
        assert len(resp.json()["similar_leads"]) == 2

    async def test_404_when_not_found(self, client, mock_get_opportunity_use_case):
        mock_get_opportunity_use_case.execute.return_value = None
        resp = await client.get(GET_URL.format(opportunity_id="nonexistent"))
        assert resp.status_code == 404

    async def test_path_param_passed_to_use_case(
        self, client, mock_get_opportunity_use_case
    ):
        mock_get_opportunity_use_case.execute.return_value = OPPORTUNITY_RESPONSE
        await client.get(GET_URL.format(opportunity_id="opp_specific"))
        call_args = mock_get_opportunity_use_case.execute.call_args
        assert "opp_specific" in str(call_args)
