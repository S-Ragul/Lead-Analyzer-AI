from __future__ import annotations

import httpx

from src.domain.interfaces.services.embedding_service import IEmbeddingService


class BGEM3Client(IEmbeddingService):
    """
    HTTP client for the self-hosted BGE-M3 embedding server.

    Supports both dense-only and dense+sparse embedding retrieval.
    The embedding server returns both dense and sparse vectors on every call;
    the dense-only methods (embed / embed_batch) simply discard the sparse part
    for backward compatibility with collections that do not use sparse vectors
    (engagement_docs, company_profiles).
    """

    def __init__(self, host: str) -> None:
        self._host = host.rstrip("/")
        self._dim = 1024

    # ------------------------------------------------------------------
    # Internal: call the embedding server and return the full response
    # ------------------------------------------------------------------

    async def _call_embed(self, texts: list[str]) -> dict:
        """POST to /embed and return the parsed JSON response dict."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self._host}/embed",
                json={"texts": texts},
            )
            response.raise_for_status()
            return response.json()

    # ------------------------------------------------------------------
    # Dense-only methods (backward compatible)
    # ------------------------------------------------------------------

    async def embed(self, text: str) -> list[float]:
        results = await self.embed_batch([text])
        return results[0]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        data = await self._call_embed(texts)
        return data["embeddings"]

    # ------------------------------------------------------------------
    # Dense + Sparse methods (for hybrid search collections)
    # ------------------------------------------------------------------

    async def embed_with_sparse(self, text: str) -> tuple[list[float], dict]:
        """
        Embed a single text and return (dense_vector, sparse_dict).

        sparse_dict format: {"indices": [int, ...], "values": [float, ...]}
        """
        results = await self.embed_batch_with_sparse([text])
        return results[0]

    async def embed_batch_with_sparse(
        self, texts: list[str]
    ) -> list[tuple[list[float], dict]]:
        """
        Embed a batch of texts and return list of (dense_vector, sparse_dict) tuples.

        sparse_dict format: {"indices": [int, ...], "values": [float, ...]}
        """
        data = await self._call_embed(texts)
        dense_list = data["embeddings"]
        sparse_list = data.get("sparse_embeddings", [])

        results: list[tuple[list[float], dict]] = []
        for i, dense in enumerate(dense_list):
            if i < len(sparse_list):
                sparse = sparse_list[i]
            else:
                sparse = {"indices": [], "values": []}
            results.append((dense, sparse))
        return results

    @property
    def dimension(self) -> int:
        return self._dim
