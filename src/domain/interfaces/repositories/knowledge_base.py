"""
IKnowledgeBase — Abstract Port for Milvus vector database operations.

This is the single interface through which ALL vector DB operations flow.
The Milvus infrastructure adapter (knowledge_base_repo.py) implements this ABC.

Collections:
    - lead_profiles       : 8-category intelligence report chunks (1 chunk per category)
    - prospect_profiles   : enriched prospect report chunks (same schema as lead_profiles)
    - jd_embeddings       : JD text section chunks
    - engagement_docs     : call transcripts, emails, meeting notes (sliding window chunks)
    - company_profiles    : scraped website content chunks

Dependency rule: This file lives in the domain layer and has ZERO infrastructure imports.
It must never import pymilvus, SQLAlchemy, httpx, or any third-party library.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


# ---------------------------------------------------------------------------
# Valid filter key reference (enforced by the Milvus adapter, documented here)
# ---------------------------------------------------------------------------
#
# lead_profiles / prospect_profiles:
#   lead_id (str)             — equality filter for lookup
#   prospect_id (str)         — equality filter for lookup
#   category (str)            — one of: "company_info" | "prospect_profile" |
#                               "recent_activity" | "buying_signals" |
#                               "decision_hierarchy" | "competitive_context" |
#                               "engagement_history" | "personal_interests"
#   domain (str)              — e.g. "stripe.com"
#   industry (str)            — e.g. "FinTech", "HealthTech", "SaaS"
#   company_size_range (str)  — e.g. "50-200", "200-500", "1000-5000"
#   region (str)              — e.g. "SEA", "APAC", "USA"
#   country (str)             — e.g. "Singapore", "India"
#   stage (str)               — one of: "lead" | "prospect" | "opportunity"
#   opportunity_score (int)   — numeric threshold, e.g. {"opportunity_score__gte": 60}
#   confidence (float)        — numeric threshold for quality filtering
#   has_jd (bool)             — prospect-only; True if JD was analyzed
#   jd_domain_area (str)      — e.g. "AI/ML", "DevOps", "Backend"
#   jd_seniority (str)        — e.g. "Senior", "Lead", "Manager"
#   tech_stack_tags (str)     — comma-separated substring match, e.g. "Python,AWS"
#
# jd_embeddings:
#   prospect_id (str)         — equality filter
#   lead_id (str)             — equality filter
#   domain (str)              — equality filter
#   section (str)             — one of: "about" | "responsibilities" |
#                               "requirements" | "nice_to_have"
#   seniority (str)           — e.g. "Junior", "Senior", "Lead", "Manager"
#   domain_area (str)         — e.g. "AI/ML", "Backend", "DevOps"
#   tech_stack_tags (str)     — comma-separated substring match
#   urgency (bool)            — True if JD has urgency signals
#
# engagement_docs:
#   lead_id (str)             — equality filter
#   prospect_id (str)         — equality filter
#   domain (str)              — PRIMARY filter for Category 7 RAG
#   doc_type (str)            — one of: "call_transcript" | "email" |
#                               "meeting_note" | "demo_recording"
#   sentiment (str)           — one of: "positive" | "neutral" | "negative"
#   outcome (str)             — one of: "follow_up_scheduled" | "demo_requested" |
#                               "no_interest" | "closed_won"
#
# company_profiles:
#   domain (str)              — equality filter
#   industry (str)            — equality filter
#   company_size_range (str)  — equality filter
#   region (str)              — equality filter
#
# Numeric range filter convention (implemented by the Milvus adapter):
#   {"opportunity_score__gte": 60}   → opportunity_score >= 60
#   {"opportunity_score__lte": 100}  → opportunity_score <= 100
#   {"confidence__gte": 0.5}         → confidence >= 0.5
#
# List-membership filter convention:
#   {"stage__in": ["prospect", "opportunity"]}
#   {"region__in": ["SEA", "APAC"]}
#
# ---------------------------------------------------------------------------


class IKnowledgeBase(ABC):
    """
    Abstract port for all Milvus vector database operations.

    Separates the domain and application layers from the Milvus infrastructure.
    All methods are async — the Milvus SDK is async-compatible via pymilvus AsyncMilvusClient.

    Embedding vectors are always produced externally by IEmbeddingService (BAAI/bge-m3,
    1024 dimensions) before being passed to any insert or search method. This interface
    never calls the embedding service directly.

    Constraints:
        - query_embedding must have exactly 1024 dimensions (BAAI/bge-m3 output).
        - top_k must be >= 1. Recommended default: 10.
        - filters dict keys must match the valid keys listed above per collection.
          Unknown filter keys must raise ValueError in the adapter, not silently ignore.
        - All insert methods return the number of rows successfully inserted.
        - All search methods return a list of metadata dicts. Each dict contains all
          scalar fields stored for that chunk plus a "score" key (float, inner-product
          similarity, range 0.0–1.0). Vectors themselves are NOT returned.
        - text parameter in insert methods is the serialized chunk text that was embedded.
          It is stored as a scalar field "chunk_text" for retrieval context.
    """

    # ------------------------------------------------------------------
    # INSERT METHODS — one per collection
    # ------------------------------------------------------------------

    @abstractmethod
    async def insert_lead_profile(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
        sparse_embedding: dict | None = None,
    ) -> int:
        """
        Insert one category chunk into the ``lead_profiles`` collection.

        Called once per category (8 times per lead) by the RAG pipeline's
        ``embed_and_store_lead()`` method.

        Args:
            embedding: 1024-dimensional float vector produced by IEmbeddingService.
            text: Serialized text of the category value object (used to produce the
                  embedding and stored as "chunk_text" scalar field for context).
            metadata: Scalar metadata dict. Required keys:
                - lead_id (str)
                - category (str)       — one of the 8 category names
                - domain (str)
                - company_name (str)
                - stage (str)          — "lead"
                - analyzed_at (str)    — ISO 8601 timestamp
                Optional keys (may be None/empty string if not yet known):
                - prospect_id (str)
                - industry (str)
                - company_size_range (str)
                - region (str)
                - country (str)
                - opportunity_score (int)    — 0 if not yet scored
                - confidence (float)         — per-category confidence from agent
                - has_jd (bool)              — False at lead stage
                - jd_domain_area (str)
                - jd_seniority (str)
                - tech_stack_tags (str)      — comma-separated
                - data_sources (str)         — comma-separated, e.g. "perplexity,tavily"
            sparse_embedding: Optional sparse vector dict with format
                {"indices": [int, ...], "values": [float, ...]}. Produced by
                IEmbeddingService.embed_with_sparse(). If None, an empty sparse
                vector placeholder is inserted.

        Returns:
            Number of rows inserted (1 on success).

        Raises:
            ValueError: If required metadata keys are missing.
            RuntimeError: If the Milvus insert fails.
        """
        ...

    @abstractmethod
    async def insert_prospect_profile(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
        sparse_embedding: dict | None = None,
    ) -> int:
        """
        Insert one category chunk into the ``prospect_profiles`` collection.

        Called once per category (up to 8 times per prospect) by the RAG pipeline's
        ``embed_and_store_prospect()`` method. Schema is identical to lead_profiles
        but targets the separate ``prospect_profiles`` Milvus collection.

        Args:
            embedding: 1024-dimensional float vector.
            text: Serialized category text.
            metadata: Same required/optional keys as ``insert_lead_profile``, but:
                - prospect_id (str)  — REQUIRED (not optional at prospect stage)
                - stage (str)        — "prospect" or "opportunity"
                - has_jd (bool)      — True if JD was analyzed for this prospect
                - jd_domain_area (str) — populated from jd_analysis.domain_area
                - jd_seniority (str)   — populated from jd_analysis.seniority
            sparse_embedding: Optional sparse vector dict with format
                {"indices": [int, ...], "values": [float, ...]}. Produced by
                IEmbeddingService.embed_with_sparse(). If None, an empty sparse
                vector placeholder is inserted.

        Returns:
            Number of rows inserted (1 on success).

        Raises:
            ValueError: If required metadata keys are missing.
            RuntimeError: If the Milvus insert fails.
        """
        ...

    @abstractmethod
    async def insert_jd_embedding(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
    ) -> int:
        """
        Insert one JD section chunk into the ``jd_embeddings`` collection.

        Called once per JD section by the RAG pipeline's ``embed_and_store_jd()``
        method. If the JD is short (< 500 tokens), it is stored as a single chunk
        with section="full".

        Args:
            embedding: 1024-dimensional float vector.
            text: Text of this JD section chunk.
            metadata: Required keys:
                - prospect_id (str)
                - lead_id (str)
                - domain (str)
                - company_name (str)
                - section (str)        — one of: "about" | "responsibilities" |
                                         "requirements" | "nice_to_have" | "full"
                - seniority (str)      — extracted by JD Analyzer Agent
                - domain_area (str)    — e.g. "AI/ML", "Backend", "DevOps"
                - tech_stack_tags (str) — comma-separated tags
                - urgency (bool)       — True if urgency signals detected
                - created_at (str)     — ISO 8601 timestamp

        Returns:
            Number of rows inserted (1 on success).

        Raises:
            ValueError: If required metadata keys are missing.
            RuntimeError: If the Milvus insert fails.
        """
        ...

    @abstractmethod
    async def insert_engagement_doc(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
    ) -> int:
        """
        Insert one sliding-window chunk into the ``engagement_docs`` collection.

        Called for each 400-token chunk (80-token overlap) produced from call
        transcripts, emails, or meeting notes. chunk_index and chunk_total allow
        reconstruction of the original document order.

        Args:
            embedding: 1024-dimensional float vector.
            text: Text of this sliding-window chunk.
            metadata: Required keys:
                - lead_id (str)
                - domain (str)           — PRIMARY lookup key for Category 7 RAG
                - company_name (str)
                - doc_type (str)         — one of: "call_transcript" | "email" |
                                           "meeting_note" | "demo_recording"
                - doc_date (str)         — ISO 8601 date of the interaction
                - chunk_index (int)      — 0-based position of this chunk
                - chunk_total (int)      — total chunks in this document
                Optional keys:
                - prospect_id (str)      — populated if lead converted to prospect
                - participants (str)     — comma-separated participant names
                - sentiment (str)        — one of: "positive" | "neutral" | "negative"
                - outcome (str)          — one of: "follow_up_scheduled" |
                                           "demo_requested" | "no_interest" | "closed_won"

        Returns:
            Number of rows inserted (1 on success).

        Raises:
            ValueError: If required metadata keys are missing.
            RuntimeError: If the Milvus insert fails.
        """
        ...

    @abstractmethod
    async def insert_company_profile(
        self,
        embedding: list[float],
        text: str,
        metadata: dict[str, Any],
    ) -> int:
        """
        Insert one heading-based chunk into the ``company_profiles`` collection.

        Called for each H1/H2 section from Firecrawl-scraped markdown. Sections
        exceeding 600 tokens are split further with 80-token overlap; each resulting
        sub-chunk is inserted as a separate call to this method with the same
        section_heading and incrementing chunk_index.

        Args:
            embedding: 1024-dimensional float vector.
            text: Text of this heading-based chunk (max 600 tokens).
            metadata: Required keys:
                - domain (str)
                - company_name (str)
                - page_url (str)         — source URL of the scraped page
                - section_heading (str)  — H1 or H2 text this chunk came from
                - scraped_at (str)       — ISO 8601 timestamp
                - chunk_index (int)      — 0-based, for reconstruction order
                Optional keys:
                - industry (str)
                - company_size_range (str)
                - region (str)

        Returns:
            Number of rows inserted (1 on success).

        Raises:
            ValueError: If required metadata keys are missing.
            RuntimeError: If the Milvus insert fails.
        """
        ...

    # ------------------------------------------------------------------
    # SEARCH METHODS — one per collection
    # ------------------------------------------------------------------

    @abstractmethod
    async def search_lead_profiles(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
        query_sparse: dict | None = None,
    ) -> list[dict[str, Any]]:
        """
        Semantic search over ``lead_profiles`` with metadata pre-filtering.

        When query_sparse is provided, performs hybrid search (dense + sparse)
        using WeightedRanker(0.6, 0.4) to combine inner-product scores from
        both HNSW (dense) and SPARSE_INVERTED_INDEX (sparse) search paths.
        When query_sparse is None, falls back to dense-only ANN search for
        backward compatibility.

        Execution order in the adapter:
        1. Build Milvus ``expr`` string from ``filters`` dict (scalar index scan).
        2. Run hybrid vector search (dense + sparse ANN) on the filtered subset.
        3. Combine scores using WeightedRanker and return top_k results.

        Typical Stage 3 usage:
            filters={
                "category": "buying_signals",
                "industry": "FinTech",
                "region__in": ["SEA", "APAC"],
                "stage__in": ["prospect", "opportunity"],
                "opportunity_score__gte": 60,
            }

        Args:
            query_embedding: 1024-dimensional dense query vector.
            filters: Pre-filter dict. Valid keys listed in module docstring.
                     Empty dict means no pre-filter (full collection ANN search).
            top_k: Maximum number of results to return. Must be >= 1.
            query_sparse: Optional sparse query vector dict with format
                {"indices": [int, ...], "values": [float, ...]}. Produced by
                IEmbeddingService.embed_with_sparse(). If provided, enables
                hybrid (dense + sparse) search. If None, dense-only search.

        Returns:
            List of dicts, each containing all scalar metadata fields for the
            matching chunk plus:
                "score" (float): combined similarity score.
            Results are ordered by score descending.
            Returns empty list if no matches pass the filters.

        Raises:
            ValueError: If query_embedding dimension != 1024.
            ValueError: If top_k < 1.
            ValueError: If an unknown filter key is provided.
        """
        ...

    @abstractmethod
    async def search_prospect_profiles(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
        query_sparse: dict | None = None,
    ) -> list[dict[str, Any]]:
        """
        Semantic search over ``prospect_profiles`` with metadata pre-filtering.

        Identical contract to ``search_lead_profiles`` but queries the separate
        ``prospect_profiles`` collection. Used in Stage 3 for opportunity matching
        against enriched prospect records. Supports hybrid search when
        query_sparse is provided.

        Typical Stage 3 usage:
            filters={
                "category": "company_info",
                "has_jd": True,
                "jd_domain_area": "AI/ML",
                "jd_seniority": "Senior",
                "opportunity_score__gte": 70,
            }

        Args:
            query_embedding: 1024-dimensional dense query vector.
            filters: Pre-filter dict. Valid keys listed in module docstring.
            top_k: Maximum number of results to return. Must be >= 1.
            query_sparse: Optional sparse query vector dict with format
                {"indices": [int, ...], "values": [float, ...]}. If provided,
                enables hybrid (dense + sparse) search. If None, dense-only.

        Returns:
            List of dicts with scalar metadata + "score" key, ordered by score desc.

        Raises:
            ValueError: If query_embedding dimension != 1024.
            ValueError: If top_k < 1.
            ValueError: If an unknown filter key is provided.
        """
        ...

    @abstractmethod
    async def search_jd_embeddings(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Semantic search over ``jd_embeddings`` with metadata pre-filtering.

        Used in Stage 3 to find JDs similar to the current prospect's requirements.
        Filters on section, seniority, domain_area, and tech_stack_tags narrow the
        candidate set before vector similarity runs.

        Typical Stage 3 usage:
            filters={
                "section": "requirements",
                "domain_area": "AI/ML",
                "seniority": "Senior",
            }

        Args:
            query_embedding: 1024-dimensional query vector.
            filters: Pre-filter dict. Valid keys listed in module docstring.
                     Valid keys for this collection:
                         prospect_id, lead_id, domain, section,
                         seniority, domain_area, tech_stack_tags, urgency
            top_k: Maximum number of results to return. Must be >= 1.

        Returns:
            List of dicts with scalar metadata + "score" key, ordered by score desc.

        Raises:
            ValueError: If query_embedding dimension != 1024.
            ValueError: If top_k < 1.
            ValueError: If an unknown filter key is provided.
        """
        ...

    @abstractmethod
    async def search_engagement_docs(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Semantic search over ``engagement_docs`` with metadata pre-filtering.

        Primary use: Category 7 RAG (Engagement History). Called by
        ``RAGPipeline.retrieve_engagement_history(domain)``. The ``domain`` filter
        is the most critical pre-filter — it restricts the search to documents
        belonging to the specific company being analyzed.

        Typical Category 7 usage:
            filters={"domain": "stripe.com"}

        Advanced Stage 2/3 usage:
            filters={
                "domain": "stripe.com",
                "doc_type__in": ["call_transcript", "meeting_note"],
                "sentiment": "positive",
                "outcome": "follow_up_scheduled",
            }

        Args:
            query_embedding: 1024-dimensional query vector.
            filters: Pre-filter dict. Valid keys listed in module docstring.
                     Valid keys for this collection:
                         lead_id, prospect_id, domain, doc_type,
                         sentiment, outcome
                     Note: "domain" filter is mandatory for Category 7 RAG to
                     avoid cross-company document leakage. The adapter SHOULD
                     warn (but not raise) if domain is absent.
            top_k: Maximum number of results to return. Default 5 for engagement
                   history; may be raised for broader historical analysis.

        Returns:
            List of dicts with scalar metadata + "score" key, ordered by score desc.
            Includes chunk_index and chunk_total for caller-side reconstruction of
            full document context if needed.

        Raises:
            ValueError: If query_embedding dimension != 1024.
            ValueError: If top_k < 1.
            ValueError: If an unknown filter key is provided.
        """
        ...

    @abstractmethod
    async def search_company_profiles(
        self,
        query_embedding: list[float],
        filters: dict[str, Any],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Semantic search over ``company_profiles`` with metadata pre-filtering.

        Used in Stage 3 for industry/size/region-based company similarity search
        and during agent research context retrieval when internal company pages
        have already been scraped.

        Typical Stage 3 usage:
            filters={
                "industry": "FinTech",
                "region": "SEA",
                "company_size_range": "200-500",
            }

        Args:
            query_embedding: 1024-dimensional query vector.
            filters: Pre-filter dict. Valid keys listed in module docstring.
                     Valid keys for this collection:
                         domain, industry, company_size_range, region
            top_k: Maximum number of results to return. Must be >= 1.

        Returns:
            List of dicts with scalar metadata + "score" key, ordered by score desc.
            Includes page_url and section_heading for source attribution.

        Raises:
            ValueError: If query_embedding dimension != 1024.
            ValueError: If top_k < 1.
            ValueError: If an unknown filter key is provided.
        """
        ...
