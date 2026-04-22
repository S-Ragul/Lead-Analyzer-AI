"""
Integration test fixtures.

Strategy:
  - Override FastAPI dependency injection to inject fully mocked use cases.
  - Use httpx.AsyncClient as the HTTP test client.
  - No real PostgreSQL, Milvus, or Redis required for these tests.
  - Mark tests that DO need real infrastructure with @pytest.mark.integration.

Environment variable TEST_DATABASE_URL can be set to run against a real DB.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock
from httpx import AsyncClient, ASGITransport

from src.presentation.main import create_app


@pytest.fixture
def mock_analyze_lead_use_case():
    uc = MagicMock()
    uc.execute = AsyncMock()
    return uc


@pytest.fixture
def mock_get_lead_use_case():
    uc = MagicMock()
    uc.execute = AsyncMock()
    return uc


@pytest.fixture
def mock_analyze_prospect_use_case():
    uc = MagicMock()
    uc.execute = AsyncMock()
    return uc


@pytest.fixture
def mock_get_prospect_use_case():
    uc = MagicMock()
    uc.execute = AsyncMock()
    return uc


@pytest.fixture
def mock_analyze_opportunity_use_case():
    uc = MagicMock()
    uc.execute = AsyncMock()
    return uc


@pytest.fixture
def mock_get_opportunity_use_case():
    uc = MagicMock()
    uc.execute = AsyncMock()
    return uc


@pytest_asyncio.fixture
async def client(
    mock_analyze_lead_use_case,
    mock_get_lead_use_case,
    mock_analyze_prospect_use_case,
    mock_get_prospect_use_case,
    mock_analyze_opportunity_use_case,
    mock_get_opportunity_use_case,
):
    """
    AsyncClient wired to the FastAPI app with all use cases mocked.
    The lifespan (DB/Milvus init) is skipped via dependency overrides.
    """
    from src.presentation import dependencies

    app = create_app()

    app.dependency_overrides[dependencies.get_analyze_lead_use_case] = (
        lambda: mock_analyze_lead_use_case
    )
    app.dependency_overrides[dependencies.get_get_lead_report_use_case] = (
        lambda: mock_get_lead_use_case
    )
    app.dependency_overrides[dependencies.get_analyze_prospect_use_case] = (
        lambda: mock_analyze_prospect_use_case
    )
    app.dependency_overrides[dependencies.get_get_prospect_report_use_case] = (
        lambda: mock_get_prospect_use_case
    )
    app.dependency_overrides[dependencies.get_analyze_opportunity_use_case] = (
        lambda: mock_analyze_opportunity_use_case
    )
    app.dependency_overrides[dependencies.get_get_opportunity_report_use_case] = (
        lambda: mock_get_opportunity_use_case
    )

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac

    app.dependency_overrides.clear()
