"""
BGE-M3 Embedding Server — FastAPI service for dense + sparse embeddings.

Loads the BAAI/bge-m3 model on startup and exposes two endpoints:
    POST /embed   — returns dense and sparse embeddings for a list of texts
    GET  /health  — liveness probe for Docker healthcheck

Response contract:
    {
        "embeddings": [[float, ...], ...],
        "sparse_embeddings": [
            {"indices": [int, ...], "values": [float, ...]},
            ...
        ]
    }
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global model reference — loaded once at startup
# ---------------------------------------------------------------------------
_model = None


def _load_model():
    """Load the BAAI/bge-m3 model with CPU-only inference."""
    global _model
    from FlagEmbedding import BGEM3FlagModel

    cache_dir = os.environ.get("MODEL_CACHE_DIR", "/model-cache")
    logger.info("Loading BAAI/bge-m3 model (cache_dir=%s) ...", cache_dir)
    _model = BGEM3FlagModel(
        "BAAI/bge-m3",
        use_fp16=False,  # CPU does not support fp16
        cache_dir=cache_dir,
    )
    logger.info("BAAI/bge-m3 model loaded successfully.")


# ---------------------------------------------------------------------------
# Lifespan — load model on startup
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_model()
    yield


app = FastAPI(title="BGE-M3 Embedding Server", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class EmbedRequest(BaseModel):
    texts: list[str]


class SparseEntry(BaseModel):
    indices: list[int]
    values: list[float]


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]
    sparse_embeddings: list[SparseEntry]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.post("/embed", response_model=EmbedResponse)
async def embed(request: EmbedRequest):
    """
    Encode a batch of texts and return both dense and sparse (lexical weight)
    embeddings.

    The FlagEmbedding BGEM3FlagModel.encode() returns a dict with:
        - "dense_vecs": numpy array of shape (N, 1024)
        - "lexical_weights": list of dicts {token_id: weight, ...}

    We convert lexical_weights from {int: float, ...} dicts into the
    {"indices": [...], "values": [...]} format for JSON serialization and
    direct compatibility with Milvus SPARSE_FLOAT_VECTOR insertion.
    """
    if not request.texts:
        return EmbedResponse(embeddings=[], sparse_embeddings=[])

    output = _model.encode(
        request.texts,
        return_dense=True,
        return_sparse=True,
        return_colbert_vecs=False,
    )

    # Dense vectors: numpy array -> list of lists
    dense = output["dense_vecs"].tolist()

    # Sparse vectors: list of {token_id: weight} dicts -> list of SparseEntry
    sparse_entries: list[SparseEntry] = []
    for weights_dict in output["lexical_weights"]:
        if weights_dict:
            indices = [int(k) for k in weights_dict.keys()]
            values = [float(v) for v in weights_dict.values()]
        else:
            indices = []
            values = []
        sparse_entries.append(SparseEntry(indices=indices, values=values))

    return EmbedResponse(embeddings=dense, sparse_embeddings=sparse_entries)


@app.get("/health")
async def health():
    """Liveness probe for Docker healthcheck."""
    return {"status": "ok"}
