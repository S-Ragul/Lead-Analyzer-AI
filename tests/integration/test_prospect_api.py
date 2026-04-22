"""
Integration tests for the Prospect API.

  POST /api/v1/prospect/analyze
  GET  /api/v1/prospect/{prospect_id}

Validates:
  - Request validation (lead_id required, prospect_id min_length=1)
  - Response shape (jd_analysis, enriched_categories, gaps_filled)
  - additional_contact nested object handling
  - Cache hit pass-through
  - Error propagation
"""

from __future__ import annotations

import pytest

ANALYZE_URL = "/api/v1/prospect/analyze"
GET_URL = "/api/v1/prospect/{prospect_id}"

PROSPECT_RESPONSE = {
    "lead_id": "lead_001",
    "prospect_id": "prospect_001",
    "status": "completed",
    "company_info": {
        "name": "Acme Corp",
        "domain": "acme.com",
        "industry": "SaaS",
        "confidence": 0.85,
        "products_services": [],
        "tech_stack": [],
    },
    "jd_analysis": {
        "required_skills": ["Salesforce Admin", "SQL"],
        "seniority": "Senior",
        "domain_area": "Sales Operations",
        "tech_stack": ["Salesforce", "HubSpot"],
        "urgency_signals": ["immediate start"],
        "has_urgency": True,
    },
    "enriched_categories": ["company_info", "buying_signals"],
    "gaps_filled": 2,
    "cross_validated": False,
    "opportunity_score": {"raw_score": 55, "normalized_score": 47, "breakdown": {}},
    "metadata": {
        "resolved_domain": "acme.com",
        "confidence": 0.8,
        "cached": False,
        "analyzed_at": "2026-03-14T12:00:00Z",
        "sources_used": ["perplexity", "tavily"],
    },
    "errors": [],
    "sources_used": ["perplexity", "tavily"],
    "cache_hit": False,
}


# ── POST /api/v1/prospect/analyze ─────────────────────────────────────────────

class TestAnalyzeProspect:
    async def test_returns_202_on_valid_request(
        self, client, mock_analyze_prospect_use_case
    ):
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        assert resp.status_code == 202

    async def test_response_contains_prospect_id_and_lead_id(
        self, client, mock_analyze_prospect_use_case
    ):
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        data = resp.json()
        assert data["lead_id"] == "lead_001"
        assert data["prospect_id"] == "prospect_001"

    async def test_422_when_prospect_id_is_empty_string(self, client):
        # prospect_id has min_length=1 (schema validation)
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "",
        })
        assert resp.status_code == 422

    async def test_422_when_lead_id_missing(self, client):
        resp = await client.post(ANALYZE_URL, json={"prospect_id": "prospect_001"})
        assert resp.status_code == 422

    async def test_422_when_prospect_id_missing(self, client):
        resp = await client.post(ANALYZE_URL, json={"lead_id": "lead_001"})
        assert resp.status_code == 422

    async def test_additional_contact_accepted(
        self, client, mock_analyze_prospect_use_case
    ):
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "additional_contact": {
                "name": "Jane Doe",
                "phone": "+1-555-0100",
                "linkedin_url": "https://linkedin.com/in/janedoe",
            },
        })
        assert resp.status_code == 202

    async def test_job_description_accepted(
        self, client, mock_analyze_prospect_use_case
    ):
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
            "job_description": "We are looking for a Salesforce Admin...",
        })
        assert resp.status_code == 202

    async def test_jd_analysis_in_response(
        self, client, mock_analyze_prospect_use_case
    ):
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        data = resp.json()
        assert data["jd_analysis"] is not None
        assert data["jd_analysis"]["has_urgency"] is True
        assert "Salesforce Admin" in data["jd_analysis"]["required_skills"]

    async def test_enriched_categories_in_response(
        self, client, mock_analyze_prospect_use_case
    ):
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        data = resp.json()
        assert data["gaps_filled"] == 2
        assert "company_info" in data["enriched_categories"]

    async def test_cache_hit_returned(self, client, mock_analyze_prospect_use_case):
        cached = {**PROSPECT_RESPONSE, "cache_hit": True}
        mock_analyze_prospect_use_case.execute.return_value = cached
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        assert resp.json()["cache_hit"] is True

    async def test_errors_in_response_does_not_change_status(
        self, client, mock_analyze_prospect_use_case
    ):
        partial = {**PROSPECT_RESPONSE, "errors": ["rag_pipeline: timeout"]}
        mock_analyze_prospect_use_case.execute.return_value = partial
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        assert resp.status_code == 202
        assert resp.json()["errors"] == ["rag_pipeline: timeout"]

    async def test_all_optional_fields_omitted(
        self, client, mock_analyze_prospect_use_case
    ):
        # Minimal valid payload — no additional_contact, no job_description
        mock_analyze_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "prospect_id": "prospect_001",
        })
        assert resp.status_code == 202


# ── GET /api/v1/prospect/{prospect_id} ───────────────────────────────────────

class TestGetProspectReport:
    async def test_returns_200_when_found(self, client, mock_get_prospect_use_case):
        mock_get_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.get(GET_URL.format(prospect_id="prospect_001"))
        assert resp.status_code == 200

    async def test_response_has_jd_analysis(self, client, mock_get_prospect_use_case):
        mock_get_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        resp = await client.get(GET_URL.format(prospect_id="prospect_001"))
        assert resp.json()["jd_analysis"]["domain_area"] == "Sales Operations"

    async def test_404_when_not_found(self, client, mock_get_prospect_use_case):
        mock_get_prospect_use_case.execute.return_value = None
        resp = await client.get(GET_URL.format(prospect_id="nonexistent"))
        assert resp.status_code == 404

    async def test_path_param_passed_to_use_case(
        self, client, mock_get_prospect_use_case
    ):
        mock_get_prospect_use_case.execute.return_value = PROSPECT_RESPONSE
        await client.get(GET_URL.format(prospect_id="prospect_specific"))
        call_args = mock_get_prospect_use_case.execute.call_args
        assert "prospect_specific" in str(call_args)
