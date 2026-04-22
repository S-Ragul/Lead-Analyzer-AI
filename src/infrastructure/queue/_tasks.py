"""
Background task implementations for Celery workers.

These functions are called by the Celery task stubs in celery_app.py.
They wire up infrastructure dependencies manually (no FastAPI DI available
in the Celery worker process) and perform Milvus embedding + Redis caching
after the main API response has already been returned.
"""
from __future__ import annotations

import dataclasses
import logging
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _session_ctx(database_url: str):
    """Create a short-lived AsyncSession for the Celery worker process."""
    engine = create_async_engine(database_url, pool_size=2, max_overflow=0, echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await engine.dispose()


def _build_rag_and_cache(settings):
    """Instantiate RAGPipeline and RedisCache from settings."""
    from src.application.pipelines.rag_pipeline import RAGPipeline
    from src.infrastructure.cache.redis_cache import RedisCache
    from src.infrastructure.embeddings.openai_embedding_client import OpenAIEmbeddingClient
    from src.infrastructure.llm.openai_client import OpenAIClient
    from src.infrastructure.vector_db.milvus.knowledge_base_repo import MilvusKnowledgeBaseRepository

    knowledge_base = MilvusKnowledgeBaseRepository(
        host=settings.MILVUS_HOST,
        port=settings.MILVUS_PORT,
    )
    embedding_service = OpenAIEmbeddingClient(api_key=settings.OPENAI_API_KEY)
    llm_service = OpenAIClient(api_key=settings.OPENAI_API_KEY)
    rag = RAGPipeline(
        knowledge_base=knowledge_base,
        embedding_service=embedding_service,
        llm_service=llm_service,
    )
    cache = RedisCache(redis_url=settings.REDIS_URL)
    return rag, cache


async def run_embed_and_cache_lead(lead_id: str, domain: str, cache_key: str) -> dict:
    """
    Fetch lead report from PostgreSQL, embed in Milvus, set Redis cache.
    Runs in Celery worker after the API response has been returned.
    """
    from src.infrastructure.db.postgres.repositories.lead_repository import PostgresLeadRepository
    from src.presentation.config import get_settings

    settings = get_settings()
    logger.info(f"[bg] embed_and_cache_lead | lead_id={lead_id!r} domain={domain!r}")

    async with _session_ctx(settings.DATABASE_URL) as session:
        repo = PostgresLeadRepository(session, cache_ttl_days=settings.CACHE_TTL_DAYS)
        report = await repo.get_by_lead_id(lead_id)

    if not report:
        logger.error(f"[bg] embed_and_cache_lead: lead_id={lead_id!r} not found in DB — skipping")
        return {"status": "not_found", "lead_id": lead_id}

    rag, cache = _build_rag_and_cache(settings)
    try:
        await rag.embed_and_store_lead(lead_id, report, domain)
        logger.info(f"[bg] embed_and_cache_lead → Milvus done for lead_id={lead_id!r}")

        await cache.set(cache_key, dataclasses.asdict(report), ttl_seconds=7 * 86400)
        logger.info(f"[bg] embed_and_cache_lead → Redis cached at key={cache_key!r}")
    finally:
        await cache.close()

    return {"status": "ok", "lead_id": lead_id}


async def run_embed_and_cache_prospect(prospect_id: str, domain: str, cache_key: str) -> dict:
    """
    Fetch prospect report from PostgreSQL, embed in Milvus (+ JD if present), set Redis cache.
    Runs in Celery worker after the API response has been returned.
    """
    from src.infrastructure.db.postgres.repositories.prospect_repository import PostgresProspectRepository
    from src.presentation.config import get_settings

    settings = get_settings()
    logger.info(f"[bg] embed_and_cache_prospect | prospect_id={prospect_id!r} domain={domain!r}")

    async with _session_ctx(settings.DATABASE_URL) as session:
        repo = PostgresProspectRepository(session)
        report = await repo.get_by_prospect_id(prospect_id)

    if not report:
        logger.error(f"[bg] embed_and_cache_prospect: prospect_id={prospect_id!r} not found — skipping")
        return {"status": "not_found", "prospect_id": prospect_id}

    rag, cache = _build_rag_and_cache(settings)
    try:
        await rag.embed_and_store_prospect(prospect_id, report, domain)
        logger.info(f"[bg] embed_and_cache_prospect → Milvus prospect done for {prospect_id!r}")

        if report.jd_analysis:
            await rag.embed_and_store_jd(
                lead_id=report.lead_id,
                prospect_id=prospect_id,
                domain=domain,
                jd_analysis=report.jd_analysis,
            )
            logger.info(f"[bg] embed_and_cache_prospect → Milvus JD done for {prospect_id!r}")

        await cache.set(cache_key, dataclasses.asdict(report), ttl_seconds=7 * 86400)
        logger.info(f"[bg] embed_and_cache_prospect → Redis cached at key={cache_key!r}")
    finally:
        await cache.close()

    return {"status": "ok", "prospect_id": prospect_id}


async def run_embed_and_cache_opportunity(opportunity_id: str, cache_key: str) -> dict:
    """
    Fetch opportunity report from PostgreSQL and set Redis cache.
    (No Milvus embedding for opportunities — cache only.)
    Runs in Celery worker after the API response has been returned.
    """
    from src.infrastructure.db.postgres.repositories.opportunity_repository import PostgresOpportunityRepository
    from src.infrastructure.cache.redis_cache import RedisCache
    from src.presentation.config import get_settings

    settings = get_settings()
    logger.info(f"[bg] embed_and_cache_opportunity | opportunity_id={opportunity_id!r}")

    async with _session_ctx(settings.DATABASE_URL) as session:
        repo = PostgresOpportunityRepository(session)
        report = await repo.get_by_opportunity_id(opportunity_id)

    if not report:
        logger.error(f"[bg] embed_and_cache_opportunity: {opportunity_id!r} not found — skipping")
        return {"status": "not_found", "opportunity_id": opportunity_id}

    cache = RedisCache(redis_url=settings.REDIS_URL)
    try:
        await cache.set(cache_key, dataclasses.asdict(report), ttl_seconds=7 * 86400)
        logger.info(f"[bg] embed_and_cache_opportunity → Redis cached at key={cache_key!r}")
    finally:
        await cache.close()

    return {"status": "ok", "opportunity_id": opportunity_id}
