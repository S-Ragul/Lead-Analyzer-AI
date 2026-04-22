from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    OPENAI_API_KEY: str
    PERPLEXITY_API_KEY: str
    TAVILY_API_KEY: str
    FIRECRAWL_API_KEY: str
    DATABASE_URL: str
    REDIS_URL: str
    MILVUS_HOST: str = "localhost"
    MILVUS_PORT: int = 19530
    BGE_M3_HOST: str = "http://localhost:8080"
    BGE_M3_EMBEDDING_DIM: int = 1024
    CACHE_TTL_DAYS: int = 7
    LOG_LEVEL: str = "INFO"
    ENVIRONMENT: str = "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
