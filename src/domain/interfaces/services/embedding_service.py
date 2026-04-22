from __future__ import annotations
from abc import ABC, abstractmethod


class IEmbeddingService(ABC):
    @abstractmethod
    async def embed(self, text: str) -> list[float]: ...

    @abstractmethod
    async def embed_batch(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    async def embed_with_sparse(self, text: str) -> tuple[list[float], dict]:
        """
        Embed a single text and return both dense and sparse vectors.

        Returns:
            Tuple of (dense_embedding, sparse_dict) where sparse_dict has
            the format {"indices": [int, ...], "values": [float, ...]}.
        """
        ...

    @abstractmethod
    async def embed_batch_with_sparse(
        self, texts: list[str]
    ) -> list[tuple[list[float], dict]]:
        """
        Embed a batch of texts and return both dense and sparse vectors.

        Returns:
            List of (dense_embedding, sparse_dict) tuples.
        """
        ...

    @property
    @abstractmethod
    def dimension(self) -> int: ...
