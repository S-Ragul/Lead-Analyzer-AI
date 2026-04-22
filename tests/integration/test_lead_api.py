"""
Integration tests for the Lead API.

  POST /api/v1/lead/analyze
  GET  /api/v1/lead/{lead_id}

All external dependencies (DB, Milvus, Redis, LLM) are mocked at the
use case layer via FastAPI dependency_overrides (see conftest.py).
"""

from __future__ import annotations

import pytest

ANALYZE_URL = "/api/v1/lead/analyze"
GET_URL = "/api/v1/lead/{lead_id}"

# ── Minimal valid response shapes returned by the mocked use case ─────────────

LEAD_RESPONSE = {
    "lead_id": "lead_001",
    "status": "completed",
    "report_id": "rpt_001",
    "company_info": {
        "name": "Acme Corp",
        "domain": "acme.com",
        "industry": "SaaS",
        "confidence": 0.85,
        "products_services": ["CRM"],
        "tech_stack": [],
    },
    "buying_signals": {
        "has_recent_funding": True,
        "funding_amount": "$25M Series B",
        "has_hiring_spree": True,
        "has_crm_job_opening": True,
        "has_expansion": False,
        "pain_points": ["manual reporting"],
        "urgency_level": "High",
        "confidence": 0.9,
    },
    "opportunity_score": {"raw_score": 75, "normalized_score": 65, "breakdown": {}},
    "metadata": {
        "resolved_domain": "acme.com",
        "confidence": 0.85,
        "cached": False,
        "analyzed_at": "2026-03-14T12:00:00Z",
        "sources_used": ["perplexity"],
    },
    "errors": [],
    "sources_used": ["perplexity"],
    "cache_hit": False,
}


# ── POST /api/v1/lead/analyze ─────────────────────────────────────────────────

class TestAnalyzeLead:
    async def test_returns_202_on_valid_request(
        self, client, mock_analyze_lead_use_case
    ):
        mock_analyze_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "company_url": "https://acme.com",
        })
        assert resp.status_code == 202

    async def test_response_contains_lead_id(
        self, client, mock_analyze_lead_use_case
    ):
        mock_analyze_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "company_url": "https://acme.com",
        })
        data = resp.json()
        assert data["lead_id"] == "lead_001"

    async def test_use_case_execute_called_with_request_data(
        self, client, mock_analyze_lead_use_case
    ):
        mock_analyze_lead_use_case.execute.return_value = LEAD_RESPONSE
        await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "company_url": "https://acme.com",
            "company_name": "Acme Corp",
        })
        mock_analyze_lead_use_case.execute.assert_called_once()

    async def test_422_when_no_identifier_provided(self, client):
        # AnalyzeLeadRequest requires at least one of company_url, contact_email,
        # linkedin_url, or company_name
        resp = await client.post(ANALYZE_URL, json={"lead_id": "lead_001"})
        assert resp.status_code == 422

    async def test_422_when_lead_id_missing(self, client):
        resp = await client.post(ANALYZE_URL, json={"company_url": "https://acme.com"})
        assert resp.status_code == 422

    async def test_422_on_empty_body(self, client):
        resp = await client.post(ANALYZE_URL, json={})
        assert resp.status_code == 422

    async def test_contact_email_alone_satisfies_identifier(
        self, client, mock_analyze_lead_use_case
    ):
        mock_analyze_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "contact_email": "jane@acme.com",
        })
        assert resp.status_code == 202

    async def test_linkedin_url_alone_satisfies_identifier(
        self, client, mock_analyze_lead_use_case
    ):
        mock_analyze_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "linkedin_url": "https://linkedin.com/in/janedoe",
        })
        assert resp.status_code == 202

    async def test_company_name_alone_satisfies_identifier(
        self, client, mock_analyze_lead_use_case
    ):
        mock_analyze_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "company_name": "Acme Corp",
        })
        assert resp.status_code == 202

    async def test_cache_hit_response_flagged(self, client, mock_analyze_lead_use_case):
        cached_response = {**LEAD_RESPONSE, "cache_hit": True}
        mock_analyze_lead_use_case.execute.return_value = cached_response
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "company_url": "https://acme.com",
        })
        assert resp.json()["cache_hit"] is True

    async def test_partial_response_when_errors_present(
        self, client, mock_analyze_lead_use_case
    ):
        partial = {**LEAD_RESPONSE, "errors": ["signal_detection: timeout"]}
        mock_analyze_lead_use_case.execute.return_value = partial
        resp = await client.post(ANALYZE_URL, json={
            "lead_id": "lead_001",
            "company_url": "https://acme.com",
        })
        assert resp.status_code == 202
        assert len(resp.json()["errors"]) == 1


# ── GET /api/v1/lead/{lead_id} ────────────────────────────────────────────────

class TestGetLeadReport:
    async def test_returns_200_when_found(self, client, mock_get_lead_use_case):
        mock_get_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.get(GET_URL.format(lead_id="lead_001"))
        assert resp.status_code == 200

    async def test_response_shape_matches_schema(self, client, mock_get_lead_use_case):
        mock_get_lead_use_case.execute.return_value = LEAD_RESPONSE
        resp = await client.get(GET_URL.format(lead_id="lead_001"))
        data = resp.json()
        assert "lead_id" in data
        assert "status" in data
        assert "opportunity_score" in data

    async def test_404_when_not_found(self, client, mock_get_lead_use_case):
        mock_get_lead_use_case.execute.return_value = None
        resp = await client.get(GET_URL.format(lead_id="nonexistent"))
        assert resp.status_code == 404

    async def test_get_uses_path_param_as_lead_id(
        self, client, mock_get_lead_use_case
    ):
        mock_get_lead_use_case.execute.return_value = LEAD_RESPONSE
        await client.get(GET_URL.format(lead_id="lead_specific"))
        call_args = mock_get_lead_use_case.execute.call_args
        # The lead_id should be passed to execute
        assert "lead_specific" in str(call_args)


# ── Health endpoint sanity ────────────────────────────────────────────────────

class TestHealth:
    async def test_health_returns_200(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
