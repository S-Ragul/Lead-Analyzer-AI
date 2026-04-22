from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.infrastructure.db.postgres.connection import dispose_engine, init_engine
from src.infrastructure.vector_db.milvus.client import MilvusClient
from src.infrastructure.vector_db.milvus.collections import initialize_all_collections
from src.presentation.api.v1.router import router as api_v1_router
from src.presentation.config import get_settings

# Configure logging early so all module-level loggers inherit the level
_settings = get_settings()
logging.basicConfig(
    level=getattr(logging, _settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
# Silence noisy third-party loggers
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("pymilvus").setLevel(logging.WARNING)
logging.getLogger("watchfiles").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


_milvus_client: MilvusClient | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _milvus_client
    settings = get_settings()

    # PostgreSQL
    init_engine(settings.DATABASE_URL)

    # Milvus — connect and ensure all 5 collections exist
    _milvus_client = MilvusClient(host=settings.MILVUS_HOST, port=settings.MILVUS_PORT)
    _milvus_client.connect()
    initialize_all_collections()

    logger.info("Application started")
    yield

    # Shutdown
    if _milvus_client:
        _milvus_client.disconnect()
    await dispose_engine()
    logger.info("Application stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Sales Intelligence Engine",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_v1_router, prefix="/api/v1")

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "version": "1.0.0"}

    return app


app = create_app()
