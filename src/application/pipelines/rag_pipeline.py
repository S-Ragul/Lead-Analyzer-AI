from __future__ import annotations
import dataclasses
import logging

from src.domain.interfaces.repositories.knowledge_base import IKnowledgeBase
from src.domain.interfaces.services.embedding_service import IEmbeddingService
from src.domain.interfaces.services.llm_service import ILLMService
from src.domain.entities.intelligence_report import IntelligenceReport
from src.domain.value_objects.engagement_history import EngagementHistory

logger = logging.getLogger(__name__)


# Category name to IntelligenceReport attribute mapping
CATEGORY_ATTR_MAP = {
    "company_info": "company_info",
    "recent_activity": "recent_activity",
    "competitive_context": "competitive_context",
    "prospect_profile": "prospect_profile",
    "personal_interests": "personal_interests",
    "buying_signals": "buying_signals",
    "decision_hierarchy": "decision_hierarchy",
    "engagement_history": "engagement_history",
}

ENGAGEMENT_HISTORY_SUMMARY_PROMPT = """You are summarizing past engagement history for a B2B sales intelligence system.

Given the following retrieved engagement documents (call transcripts, emails, meeting notes),
produce a structured summary for the EngagementHistory category.

Return JSON with this structure:
{
  "past_interactions": [{"date": "...", "type": "...", "summary": "..."}],
  "last_contact_date": "...",
  "interaction_count": <int>,
  "overall_sentiment": "positive|neutral|negative",
  "key_themes": ["..."],
  "retrieved_doc_count": <int>,
  "confidence": <float 0.0-1.0>
}

Base everything only on the provided documents. Return null/[] for unknowns.
Respond with JSON only."""


class RAGPipeline:
    """
    Handles embedding, storage, and retrieval operations for the vector knowledge base.

    Responsibilities:
        - embed_and_store_lead: Serialize all 8 category VOs from an IntelligenceReport,
          embed them, and insert into the lead_profiles Milvus collection.
        - retrieve_engagement_history: Query the engagement_docs collection by domain,
          then use an LLM to synthesize results into an EngagementHistory VO.
    """

    def __init__(
        self,
        knowledge_base: IKnowledgeBase,
        embedding_service: IEmbeddingService,
        llm_service: ILLMService,
    ) -> None:
        self._kb = knowledge_base
        self._embed = embedding_service
        self._llm = llm_service

    async def embed_and_store_lead(
        self,
        lead_id: str,
        report: IntelligenceReport,
        domain: str,
    ) -> None:
        """
        Serialize and embed all 8 intelligence categories from the report, then
        insert each into the lead_profiles Milvus collection.

        Args:
            lead_id: The lead's unique identifier.
            report:  The completed IntelligenceReport from Stage 1.
            domain:  The company domain string (e.g. "stripe.com").
        """
        analyzed_at = report.metadata.analyzed_at.isoformat()
        opportunity_score = (
            report.opportunity_score.normalized_score if report.opportunity_score else 0
        )

        for category_name, attr_name in CATEGORY_ATTR_MAP.items():
            vo = getattr(report, attr_name, None)
            if vo is None:
                continue
            try:
                text = _serialize_vo(vo)
                dense, sparse = await self._embed.embed_with_sparse(text)
                metadata = {
                    "lead_id": lead_id,
                    "category": category_name,
                    "domain": domain,
                    "company_name": (report.company_info.name if report.company_info else "") or "",
                    "stage": "lead",
                    "analyzed_at": analyzed_at,
                    "prospect_id": report.prospect_id or "",
                    "industry": (
                        (report.company_info.industry if report.company_info else "") or ""
                    ),
                    "company_size_range": (
                        (report.company_info.employee_count_range if report.company_info else "") or ""
                    ),
                    "opportunity_score": opportunity_score,
                    "confidence": getattr(vo, "confidence", 0.0),
                    "has_jd": False,
                    "jd_domain_area": "",
                    "jd_seniority": "",
                    "tech_stack_tags": (
                        ",".join(getattr(report.company_info, "tech_stack", []))
                        if report.company_info
                        else ""
                    ),
                    "data_sources": ",".join(report.metadata.sources_used),
                }
                await self._kb.insert_lead_profile(
                    embedding=dense,
                    text=text,
                    metadata=metadata,
                    sparse_embedding=sparse,
                )
            except Exception as e:
                logger.error(
                    f"embed_and_store_lead failed for category {category_name}: {e}"
                )

    async def retrieve_engagement_history(
        self,
        domain: str,
        top_k: int = 5,
    ) -> EngagementHistory:
        """
        Retrieve past engagement documents for a domain from the vector store and
        synthesize them into an EngagementHistory VO using an LLM.

        Args:
            domain: The company domain to search for (e.g. "stripe.com").
            top_k:  Maximum number of engagement documents to retrieve.

        Returns:
            EngagementHistory VO. Returns a zero-confidence instance if no docs
            are found or if any step fails.
        """
        from pydantic import BaseModel

        class EngagementHistorySummary(BaseModel):
            past_interactions: list[dict] = []
            last_contact_date: str | None = None
            interaction_count: int = 0
            overall_sentiment: str = "neutral"
            key_themes: list[str] = []
            retrieved_doc_count: int = 0
            confidence: float = 0.0

        _empty = EngagementHistory(
            past_interactions=[],
            last_contact_date=None,
            interaction_count=0,
            overall_sentiment="neutral",
            key_themes=[],
            retrieved_doc_count=0,
            confidence=0.0,
        )

        try:
            query_text = f"engagement history interactions for {domain}"
            query_embedding = await self._embed.embed(query_text)
            docs = await self._kb.search_engagement_docs(
                query_embedding=query_embedding,
                filters={"domain": domain},
                top_k=top_k,
            )

            if not docs:
                return _empty

            docs_text = "\n\n---\n\n".join(
                f"[{d.get('doc_type', 'doc')} | {d.get('doc_date', 'unknown date')} "
                f"| sentiment: {d.get('sentiment', 'unknown')}]\n{d.get('chunk_text', '')}"
                for d in docs
            )

            output: EngagementHistorySummary = await self._llm.complete(
                system_prompt=ENGAGEMENT_HISTORY_SUMMARY_PROMPT,
                user_prompt=f"domain: {domain}\n\nDocuments:\n{docs_text}",
                response_schema=EngagementHistorySummary,
                model="gpt-4o-mini",
            )

            return EngagementHistory(
                past_interactions=output.past_interactions,
                last_contact_date=output.last_contact_date,
                interaction_count=output.interaction_count,
                overall_sentiment=output.overall_sentiment,
                key_themes=output.key_themes,
                retrieved_doc_count=len(docs),
                confidence=output.confidence,
            )
        except Exception as e:
            logger.error(f"retrieve_engagement_history failed for domain {domain}: {e}")
            return _empty

    async def embed_and_store_prospect(
        self,
        prospect_id: str,
        report: IntelligenceReport,
        domain: str,
    ) -> None:
        """
        Serialize and embed all 8 intelligence categories from the enriched prospect
        report, then insert each into the prospect_profiles Milvus collection.

        Args:
            prospect_id: The prospect's unique identifier.
            report:      The completed IntelligenceReport from Stage 2.
            domain:      The company domain string (e.g. "stripe.com").
        """
        analyzed_at = report.metadata.analyzed_at.isoformat()
        opportunity_score = (
            report.opportunity_score.normalized_score if report.opportunity_score else 0
        )
        has_jd = report.jd_analysis is not None
        jd_domain_area = (report.jd_analysis.domain_area or "") if report.jd_analysis else ""
        jd_seniority = (report.jd_analysis.seniority or "") if report.jd_analysis else ""

        for category_name, attr_name in CATEGORY_ATTR_MAP.items():
            vo = getattr(report, attr_name, None)
            if vo is None:
                continue
            try:
                text = _serialize_vo(vo)
                dense, sparse = await self._embed.embed_with_sparse(text)
                metadata = {
                    "lead_id": report.lead_id,
                    "prospect_id": prospect_id,
                    "category": category_name,
                    "domain": domain,
                    "company_name": (report.company_info.name if report.company_info else "") or "",
                    "stage": "prospect",
                    "analyzed_at": analyzed_at,
                    "industry": (
                        (report.company_info.industry if report.company_info else "") or ""
                    ),
                    "company_size_range": (
                        (report.company_info.employee_count_range if report.company_info else "") or ""
                    ),
                    "opportunity_score": opportunity_score,
                    "confidence": getattr(vo, "confidence", 0.0),
                    "has_jd": has_jd,
                    "jd_domain_area": jd_domain_area,
                    "jd_seniority": jd_seniority,
                    "tech_stack_tags": (
                        ",".join(getattr(report.company_info, "tech_stack", []))
                        if report.company_info
                        else ""
                    ),
                    "data_sources": ",".join(report.metadata.sources_used),
                }
                await self._kb.insert_prospect_profile(
                    embedding=dense,
                    text=text,
                    metadata=metadata,
                    sparse_embedding=sparse,
                )
            except Exception as e:
                logger.error(
                    f"embed_and_store_prospect failed for category {category_name}: {e}"
                )

    async def embed_and_store_jd(
        self,
        lead_id: str,
        prospect_id: str,
        domain: str,
        jd_analysis,
    ) -> None:
        """
        Embed the JD analysis and insert it into the jd_embeddings Milvus collection.

        Args:
            lead_id:      The lead's unique identifier.
            prospect_id:  The prospect's unique identifier.
            domain:       The company domain string (e.g. "stripe.com").
            jd_analysis:  A JDAnalysis domain entity.
        """
        try:
            text = _serialize_vo(jd_analysis)
            embedding = await self._embed.embed(text)
            metadata = {
                "lead_id": lead_id,
                "prospect_id": prospect_id,
                "domain": domain,
                "seniority": jd_analysis.seniority or "",
                "domain_area": jd_analysis.domain_area or "",
                "has_urgency": jd_analysis.has_urgency,
                "tech_stack_tags": ",".join(jd_analysis.tech_stack),
            }
            await self._kb.insert_jd_embedding(
                embedding=embedding, text=text, metadata=metadata
            )
        except Exception as e:
            logger.error(f"embed_and_store_jd failed: {e}")

    async def search_similar_leads(
        self,
        report,
        region_scope: list[str] | None = None,
        top_k: int = 10,
    ) -> tuple[list[dict], list[str]]:
        """
        Run multi-query similarity search against lead_profiles and prospect_profiles
        to find historically similar leads.

        Runs up to 3 parallel embedding queries:
          Q1: company_info text  → lead_profiles (industry filter if available)
          Q2: buying_signals text → lead_profiles (opportunity_score__gte=60)
          Q3: jd_analysis text   → prospect_profiles (has_jd=True) — only if jd_analysis present

        Deduplicates results by lead_id, taking the max score across queries.
        Returns (similar_lead_dicts, rag_queries_used).

        Args:
            report:       IntelligenceReport from Stage 2 (or Stage 1 fallback).
            region_scope: Optional list of region strings to pre-filter (e.g. ["SEA", "APAC"]).
            top_k:        Number of results per query.

        Returns:
            Tuple of:
              - list of dicts matching SimilarLeadEntry schema
              - list of query description strings (for rag_queries_used tracking)
        """
        import asyncio

        queries_used: list[str] = []
        tasks = []
        task_labels: list[str] = []

        # Q1: company_info similarity search on lead_profiles (hybrid)
        if report.company_info:
            text_q1 = _serialize_vo(report.company_info)
            filters_q1: dict = {}
            if report.company_info.industry:
                filters_q1["industry"] = report.company_info.industry
            if region_scope:
                filters_q1["region__in"] = region_scope
            filters_q1["stage__in"] = ["lead", "prospect"]

            async def _q1():
                dense, sparse = await self._embed.embed_with_sparse(text_q1)
                return await self._kb.search_lead_profiles(
                    dense, filters_q1, top_k, query_sparse=sparse,
                )

            tasks.append(_q1())
            task_labels.append("company_info:lead_profiles")

        # Q2: buying_signals similarity on lead_profiles (hybrid, high-score leads only)
        if report.buying_signals:
            text_q2 = _serialize_vo(report.buying_signals)
            filters_q2: dict = {"opportunity_score__gte": 60}
            if region_scope:
                filters_q2["region__in"] = region_scope

            async def _q2():
                dense, sparse = await self._embed.embed_with_sparse(text_q2)
                return await self._kb.search_lead_profiles(
                    dense, filters_q2, top_k, query_sparse=sparse,
                )

            tasks.append(_q2())
            task_labels.append("buying_signals:lead_profiles")

        # Q3: jd_analysis similarity on prospect_profiles (hybrid, only if JD analyzed)
        if report.jd_analysis:
            import dataclasses as _dc
            text_q3 = _serialize_vo(report.jd_analysis)
            filters_q3: dict = {"has_jd": True}
            if report.jd_analysis.seniority:
                filters_q3["jd_seniority"] = report.jd_analysis.seniority
            if region_scope:
                filters_q3["region__in"] = region_scope

            async def _q3():
                dense, sparse = await self._embed.embed_with_sparse(text_q3)
                return await self._kb.search_prospect_profiles(
                    dense, filters_q3, top_k, query_sparse=sparse,
                )

            tasks.append(_q3())
            task_labels.append("jd_analysis:prospect_profiles")

        if not tasks:
            return [], []

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Merge and deduplicate by lead_id, tracking which queries matched
        lead_map: dict[str, dict] = {}  # lead_id → best result dict
        lead_query_hits: dict[str, list[str]] = {}  # lead_id → list of query labels

        for label, result in zip(task_labels, results):
            queries_used.append(label)
            if isinstance(result, Exception):
                logger.error(f"search_similar_leads query {label} failed: {result}")
                continue
            for hit in result:
                lid = hit.get("lead_id", "")
                if not lid:
                    continue
                if lid not in lead_map or hit.get("score", 0.0) > lead_map[lid].get("score", 0.0):
                    lead_map[lid] = hit
                lead_query_hits.setdefault(lid, []).append(label)

        # Format as SimilarLeadEntry-compatible dicts
        similar: list[dict] = []
        for lid, hit in sorted(lead_map.items(), key=lambda x: x[1].get("score", 0.0), reverse=True)[:top_k]:
            match_reasons = _build_match_reasons(hit, lead_query_hits.get(lid, []))
            similar.append({
                "lead_id": lid,
                "match_score": round(float(hit.get("score", 0.0)), 4),
                "match_reasons": match_reasons,
                "status": hit.get("stage"),
                "region": hit.get("region"),
                "company_name": hit.get("company_name"),
                "industry": hit.get("industry"),
                "opportunity_score": hit.get("opportunity_score"),
            })

        return similar, queries_used

    async def generate_market_insights(
        self,
        state: dict,
        similar_leads: list[dict],
    ) -> dict:
        """
        Use an LLM to synthesize strategic market insights from the current
        prospect's intelligence data and similar historical leads.

        Args:
            state:         The current AgentState dict (for company_info, buying_signals, etc.).
            similar_leads: List of SimilarLeadEntry-compatible dicts from search_similar_leads.

        Returns:
            Market insights dict matching MarketInsightsOutput schema.
            Returns empty dict on failure.
        """
        import json
        from src.application.agents.llm_output_schemas import MarketInsightsOutput
        from src.application.agents.prompts import MARKET_INSIGHTS_SYSTEM_PROMPT

        try:
            payload = {
                "domain": state.get("domain", ""),
                "company_info": state.get("company_info"),
                "buying_signals": state.get("buying_signals"),
                "competitive_context": state.get("competitive_context"),
                "jd_analysis": state.get("jd_analysis"),
                "similar_leads": similar_leads[:5],  # cap at 5 to stay within context
            }
            user_prompt = json.dumps(payload, default=str)
            output: MarketInsightsOutput = await self._llm.complete(
                system_prompt=MARKET_INSIGHTS_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=MarketInsightsOutput,
                model="gpt-4o-mini",
                temperature=0.0,
            )
            return output.model_dump()
        except Exception as e:
            logger.error(f"generate_market_insights failed: {e}")
            return {}


def _serialize_vo(vo) -> str:
    """Convert a domain value object to a plain text string suitable for embedding."""
    if hasattr(vo, "__dataclass_fields__"):
        d = dataclasses.asdict(vo)
        parts = []
        for k, v in d.items():
            if k == "confidence":
                continue
            if isinstance(v, list):
                if v:
                    parts.append(f"{k}: {', '.join(str(x) for x in v)}")
            elif v is not None:
                parts.append(f"{k}: {v}")
        return "; ".join(parts)
    return str(vo)


def _build_match_reasons(hit: dict, query_labels: list[str]) -> list[str]:
    """Produce human-readable match reason strings from a Milvus hit dict."""
    reasons: list[str] = []
    score = float(hit.get("score", 0.0))
    if score >= 0.85:
        reasons.append(f"high semantic similarity ({score:.2f})")
    elif score >= 0.70:
        reasons.append(f"strong semantic similarity ({score:.2f})")
    else:
        reasons.append(f"moderate semantic similarity ({score:.2f})")

    opp_score = hit.get("opportunity_score")
    if opp_score and int(opp_score) >= 70:
        reasons.append(f"high historical opportunity score ({opp_score})")

    if "company_info:lead_profiles" in query_labels:
        industry = hit.get("industry", "")
        if industry:
            reasons.append(f"same industry: {industry}")
    if "buying_signals:lead_profiles" in query_labels:
        reasons.append("matching buying signal profile")
    if "jd_analysis:prospect_profiles" in query_labels:
        reasons.append("matching JD/hiring profile")

    return reasons
