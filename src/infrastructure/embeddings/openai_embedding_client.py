from __future__ import annotations

from openai import AsyncOpenAI

from src.domain.interfaces.services.embedding_service import IEmbeddingService


class OpenAIEmbeddingClient(IEmbeddingService):
    """
    OpenAI text-embedding-3-small with dimensions=1024.
    Matches the Milvus collection schema (dim=1024) and uses Matryoshka
    truncation — no re-indexing needed if dimensions are later adjusted.
    """

    def __init__(self, api_key: str, model: str = "text-embedding-3-small", dimensions: int = 1024) -> None:
        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model
        self._dimensions = dimensions

    async def embed(self, text: str) -> list[float]:
        results = await self.embed_batch([text])
        return results[0]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.embeddings.create(
            model=self._model,
            input=texts,
            dimensions=self._dimensions,
        )
        return [item.embedding for item in response.data]

    @property
    def dimension(self) -> int:
        return self._dimensions
