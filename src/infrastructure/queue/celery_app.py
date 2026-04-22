"""
Celery application — Redis broker, Redis backend.

Used for long-running background enrichment jobs (Phase 5+).
Agents run synchronously inside the LangGraph orchestrators for Stage 1–3;
Celery handles async re-enrichment, batch processing, and scheduled tasks.

Usage:
    # Start worker
    celery -A src.infrastructure.queue.celery_app worker --loglevel=info

    # Dispatch a task
    from src.infrastructure.queue.celery_app import enrich_lead_background
    enrich_lead_background.delay(lead_id="lead_abc123")
"""

from __future__ import annotations

import logging
import os

from celery import Celery

logger = logging.getLogger(__name__)

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "sales_intelligence",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Task behavior
    task_acks_late=True,           # Re-queue on worker crash
    task_reject_on_worker_lost=True,
    task_track_started=True,
    # Result TTL: 7 days
    result_expires=7 * 24 * 3600,
    # Retry policy
    task_max_retries=3,
    task_default_retry_delay=60,   # seconds
    # Worker
    worker_prefetch_multiplier=1,  # Fair dispatch for long-running tasks
)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    name="sales_intelligence.enrich_lead_background",
)
def enrich_lead_background(self, lead_id: str) -> dict:
    """
    Re-enrich a lead report in the background.

    Called when a Stage 1 result has low confidence and needs re-processing
    without blocking the original request. Wires up the full orchestrator
    stack internally to avoid circular imports at module load time.

    Args:
        lead_id: The lead_id of the existing lead record to re-enrich.

    Returns:
        dict with keys: lead_id, status, opportunity_score
    """
    import asyncio
    try:
        from src.infrastructure.queue._tasks import run_enrich_lead
        result = asyncio.run(run_enrich_lead(lead_id))
        return result
    except Exception as exc:
        logger.error(f"enrich_lead_background failed for {lead_id}: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    name="sales_intelligence.enrich_prospect_background",
)
def enrich_prospect_background(self, prospect_id: str) -> dict:
    """
    Re-enrich a prospect report in the background.

    Called when a Stage 2 result has unfilled gaps after initial enrichment.

    Args:
        prospect_id: The prospect_id of the existing prospect record.

    Returns:
        dict with keys: prospect_id, gaps_filled, opportunity_score
    """
    import asyncio
    try:
        from src.infrastructure.queue._tasks import run_enrich_prospect
        result = asyncio.run(run_enrich_prospect(prospect_id))
        return result
    except Exception as exc:
        logger.error(f"enrich_prospect_background failed for {prospect_id}: {exc}")
        raise self.retry(exc=exc)
