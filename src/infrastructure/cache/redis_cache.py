from __future__ import annotations

import json

import redis.asyncio as redis

from src.domain.interfaces.services.cache_service import ICacheService


class RedisCache(ICacheService):
    def __init__(self, redis_url: str) -> None:
        self._client = redis.from_url(redis_url, decode_responses=True)

    async def get(self, key: str) -> dict | None:
        value = await self._client.get(key)
        if value is None:
            return None
        return json.loads(value)

    async def set(self, key: str, value: dict, ttl_seconds: int) -> None:
        await self._client.setex(key, ttl_seconds, json.dumps(value, default=str))

    async def delete(self, key: str) -> None:
        await self._client.delete(key)

    async def close(self) -> None:
        await self._client.aclose()
