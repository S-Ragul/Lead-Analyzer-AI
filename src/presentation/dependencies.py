from __future__ import annotations

from collections.abc import AsyncGenerator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.interfaces.repositories.lead_repository import ILeadRepository
from src.domain.interfaces.repositories.opportunity_repository import IOpportunityRepository
from src.domain.interfaces.repositories.prospect_repository import IProspectRepository
from src.domain.interfaces.services.cache_service import ICacheService
from src.domain.interfaces.services.embedding_service import IEmbeddingService
from src.domain.interfaces.services.llm_service import ILLMService
from src.domain.interfaces.services.scraping_service import IScrapingService
from src.domain.interfaces.services.search_service import ISearchService
from src.infrastructure.cache.redis_cache import RedisCache
from src.infrastructure.db.postgres.connection import get_async_session
from src.infrastructure.db.postgres.repositories.lead_repository import PostgresLeadRepository
from src.infrastructure.db.postgres.repositories.opportunity_repository import (
    PostgresOpportunityRepository,
)
from src.infrastructure.db.postgres.repositories.prospect_repository import (
    PostgresProspectRepository,
)
from src.infrastructure.embeddings.bge_m3_client import BGEM3Client
from src.infrastructure.llm.openai_client import OpenAIClient
from src.infrastructure.tools.firecrawl import FirecrawlService
from src.infrastructure.tools.perplexity import PerplexityService
from src.infrastructure.tools.tavily import TavilyService
from src.presentation.config import Settings, get_settings

# ---------------------------------------------------------------------------
# Settings dependency
# ---------------------------------------------------------------------------


def get_settings_dep() -> Settings:
    return get_settings()


# ---------------------------------------------------------------------------
# Database session dependency
# ---------------------------------------------------------------------------


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_async_session():
        yield session


# ---------------------------------------------------------------------------
# Repository dependencies
# ---------------------------------------------------------------------------


def get_lead_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> ILeadRepository:
    return PostgresLeadRepository(session, cache_ttl_days=settings.CACHE_TTL_DAYS)


def get_prospect_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IProspectRepository:
    return PostgresProspectRepository(session)


def get_opportunity_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IOpportunityRepository:
    return PostgresOpportunityRepository(session)


# ---------------------------------------------------------------------------
# Knowledge base dependency (Track C implementation — lazy import to avoid
# hard dependency at startup when the Milvus adapter is not yet present)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_knowledge_base():
    """
    Returns the KnowledgeBaseRepo singleton.

    MilvusClient.connect() must be called at app startup before this is invoked.
    The pymilvus Collection() calls inside KnowledgeBaseRepo use the default
    connection established by MilvusClient.connect().
    """
    from src.infrastructure.vector_db.milvus.knowledge_base_repo import KnowledgeBaseRepo
    return KnowledgeBaseRepo()


# ---------------------------------------------------------------------------
# Search, scraping, LLM, embedding, and cache service singletons
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _get_perplexity_service() -> PerplexityService:
    settings = get_settings()
    return PerplexityService(api_key=settings.PERPLEXITY_API_KEY)


@lru_cache(maxsize=1)
def _get_tavily_service() -> TavilyService:
    settings = get_settings()
    return TavilyService(api_key=settings.TAVILY_API_KEY)


def get_search_services() -> list[ISearchService]:
    return [_get_perplexity_service(), _get_tavily_service()]


@lru_cache(maxsize=1)
def _get_firecrawl_service() -> FirecrawlService:
    settings = get_settings()
    return FirecrawlService(api_key=settings.FIRECRAWL_API_KEY)


def get_scraping_service() -> IScrapingService:
    return _get_firecrawl_service()


@lru_cache(maxsize=1)
def _get_openai_client() -> OpenAIClient:
    settings = get_settings()
    return OpenAIClient(api_key=settings.OPENAI_API_KEY)


def get_llm_service() -> ILLMService:
    return _get_openai_client()


@lru_cache(maxsize=1)
def _get_bge_m3_client() -> BGEM3Client:
    settings = get_settings()
    return BGEM3Client(host=settings.BGE_M3_HOST)


def get_embedding_service() -> IEmbeddingService:
    return _get_bge_m3_client()


@lru_cache(maxsize=1)
def _get_redis_cache() -> RedisCache:
    settings = get_settings()
    return RedisCache(redis_url=settings.REDIS_URL)


def get_redis_cache() -> ICacheService:
    return _get_redis_cache()


# ---------------------------------------------------------------------------
# Lead use case dependencies
# ---------------------------------------------------------------------------


def get_analyze_lead_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> "AnalyzeLeadUseCase":
    from src.application.agents.company_research_agent import CompanyResearchAgent
    from src.application.agents.prospect_profile_agent import ProspectProfileAgent
    from src.application.agents.signal_detection_agent import SignalDetectionAgent
    from src.application.agents.decision_hierarchy_agent import DecisionHierarchyAgent
    from src.application.orchestrators.lead_orchestrator import LeadOrchestrator
    from src.application.use_cases.lead.analyze_lead import AnalyzeLeadUseCase
    from src.application.pipelines.tool_router import ToolRouter
    from src.application.pipelines.rag_pipeline import RAGPipeline
    from src.application.pipelines.signal_scoring_engine import SignalScoringEngine
    from src.infrastructure.db.postgres.repositories.lead_repository import PostgresLeadRepository

    llm = get_llm_service()
    tool_router = ToolRouter(
        search_services=get_search_services(),
        scraping_service=get_scraping_service(),
    )
    rag = RAGPipeline(
        knowledge_base=get_knowledge_base(),
        embedding_service=get_embedding_service(),
        llm_service=llm,
    )

    orchestrator = LeadOrchestrator(
        company_research_agent=CompanyResearchAgent(llm=llm, tool_router=tool_router),
        prospect_profile_agent=ProspectProfileAgent(llm=llm, tool_router=tool_router),
        signal_detection_agent=SignalDetectionAgent(llm=llm, tool_router=tool_router),
        decision_hierarchy_agent=DecisionHierarchyAgent(llm=llm, tool_router=tool_router),
        rag_pipeline=rag,
        signal_scoring_engine=SignalScoringEngine(),
        lead_repository=PostgresLeadRepository(session, cache_ttl_days=settings.CACHE_TTL_DAYS),
        redis_cache=get_redis_cache(),
    )
    return AnalyzeLeadUseCase(lead_orchestrator=orchestrator)


def get_get_lead_report_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> "GetLeadReportUseCase":
    from src.application.use_cases.lead.get_lead_report import GetLeadReportUseCase
    from src.infrastructure.db.postgres.repositories.lead_repository import PostgresLeadRepository
    return GetLeadReportUseCase(
        lead_repository=PostgresLeadRepository(session, cache_ttl_days=settings.CACHE_TTL_DAYS),
    )


def get_list_leads_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> "ListLeadsUseCase":
    from src.application.use_cases.lead.list_leads import ListLeadsUseCase
    from src.infrastructure.db.postgres.repositories.lead_repository import PostgresLeadRepository
    return ListLeadsUseCase(
        lead_repository=PostgresLeadRepository(session, cache_ttl_days=settings.CACHE_TTL_DAYS),
    )


# ---------------------------------------------------------------------------
# Prospect use case dependencies
# ---------------------------------------------------------------------------


def get_analyze_prospect_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> "AnalyzeProspectUseCase":
    from src.application.agents.company_research_agent import CompanyResearchAgent
    from src.application.agents.prospect_profile_agent import ProspectProfileAgent
    from src.application.agents.signal_detection_agent import SignalDetectionAgent
    from src.application.agents.decision_hierarchy_agent import DecisionHierarchyAgent
    from src.application.agents.jd_analyzer_agent import JDAnalyzerAgent
    from src.application.orchestrators.prospect_orchestrator import ProspectOrchestrator
    from src.application.use_cases.prospect.analyze_prospect import AnalyzeProspectUseCase
    from src.application.pipelines.tool_router import ToolRouter
    from src.application.pipelines.rag_pipeline import RAGPipeline
    from src.application.pipelines.signal_scoring_engine import SignalScoringEngine
    from src.infrastructure.db.postgres.repositories.lead_repository import PostgresLeadRepository
    from src.infrastructure.db.postgres.repositories.prospect_repository import PostgresProspectRepository

    llm = get_llm_service()
    tool_router = ToolRouter(
        search_services=get_search_services(),
        scraping_service=get_scraping_service(),
    )
    rag = RAGPipeline(
        knowledge_base=get_knowledge_base(),
        embedding_service=get_embedding_service(),
        llm_service=llm,
    )

    orchestrator = ProspectOrchestrator(
        company_research_agent=CompanyResearchAgent(llm=llm, tool_router=tool_router),
        prospect_profile_agent=ProspectProfileAgent(llm=llm, tool_router=tool_router),
        signal_detection_agent=SignalDetectionAgent(llm=llm, tool_router=tool_router),
        decision_hierarchy_agent=DecisionHierarchyAgent(llm=llm, tool_router=tool_router),
        jd_analyzer_agent=JDAnalyzerAgent(llm=llm, tool_router=tool_router),
        rag_pipeline=rag,
        signal_scoring_engine=SignalScoringEngine(),
        lead_repository=PostgresLeadRepository(session, cache_ttl_days=settings.CACHE_TTL_DAYS),
        prospect_repository=PostgresProspectRepository(session),
        redis_cache=get_redis_cache(),
    )
    return AnalyzeProspectUseCase(prospect_orchestrator=orchestrator)


def get_get_prospect_report_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> "GetProspectReportUseCase":
    from src.application.use_cases.prospect.get_prospect_report import GetProspectReportUseCase
    from src.infrastructure.db.postgres.repositories.prospect_repository import PostgresProspectRepository
    return GetProspectReportUseCase(
        prospect_repository=PostgresProspectRepository(session),
    )


# ---------------------------------------------------------------------------
# Opportunity use case dependencies
# ---------------------------------------------------------------------------


def get_analyze_opportunity_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> "AnalyzeOpportunityUseCase":
    from src.application.orchestrators.opportunity_orchestrator import OpportunityOrchestrator
    from src.application.use_cases.opportunity.analyze_opportunity import AnalyzeOpportunityUseCase
    from src.application.pipelines.rag_pipeline import RAGPipeline
    from src.application.pipelines.signal_scoring_engine import SignalScoringEngine
    from src.infrastructure.db.postgres.repositories.prospect_repository import PostgresProspectRepository
    from src.infrastructure.db.postgres.repositories.opportunity_repository import PostgresOpportunityRepository

    rag = RAGPipeline(
        knowledge_base=get_knowledge_base(),
        embedding_service=get_embedding_service(),
        llm_service=get_llm_service(),
    )

    orchestrator = OpportunityOrchestrator(
        rag_pipeline=rag,
        signal_scoring_engine=SignalScoringEngine(),
        prospect_repository=PostgresProspectRepository(session),
        opportunity_repository=PostgresOpportunityRepository(session),
        redis_cache=get_redis_cache(),
    )
    return AnalyzeOpportunityUseCase(opportunity_orchestrator=orchestrator)


def get_get_opportunity_report_use_case(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> "GetOpportunityReportUseCase":
    from src.application.use_cases.opportunity.get_opportunity_report import GetOpportunityReportUseCase
    from src.infrastructure.db.postgres.repositories.opportunity_repository import PostgresOpportunityRepository
    return GetOpportunityReportUseCase(
        opportunity_repository=PostgresOpportunityRepository(session),
    )
