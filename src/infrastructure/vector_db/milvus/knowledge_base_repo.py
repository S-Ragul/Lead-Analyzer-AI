from __future__ import annotations
import asyncio
import logging
from typing import Any
from pymilvus import Collection, AnnSearchRequest, WeightedRanker
from src.domain.interfaces.repositories.knowledge_base import IKnowledgeBase

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valid filter key sets per collection
# ---------------------------------------------------------------------------

LEAD_PROSPECT_VALID_FILTERS = frozenset({
    "lead_id", "prospect_id", "category", "domain", "industry",
    "company_size_range", "region", "country", "stage",
    "opportunity_score__gte", "opportunity_score__lte",
    "confidence__gte", "confidence__lte",
    "has_jd", "jd_domain_area", "jd_seniority", "tech_stack_tags",
    "stage__in", "region__in", "category__in",
})

JD_VALID_FILTERS = frozenset({
    "prospect_id", "lead_id", "domain", "section",
    "seniority", "domain_area", "tech_stack_tags", "urgency",
    "section__in",
})

ENGAGEMENT_VALID_FILTERS = frozenset({
    "lead_id", "prospect_id", "domain", "doc_type",
    "sentiment", "outcome",
    "doc_type__in", "sentiment__in",
})

COMPANY_VALID_FILTERS = frozenset({
    "domain", "industry", "company_size_range", "region",
})


# ---------------------------------------------------------------------------
# Filter expression builder
# ---------------------------------------------------------------------------

def _fmt(value: Any) -> str:
    """Format a scalar value for a Milvus expression string."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        escaped = value.replace('"', '\\"')
        return f'"{escaped}"'
    return str(value)


def _build_expr(filters: dict[str, Any], valid_keys: frozenset[str]) -> str:
    """
    Convert a filter dict to a Milvus scalar expression string.

    Supported conventions:
        {"category": "company_info"}            -> category == "company_info"
        {"opportunity_score__gte": 60}          -> opportunity_score >= 60
        {"opportunity_score__lte": 100}         -> opportunity_score <= 100
        {"stage__in": ["lead", "prospect"]}     -> stage in ["lead", "prospect"]
        {"tech_stack_tags": "Python"}           -> tech_stack_tags like "%Python%"
        {"has_jd": True}                        -> has_jd == true
        Multiple conditions are combined with " and ".

    Raises:
        ValueError: If any key in filters is not in valid_keys.
    """
    unknown = set(filters.keys()) - valid_keys
    if unknown:
        raise ValueError(
            f"Unknown filter keys: {unknown}. "
            f"Valid keys for this collection: {valid_keys}"
        )

    parts: list[str] = []
    for key, value in filters.items():
        if key.endswith("__gte"):
            field = key[:-5]
            parts.append(f"{field} >= {_fmt(value)}")
        elif key.endswith("__lte"):
            field = key[:-5]
            parts.append(f"{field} <= {_fmt(value)}")
        elif key.endswith("__in"):
            field = key[:-4]
            formatted_list = "[" + ", ".join(_fmt(v) for v in value) + "]"
            parts.append(f"{field} in {formatted_list}")
        elif key == "tech_stack_tags":
            # Substring match — tech_stack_tags stores comma-separated tags
            escaped = str(value).replace('"', '\\"')
            parts.append(f'tech_stack_tags like "%{escaped}%"')
        elif isinstance(value, bool):
            parts.append(f"{key} == {'true' if value else 'false'}")
        elif isinstance(value, str):
            escaped = value.replace('"', '\\"')
            parts.append(f'{key} == "{escaped}"')
        elif isinstance(value, (int, float)):
            parts.append(f"{key} == {value}")
        else:
            raise ValueError(
                f"Unsupported filter value type for key '{key}': {type(value).__name__}"
            )

    return " and ".join(parts) if parts else ""


# ---------------------------------------------------------------------------
# Internal ANN search helper (dense-only — for engagement_docs, company_profiles, jd_embeddings)
# ---------------------------------------------------------------------------

def _search_collection(
    collection_name: str,
    query_embedding: list[float],
    expr: str,
    top_k: int,
    output_fields: list[str],
) -> list[dict[str, Any]]:
    """
    Execute a Milvus ANN search (dense-only) and return a list of result dicts.

    Each dict contains all requested output_fields plus a "score" key
    (float, inner-product similarity).
    """
    collection = Collection(collection_name)
    collection.load()

    search_params = {"metric_type": "IP", "params": {"ef": 200}}

    results = collection.search(
        data=[query_embedding],
        anns_field="embedding",
        param=search_params,
        limit=top_k,
        expr=expr if expr else None,
        output_fields=output_fields,
    )

    hits: list[dict[str, Any]] = []
    for hit in results[0]:
        row: dict[str, Any] = {"score": hit.score}
        for field in output_fields:
            row[field] = hit.entity.get(field)
        hits.append(row)
    return hits


# ---------------------------------------------------------------------------
# Internal hybrid search helper (dense + sparse — for lead_profiles, prospect_profiles)
# ---------------------------------------------------------------------------

def _sparse_dict_to_milvus(sparse: dict) -> dict[int, float]:
    """
    Convert {"indices": [int, ...], "values": [float, ...]} to the
    {int: float} dict format that Milvus SPARSE_FLOAT_VECTOR expects.
    """
    indices = sparse.get("indices", [])
    values = sparse.get("values", [])
    return {int(idx): float(val) for idx, val in zip(indices, values)}


def _hybrid_search_collection(
    collection_name: str,
    query_dense: list[float],
    query_sparse: dict,
    expr: str,
    top_k: int,
    output_fields: list[str],
    dense_weight: float = 0.6,
    sparse_weight: float = 0.4,
) -> list[dict[str, Any]]:
    """
    Execute a Milvus hybrid search (dense + sparse with RRF/Weighted reranking)
    and return a list of result dicts.

    Uses AnnSearchRequest for each vector field and WeightedRanker to combine
    scores from both search paths.

    Args:
        collection_name: Target Milvus collection.
        query_dense: 1024-dimensional dense query vector.
        query_sparse: Sparse query dict {"indices": [...], "values": [...]}.
        expr: Scalar pre-filter expression string (may be empty).
        top_k: Number of results to return.
        output_fields: List of scalar fields to return.
        dense_weight: Weight for dense vector scores (default 0.6).
        sparse_weight: Weight for sparse vector scores (default 0.4).

    Returns:
        List of dicts with output fields + "score" key, ordered by combined score desc.
    """
    collection = Collection(collection_name)
    collection.load()

    # Dense search request
    dense_search = AnnSearchRequest(
        data=[query_dense],
        anns_field="embedding",
        param={"metric_type": "IP", "params": {"ef": 200}},
        limit=top_k,
        expr=expr if expr else None,
    )

    # Sparse search request — convert dict format to Milvus sparse format
    sparse_milvus = _sparse_dict_to_milvus(query_sparse)
    sparse_search = AnnSearchRequest(
        data=[sparse_milvus],
        anns_field="sparse_embedding",
        param={"metric_type": "IP"},
        limit=top_k,
        expr=expr if expr else None,
    )

    # Hybrid search with weighted reranking
    ranker = WeightedRanker(dense_weight, sparse_weight)

    results = collection.hybrid_search(
        reqs=[dense_search, sparse_search],
        ranker=ranker,
        limit=top_k,
        output_fields=output_fields,
    )

    hits: list[dict[str, Any]] = []
    for hit in results[0]:
        row: dict[str, Any] = {"score": hit.score}
        for field in output_fields:
            row[field] = hit.entity.get(field)
        hits.append(row)
    return hits


# ---------------------------------------------------------------------------
# KnowledgeBaseRepo — implements IKnowledgeBase
# ---------------------------------------------------------------------------

class KnowledgeBaseRepo(IKnowledgeBase):
    """
    Milvus infrastructure adapter implementing IKnowledgeBase.

    All insert methods build an ordered column list that matches the schema
    field order (auto_id primary key excluded), then call collection.insert().
    All search methods validate query dimensions and top_k, build the scalar
    filter expression, and delegate to _search_collection().
    """

    # Output fields returned by lead_profiles / prospect_profiles searches
    LEAD_OUTPUT_FIELDS: list[str] = [
        "chunk_text", "lead_id", "prospect_id", "category", "domain",
        "company_name", "industry", "company_size_range", "region", "country",
        "stage", "opportunity_score", "confidence", "has_jd",
        "jd_domain_area", "jd_seniority", "tech_stack_tags", "data_sources", "analyzed_at",
    ]

    # Output fields returned by jd_embeddings searches
    JD_OUTPUT_FIELDS: list[str] = [
        "chunk_text", "prospect_id", "lead_id", "domain", "company_name",
        "section", "seniority", "domain_area", "tech_stack_tags", "urgency", "created_at",
    ]

    # Output fields returned by engagement_docs searches
    ENGAGEMENT_OUTPUT_FIELDS: list[str] = [
        "chunk_text", "lead_id", "prospect_id", "domain", "company_name",
        "doc_type", "doc_date", "participants", "sentiment", "outcome",
        "chunk_index", "chunk_total",
    ]

    # Output fields returned by company_profiles searches
    COMPANY_OUTPUT_FIELDS: list[str] = [
        "chunk_text", "domain", "company_name", "page_url", "section_heading",
        "industry", "company_size_range", "region", "scraped_at", "chunk_index",
    ]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _validate_query(self, query_embedding: list[float], top_k: int) -> None:
        """Raise ValueError for invalid embedding dimension or top_k."""
        if len(query_embedding) != 1024:
            raise ValueError(
                f"query_embedding must have exactly 1024 dimensions, got {len(query_embedding)}"
            )
        if top_k < 1:
            raise ValueError(f"top_k must be >= 1, got {top_k}")

    # ------------------------------------------------------------------
    # INSERT — lead_profiles
    # ------------------------------------------------------------------

    async def insert_lead_profile(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
        sparse_embedding: dict | None = None,
    ) -> int:
        """
        Insert one category chunk into the ``lead_profiles`` collection.

        Schema field order (auto_id excluded):
            embedding, sparse_embedding, chunk_text, lead_id, prospect_id,
            category, domain, company_name, industry, company_size_range,
            region, country, stage, opportunity_score, confidence, has_jd,
            jd_domain_area, jd_seniority, tech_stack_tags, data_sources,
            analyzed_at

        Args:
            embedding: 1024-dimensional dense float vector.
            text: Serialized chunk text.
            metadata: Scalar metadata dict with required/optional keys.
            sparse_embedding: Optional sparse vector dict with format
                {"indices": [int, ...], "values": [float, ...]}. If None,
                an empty sparse vector is inserted.
        """
        required = {"lead_id", "category", "domain", "company_name", "stage", "analyzed_at"}
        missing = required - set(metadata.keys())
        if missing:
            raise ValueError(
                f"insert_lead_profile missing required metadata keys: {missing}"
            )

        # Convert sparse dict to Milvus-compatible {int: float} format
        if sparse_embedding and sparse_embedding.get("indices"):
            sparse_milvus = _sparse_dict_to_milvus(sparse_embedding)
        else:
            # Empty sparse vector — use a single dummy entry with zero weight
            # Milvus requires at least one entry in sparse vectors
            sparse_milvus = {0: 0.0}

        rows = [
            [embedding],
            [sparse_milvus],
            [text],
            [metadata["lead_id"]],
            [metadata.get("prospect_id", "")],
            [metadata["category"]],
            [metadata["domain"]],
            [metadata["company_name"]],
            [metadata.get("industry", "")],
            [metadata.get("company_size_range", "")],
            [metadata.get("region", "")],
            [metadata.get("country", "")],
            [metadata["stage"]],
            [int(metadata.get("opportunity_score", 0))],
            [float(metadata.get("confidence", 0.0))],
            [bool(metadata.get("has_jd", False))],
            [metadata.get("jd_domain_area", "")],
            [metadata.get("jd_seniority", "")],
            [metadata.get("tech_stack_tags", "")],
            [metadata.get("data_sources", "")],
            [metadata["analyzed_at"]],
        ]

        def _do_insert() -> int:
            col = Collection("lead_profiles")
            res = col.insert(rows)
            col.flush()
            return res.insert_count

        return await asyncio.to_thread(_do_insert)

    # ------------------------------------------------------------------
    # INSERT — prospect_profiles
    # ------------------------------------------------------------------

    async def insert_prospect_profile(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
        sparse_embedding: dict | None = None,
    ) -> int:
        """
        Insert one category chunk into the ``prospect_profiles`` collection.

        Schema field order (auto_id excluded):
            embedding, sparse_embedding, chunk_text, lead_id, prospect_id,
            category, domain, company_name, industry, company_size_range,
            region, country, stage, opportunity_score, confidence, has_jd,
            jd_domain_area, jd_seniority, tech_stack_tags, data_sources,
            analyzed_at

        Args:
            embedding: 1024-dimensional dense float vector.
            text: Serialized chunk text.
            metadata: Scalar metadata dict with required/optional keys.
            sparse_embedding: Optional sparse vector dict with format
                {"indices": [int, ...], "values": [float, ...]}. If None,
                an empty sparse vector is inserted.
        """
        required = {
            "lead_id", "prospect_id", "category", "domain",
            "company_name", "stage", "analyzed_at",
        }
        missing = required - set(metadata.keys())
        if missing:
            raise ValueError(
                f"insert_prospect_profile missing required metadata keys: {missing}"
            )

        # Convert sparse dict to Milvus-compatible {int: float} format
        if sparse_embedding and sparse_embedding.get("indices"):
            sparse_milvus = _sparse_dict_to_milvus(sparse_embedding)
        else:
            sparse_milvus = {0: 0.0}

        rows = [
            [embedding],
            [sparse_milvus],
            [text],
            [metadata["lead_id"]],
            [metadata["prospect_id"]],
            [metadata["category"]],
            [metadata["domain"]],
            [metadata["company_name"]],
            [metadata.get("industry", "")],
            [metadata.get("company_size_range", "")],
            [metadata.get("region", "")],
            [metadata.get("country", "")],
            [metadata["stage"]],
            [int(metadata.get("opportunity_score", 0))],
            [float(metadata.get("confidence", 0.0))],
            [bool(metadata.get("has_jd", False))],
            [metadata.get("jd_domain_area", "")],
            [metadata.get("jd_seniority", "")],
            [metadata.get("tech_stack_tags", "")],
            [metadata.get("data_sources", "")],
            [metadata["analyzed_at"]],
        ]

        def _do_insert() -> int:
            col = Collection("prospect_profiles")
            res = col.insert(rows)
            col.flush()
            return res.insert_count

        return await asyncio.to_thread(_do_insert)

    # ------------------------------------------------------------------
    # INSERT — jd_embeddings
    # ------------------------------------------------------------------

    async def insert_jd_embedding(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
    ) -> int:
        """
        Insert one JD section chunk into the ``jd_embeddings`` collection.

        Schema field order (auto_id excluded):
            embedding, chunk_text, prospect_id, lead_id, domain, company_name,
            section, seniority, domain_area, tech_stack_tags, urgency, created_at
        """
        required = {
            "prospect_id", "lead_id", "domain", "company_name",
            "section", "seniority", "domain_area", "tech_stack_tags",
            "urgency", "created_at",
        }
        missing = required - set(metadata.keys())
        if missing:
            raise ValueError(
                f"insert_jd_embedding missing required metadata keys: {missing}"
            )

        rows = [
            [embedding],
            [text],
            [metadata["prospect_id"]],
            [metadata["lead_id"]],
            [metadata["domain"]],
            [metadata["company_name"]],
            [metadata["section"]],
            [metadata["seniority"]],
            [metadata["domain_area"]],
            [metadata["tech_stack_tags"]],
            [bool(metadata["urgency"])],
            [metadata["created_at"]],
        ]

        def _do_insert() -> int:
            col = Collection("jd_embeddings")
            res = col.insert(rows)
            col.flush()
            return res.insert_count

        return await asyncio.to_thread(_do_insert)

    # ------------------------------------------------------------------
    # INSERT — engagement_docs
    # ------------------------------------------------------------------

    async def insert_engagement_doc(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
    ) -> int:
        """
        Insert one sliding-window chunk into the ``engagement_docs`` collection.

        Schema field order (auto_id excluded):
            embedding, chunk_text, lead_id, prospect_id, domain, company_name,
            doc_type, doc_date, participants, sentiment, outcome,
            chunk_index, chunk_total
        """
        required = {
            "lead_id", "domain", "company_name",
            "doc_type", "doc_date", "chunk_index", "chunk_total",
        }
        missing = required - set(metadata.keys())
        if missing:
            raise ValueError(
                f"insert_engagement_doc missing required metadata keys: {missing}"
            )

        rows = [
            [embedding],
            [text],
            [metadata["lead_id"]],
            [metadata.get("prospect_id", "")],
            [metadata["domain"]],
            [metadata["company_name"]],
            [metadata["doc_type"]],
            [metadata["doc_date"]],
            [metadata.get("participants", "")],
            [metadata.get("sentiment", "neutral")],
            [metadata.get("outcome", "")],
            [int(metadata["chunk_index"])],
            [int(metadata["chunk_total"])],
        ]

        def _do_insert() -> int:
            col = Collection("engagement_docs")
            res = col.insert(rows)
            col.flush()
            return res.insert_count

        return await asyncio.to_thread(_do_insert)

    # ------------------------------------------------------------------
    # INSERT — company_profiles
    # ------------------------------------------------------------------

    async def insert_company_profile(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
    ) -> int:
        """
        Insert one heading-based chunk into the ``company_profiles`` collection.

        Schema field order (auto_id excluded):
            embedding, chunk_text, domain, company_name, page_url,
            section_heading, industry, company_size_range, region,
            scraped_at, chunk_index
        """
        required = {
            "domain", "company_name", "page_url",
            "section_heading", "scraped_at", "chunk_index",
        }
        missing = required - set(metadata.keys())
        if missing:
            raise ValueError(
                f"insert_company_profile missing required metadata keys: {missing}"
            )

        rows = [
            [embedding],
            [text],
            [metadata["domain"]],
            [metadata["company_name"]],
            [metadata["page_url"]],
            [metadata["section_heading"]],
            [metadata.get("industry", "")],
            [metadata.get("company_size_range", "")],
            [metadata.get("region", "")],
            [metadata["scraped_at"]],
            [int(metadata["chunk_index"])],
        ]

        def _do_insert() -> int:
            col = Collection("company_profiles")
            res = col.insert(rows)
            col.flush()
            return res.insert_count

        return await asyncio.to_thread(_do_insert)

    # ------------------------------------------------------------------
    # SEARCH — lead_profiles (hybrid: dense + sparse)
    # ------------------------------------------------------------------

    async def search_lead_profiles(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
        query_sparse: dict | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search lead_profiles using hybrid dense+sparse search when sparse query
        is provided, or dense-only search for backward compatibility.

        Args:
            query_embedding: 1024-dimensional dense query vector.
            filters: Pre-filter dict.
            top_k: Max results to return.
            query_sparse: Optional sparse query dict {"indices": [...], "values": [...]}.
                          If provided, hybrid search with WeightedRanker(0.6, 0.4) is used.
                          If None, falls back to dense-only search.
        """
        self._validate_query(query_embedding, top_k)
        expr = _build_expr(filters, LEAD_PROSPECT_VALID_FILTERS)

        if query_sparse and query_sparse.get("indices"):
            return await asyncio.to_thread(
                _hybrid_search_collection,
                "lead_profiles", query_embedding, query_sparse, expr, top_k,
                self.LEAD_OUTPUT_FIELDS,
            )
        return await asyncio.to_thread(
            _search_collection, "lead_profiles", query_embedding, expr, top_k,
            self.LEAD_OUTPUT_FIELDS,
        )

    # ------------------------------------------------------------------
    # SEARCH — prospect_profiles (hybrid: dense + sparse)
    # ------------------------------------------------------------------

    async def search_prospect_profiles(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
        query_sparse: dict | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search prospect_profiles using hybrid dense+sparse search when sparse
        query is provided, or dense-only search for backward compatibility.

        Args:
            query_embedding: 1024-dimensional dense query vector.
            filters: Pre-filter dict.
            top_k: Max results to return.
            query_sparse: Optional sparse query dict {"indices": [...], "values": [...]}.
                          If provided, hybrid search with WeightedRanker(0.6, 0.4) is used.
                          If None, falls back to dense-only search.
        """
        self._validate_query(query_embedding, top_k)
        expr = _build_expr(filters, LEAD_PROSPECT_VALID_FILTERS)

        if query_sparse and query_sparse.get("indices"):
            return await asyncio.to_thread(
                _hybrid_search_collection,
                "prospect_profiles", query_embedding, query_sparse, expr, top_k,
                self.LEAD_OUTPUT_FIELDS,
            )
        return await asyncio.to_thread(
            _search_collection, "prospect_profiles", query_embedding, expr, top_k,
            self.LEAD_OUTPUT_FIELDS,
        )

    # ------------------------------------------------------------------
    # SEARCH — jd_embeddings
    # ------------------------------------------------------------------

    async def search_jd_embeddings(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        self._validate_query(query_embedding, top_k)
        expr = _build_expr(filters, JD_VALID_FILTERS)
        return await asyncio.to_thread(
            _search_collection, "jd_embeddings", query_embedding, expr, top_k, self.JD_OUTPUT_FIELDS
        )

    # ------------------------------------------------------------------
    # SEARCH — engagement_docs
    # ------------------------------------------------------------------

    async def search_engagement_docs(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        self._validate_query(query_embedding, top_k)
        if "domain" not in filters:
            logger.warning(
                "search_engagement_docs called without 'domain' filter — "
                "this may return cross-company documents. "
                "Always filter by domain for Category 7 RAG."
            )
        expr = _build_expr(filters, ENGAGEMENT_VALID_FILTERS)
        return await asyncio.to_thread(
            _search_collection, "engagement_docs", query_embedding, expr, top_k, self.ENGAGEMENT_OUTPUT_FIELDS
        )

    # ------------------------------------------------------------------
    # SEARCH — company_profiles
    # ------------------------------------------------------------------

    async def search_company_profiles(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        self._validate_query(query_embedding, top_k)
        expr = _build_expr(filters, COMPANY_VALID_FILTERS)
        return await asyncio.to_thread(
            _search_collection, "company_profiles", query_embedding, expr, top_k, self.COMPANY_OUTPUT_FIELDS
        )
