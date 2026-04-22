from __future__ import annotations
import dataclasses
import logging
import uuid
from datetime import datetime, timezone

from langgraph.graph import StateGraph, START, END

from src.application.orchestrators.agent_state import AgentState
from src.application.pipelines.rag_pipeline import RAGPipeline
from src.application.pipelines.signal_scoring_engine import SignalScoringEngine
from src.domain.entities.intelligence_report import IntelligenceReport, ReportMetadata
from src.domain.entities.opportunity import Opportunity, OpportunityStatus
from src.domain.value_objects.company_info import CompanyInfo
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.value_objects.competitive_context import CompetitiveContext
from src.domain.value_objects.prospect_profile import ProspectProfileVO
from src.domain.value_objects.personal_interests import PersonalInterests
from src.domain.value_objects.buying_signal import BuyingSignal
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy

logger = logging.getLogger(__name__)


class OpportunityOrchestrator:
    """
    Stage 3 LangGraph orchestrator for the Opportunity Intelligence pipeline.

    Graph flow:
        START
          → load_prospect_node        (load Stage 2 prospect report from DB)
          → cache_check_node          (check Redis for existing opportunity)
          → [cache_hit]  → format_response_node → END
          → [no cache]   → similar_leads_node    (multi-query Milvus similarity search)
                              → merge_results_node   (reserved synchronization barrier)
                                  → market_insights_node  (LLM synthesis — uses similar_leads from state)
                                      → signal_scoring_node
                                          → persist_node
                                              → format_response_node
                                                  → END

    All nodes return partial AgentState update dicts. State is never mutated in-place.
    """

    def __init__(
        self,
        rag_pipeline: RAGPipeline,
        signal_scoring_engine: SignalScoringEngine,
        prospect_repository,   # IProspectRepository
        opportunity_repository,  # IOpportunityRepository
        redis_cache,             # ICacheService
    ) -> None:
        self._rag = rag_pipeline
        self._scoring = signal_scoring_engine
        self._prospect_repo = prospect_repository
        self._opportunity_repo = opportunity_repository
        self._cache = redis_cache
        self.compiled_graph = self._build_graph()

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self):
        graph = StateGraph(AgentState)

        graph.add_node("load_prospect_node", self._load_prospect_node)
        graph.add_node("cache_check_node", self._cache_check_node)
        graph.add_node("similar_leads_node", self._similar_leads_node)
        graph.add_node("market_insights_node", self._market_insights_node)
        graph.add_node("merge_results_node", self._merge_results_node)
        graph.add_node("signal_scoring_node", self._signal_scoring_node)
        graph.add_node("persist_node", self._persist_node)
        graph.add_node("format_response_node", self._format_response_node)

        graph.add_edge(START, "load_prospect_node")
        graph.add_edge("load_prospect_node", "cache_check_node")

        graph.add_conditional_edges(
            "cache_check_node",
            self._route_after_cache_check,
            ["format_response_node", "similar_leads_node"],
        )

        graph.add_edge("similar_leads_node", "merge_results_node")
        graph.add_edge("merge_results_node", "market_insights_node")
        graph.add_edge("market_insights_node", "signal_scoring_node")
        graph.add_edge("signal_scoring_node", "persist_node")
        graph.add_edge("persist_node", "format_response_node")
        graph.add_edge("format_response_node", END)

        return graph.compile()

    def _route_after_cache_check(self, state: AgentState):
        if state.get("cache_hit"):
            return "format_response_node"
        return "similar_leads_node"

    # ------------------------------------------------------------------
    # Node implementations
    # ------------------------------------------------------------------

    async def _load_prospect_node(self, state: AgentState) -> dict:
        """Load Stage 2 prospect report from the database and populate state."""
        raw = state.get("raw_inputs", {})
        prospect_id = state.get("prospect_id") or raw.get("prospect_id", "")
        if not prospect_id:
            return {"errors": ["load_prospect: prospect_id is required"]}

        try:
            report = await self._prospect_repo.get_by_prospect_id(prospect_id)
        except Exception as e:
            logger.error(f"load_prospect_node DB error: {e}")
            return {"errors": [f"load_prospect: DB error: {e}"]}

        if report is None:
            return {"errors": [f"load_prospect: no prospect report found for prospect_id={prospect_id}"]}

        update: dict = {
            "domain": report.metadata.resolved_domain,
            "lead_id": report.lead_id,
        }

        for category in [
            "company_info", "recent_activity", "competitive_context",
            "prospect_profile", "personal_interests", "buying_signals",
            "decision_hierarchy", "engagement_history",
        ]:
            vo = getattr(report, category, None)
            if vo is not None:
                try:
                    update[category] = dataclasses.asdict(vo)
                except Exception as e:
                    logger.error(f"load_prospect_node: failed to serialize {category}: {e}")

        if report.jd_analysis is not None:
            try:
                update["jd_analysis"] = dataclasses.asdict(report.jd_analysis)
            except Exception as e:
                logger.error(f"load_prospect_node: failed to serialize jd_analysis: {e}")

        if report.opportunity_score is not None:
            update["opportunity_score"] = report.opportunity_score.normalized_score

        return update

    async def _cache_check_node(self, state: AgentState) -> dict:
        """Check Redis for an existing opportunity analysis."""
        raw = state.get("raw_inputs", {})
        opportunity_id = state.get("opportunity_id") or raw.get("opportunity_id", "")
        if not opportunity_id:
            return {"cache_hit": False}

        cache_key = f"opportunity:{opportunity_id}"
        try:
            cached = await self._cache.get(cache_key)
            if cached:
                return {"cache_hit": True, **cached}
        except Exception:
            pass

        return {"cache_hit": False}

    async def _similar_leads_node(self, state: AgentState) -> dict:
        """Run multi-query Milvus similarity search to find analogous historical leads."""
        from src.domain.entities.jd_analysis import JDAnalysis

        def _safe_vo(cls, data):
            if not data:
                return None
            try:
                return cls(**data)
            except Exception:
                return None

        raw = state.get("raw_inputs", {})
        region_scope = state.get("region_scope") or raw.get("region_scope")

        # Reconstruct a lightweight IntelligenceReport for similarity search
        report = IntelligenceReport(
            report_id="",
            lead_id=state.get("lead_id", ""),
            prospect_id=state.get("prospect_id"),
            opportunity_id=None,
            company_info=_safe_vo(CompanyInfo, state.get("company_info")),
            prospect_profile=_safe_vo(ProspectProfileVO, state.get("prospect_profile")),
            recent_activity=_safe_vo(RecentActivity, state.get("recent_activity")),
            buying_signals=_safe_vo(BuyingSignal, state.get("buying_signals")),
            decision_hierarchy=_safe_vo(DecisionHierarchy, state.get("decision_hierarchy")),
            competitive_context=_safe_vo(CompetitiveContext, state.get("competitive_context")),
            engagement_history=None,
            personal_interests=_safe_vo(PersonalInterests, state.get("personal_interests")),
            opportunity_score=None,
            jd_analysis=_safe_vo(JDAnalysis, state.get("jd_analysis")),
            metadata=ReportMetadata(
                sources_used=[],
                confidence=0.0,
                resolved_domain=state.get("domain", ""),
                cached=False,
                analyzed_at=datetime.now(timezone.utc),
            ),
        )

        try:
            similar, queries_used = await self._rag.search_similar_leads(
                report=report,
                region_scope=region_scope,
                top_k=10,
            )
            return {
                "similar_leads": similar,
                "rag_queries_used": queries_used,
            }
        except Exception as e:
            logger.error(f"similar_leads_node failed: {e}")
            return {"errors": [f"similar_leads: {e}"], "similar_leads": []}

    async def _market_insights_node(self, state: AgentState) -> dict:
        """Generate LLM market insights from intelligence data and similar leads."""
        try:
            similar = state.get("similar_leads", [])
            insights = await self._rag.generate_market_insights(
                state=state,
                similar_leads=similar,
            )
            return {"market_insights": insights}
        except Exception as e:
            logger.error(f"market_insights_node failed: {e}")
            return {"errors": [f"market_insights: {e}"], "market_insights": {}}

    async def _merge_results_node(self, state: AgentState) -> dict:
        """Synchronization barrier — similar_leads_node and market_insights_node converge here."""
        return {}

    async def _signal_scoring_node(self, state: AgentState) -> dict:
        """Compute final opportunity score with full Stage 3 context."""
        try:
            score = self._scoring.compute(state)
            return {"opportunity_score": score.normalized_score}
        except Exception as e:
            logger.error(f"opportunity signal_scoring_node failed: {e}")
            return {
                "opportunity_score": 0,
                "errors": [f"signal_scoring: {e}"],
            }

    async def _persist_node(self, state: AgentState) -> dict:
        """Persist opportunity entity + enriched report to DB and cache."""
        from src.domain.value_objects.engagement_history import EngagementHistory
        from src.domain.value_objects.signal_score import SignalScore

        def _safe_vo(cls, data):
            if not data:
                return None
            try:
                return cls(**data)
            except Exception:
                return None

        try:
            now = datetime.now(timezone.utc)
            raw = state.get("raw_inputs", {})
            lead_id = state.get("lead_id", "") or raw.get("lead_id", "")
            prospect_id = state.get("prospect_id") or raw.get("prospect_id", "")
            opportunity_id = state.get("opportunity_id") or raw.get("opportunity_id", str(uuid.uuid4()))
            region_scope = state.get("region_scope") or raw.get("region_scope") or []

            score = None
            if state.get("opportunity_score") is not None:
                score = SignalScore(
                    raw_score=state["opportunity_score"],
                    normalized_score=state["opportunity_score"],
                    breakdown={},
                )

            jd_dict = state.get("jd_analysis")
            jd_vo = None
            if jd_dict:
                from src.domain.entities.jd_analysis import JDAnalysis
                try:
                    jd_vo = JDAnalysis(
                        required_skills=jd_dict.get("required_skills") or [],
                        seniority=jd_dict.get("seniority") or "",
                        domain_area=jd_dict.get("domain_area") or "",
                        tech_stack=jd_dict.get("tech_stack") or [],
                        urgency_signals=jd_dict.get("urgency_signals") or [],
                        has_urgency=bool(jd_dict.get("has_urgency", False)),
                        raw_text=jd_dict.get("raw_text") or "",
                    )
                except Exception:
                    pass

            report = IntelligenceReport(
                report_id=str(uuid.uuid4()),
                lead_id=lead_id,
                prospect_id=prospect_id,
                opportunity_id=opportunity_id,
                company_info=_safe_vo(CompanyInfo, state.get("company_info")),
                prospect_profile=_safe_vo(ProspectProfileVO, state.get("prospect_profile")),
                recent_activity=_safe_vo(RecentActivity, state.get("recent_activity")),
                buying_signals=_safe_vo(BuyingSignal, state.get("buying_signals")),
                decision_hierarchy=_safe_vo(DecisionHierarchy, state.get("decision_hierarchy")),
                competitive_context=_safe_vo(CompetitiveContext, state.get("competitive_context")),
                engagement_history=_safe_vo(EngagementHistory, state.get("engagement_history")),
                personal_interests=_safe_vo(PersonalInterests, state.get("personal_interests")),
                opportunity_score=score,
                jd_analysis=jd_vo,
                metadata=ReportMetadata(
                    sources_used=state.get("sources_used", []),
                    confidence=state.get("overall_confidence", 0.0),
                    resolved_domain=state.get("domain", ""),
                    cached=False,
                    analyzed_at=now,
                ),
            )

            opportunity = Opportunity(
                opportunity_id=opportunity_id,
                prospect_id=prospect_id,
                lead_id=lead_id,
                region_scope=region_scope if isinstance(region_scope, list) else [],
                status=OpportunityStatus.COMPLETED,
                created_at=now,
                updated_at=now,
            )

            await self._opportunity_repo.save(opportunity, report)

            cache_key = f"opportunity:{opportunity_id}"
            await self._cache.set(
                cache_key,
                dataclasses.asdict(report),
                ttl_seconds=7 * 86400,
            )

            return {"opportunity_id": opportunity_id}

        except Exception as e:
            logger.error(f"opportunity persist_node failed: {e}")
            # Return opportunity_id even on failure so format_response_node can reference it
            raw = state.get("raw_inputs", {})
            opportunity_id_fallback = (
                state.get("opportunity_id") or raw.get("opportunity_id", "")
            )
            return {"errors": [f"persist: {e}"], "opportunity_id": opportunity_id_fallback}

    async def _format_response_node(self, state: AgentState) -> dict:
        """Assemble the final opportunity response from state."""
        raw = state.get("raw_inputs", {})
        return {
            "formatted_response": {
                "lead_id": state.get("lead_id") or raw.get("lead_id", ""),
                "prospect_id": state.get("prospect_id") or raw.get("prospect_id", ""),
                "opportunity_id": state.get("opportunity_id") or raw.get("opportunity_id", ""),
                "domain": state.get("domain"),
                "cache_hit": state.get("cache_hit", False),
                "opportunity_score": state.get("opportunity_score"),
                "similar_leads": state.get("similar_leads", []),
                "market_insights": state.get("market_insights", {}),
                "rag_queries_used": state.get("rag_queries_used", []),
                "errors": state.get("errors", []),
                "sources_used": state.get("sources_used", []),
                # Pass through all category data
                "company_info": state.get("company_info"),
                "recent_activity": state.get("recent_activity"),
                "competitive_context": state.get("competitive_context"),
                "prospect_profile": state.get("prospect_profile"),
                "personal_interests": state.get("personal_interests"),
                "buying_signals": state.get("buying_signals"),
                "decision_hierarchy": state.get("decision_hierarchy"),
                "engagement_history": state.get("engagement_history"),
                "jd_analysis": state.get("jd_analysis"),
            }
        }
