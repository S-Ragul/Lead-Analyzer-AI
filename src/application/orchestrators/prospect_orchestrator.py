from __future__ import annotations
import dataclasses
import logging
import uuid
from datetime import datetime, timezone

from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from src.application.orchestrators.agent_state import AgentState
from src.application.agents.company_research_agent import CompanyResearchAgent
from src.application.agents.prospect_profile_agent import ProspectProfileAgent
from src.application.agents.signal_detection_agent import SignalDetectionAgent
from src.application.agents.decision_hierarchy_agent import DecisionHierarchyAgent
from src.application.agents.jd_analyzer_agent import JDAnalyzerAgent
from src.application.pipelines.rag_pipeline import RAGPipeline
from src.application.pipelines.signal_scoring_engine import SignalScoringEngine
from src.domain.entities.intelligence_report import IntelligenceReport, ReportMetadata
from src.domain.entities.prospect import Prospect, ProspectStatus
from src.domain.value_objects.company_info import CompanyInfo
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.value_objects.competitive_context import CompetitiveContext
from src.domain.value_objects.prospect_profile import ProspectProfileVO
from src.domain.value_objects.personal_interests import PersonalInterests
from src.domain.value_objects.buying_signal import BuyingSignal
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy

logger = logging.getLogger(__name__)

# Gap → agent node mapping (multiple gaps can map to the same agent)
_GAP_TO_NODE: dict[str, str] = {
    "company_info": "company_research_node",
    "recent_activity": "company_research_node",
    "competitive_context": "company_research_node",
    "prospect_profile": "prospect_profile_node",
    "personal_interests": "prospect_profile_node",
    "buying_signals": "signal_detection_node",
    "decision_hierarchy": "decision_hierarchy_node",
}

# Confidence threshold: categories below this are treated as gaps
_GAP_THRESHOLD = 0.5


class ProspectOrchestrator:
    """
    Stage 2 LangGraph orchestrator for the Prospect Intelligence pipeline.

    Graph flow:
        START
          → load_lead_node            (load Stage 1 lead report from DB)
          → cache_check_node          (check Redis for existing prospect analysis)
          → [cache_hit]  → format_response_node → END
          → [no cache]   → gap_analysis_node
          → fan-out via Send (_route_gaps):
              jd_analyzer_node          (always — Stage 2 addition)
              company_research_node     (if company_info/recent_activity/competitive_context gaps)
              prospect_profile_node     (if prospect_profile/personal_interests gaps)
              signal_detection_node     (if buying_signals gaps)
              decision_hierarchy_node   (if decision_hierarchy gaps)
            → merge_agent_results_node
                → rag_pipeline_node
                    → signal_scoring_node
                        → persist_node
                            → format_response_node
                                → END

    All nodes return a partial AgentState update dict. State is never mutated in-place.
    """

    def __init__(
        self,
        company_research_agent: CompanyResearchAgent,
        prospect_profile_agent: ProspectProfileAgent,
        signal_detection_agent: SignalDetectionAgent,
        decision_hierarchy_agent: DecisionHierarchyAgent,
        jd_analyzer_agent: JDAnalyzerAgent,
        rag_pipeline: RAGPipeline,
        signal_scoring_engine: SignalScoringEngine,
        lead_repository,      # ILeadRepository
        prospect_repository,  # IProspectRepository
        redis_cache,          # ICacheService
    ) -> None:
        self._company_research = company_research_agent
        self._prospect_profile = prospect_profile_agent
        self._signal_detection = signal_detection_agent
        self._decision_hierarchy = decision_hierarchy_agent
        self._jd_analyzer = jd_analyzer_agent
        self._rag = rag_pipeline
        self._scoring = signal_scoring_engine
        self._lead_repo = lead_repository
        self._prospect_repo = prospect_repository
        self._cache = redis_cache
        self.compiled_graph = self._build_graph()

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self):
        graph = StateGraph(AgentState)

        graph.add_node("load_lead_node", self._load_lead_node)
        graph.add_node("cache_check_node", self._cache_check_node)
        graph.add_node("gap_analysis_node", self._gap_analysis_node)
        graph.add_node("jd_analyzer_node", self._jd_analyzer_node)
        graph.add_node("company_research_node", self._company_research_node)
        graph.add_node("prospect_profile_node", self._prospect_profile_node)
        graph.add_node("signal_detection_node", self._signal_detection_node)
        graph.add_node("decision_hierarchy_node", self._decision_hierarchy_node)
        graph.add_node("merge_agent_results_node", self._merge_agent_results_node)
        graph.add_node("rag_pipeline_node", self._rag_pipeline_node)
        graph.add_node("signal_scoring_node", self._signal_scoring_node)
        graph.add_node("persist_node", self._persist_node)
        graph.add_node("format_response_node", self._format_response_node)

        graph.add_edge(START, "load_lead_node")
        graph.add_edge("load_lead_node", "cache_check_node")

        # Conditional: cache hit → format_response; else → gap_analysis
        graph.add_conditional_edges(
            "cache_check_node",
            self._route_after_cache_check,
            ["format_response_node", "gap_analysis_node"],
        )

        # Conditional fan-out based on detected gaps
        graph.add_conditional_edges(
            "gap_analysis_node",
            self._route_gaps,
            [
                "jd_analyzer_node",
                "company_research_node",
                "prospect_profile_node",
                "signal_detection_node",
                "decision_hierarchy_node",
            ],
        )

        # All agent nodes converge at merge barrier
        for node in [
            "jd_analyzer_node",
            "company_research_node",
            "prospect_profile_node",
            "signal_detection_node",
            "decision_hierarchy_node",
        ]:
            graph.add_edge(node, "merge_agent_results_node")

        graph.add_edge("merge_agent_results_node", "rag_pipeline_node")
        graph.add_edge("rag_pipeline_node", "signal_scoring_node")
        graph.add_edge("signal_scoring_node", "persist_node")
        graph.add_edge("persist_node", "format_response_node")
        graph.add_edge("format_response_node", END)

        return graph.compile()

    def _route_after_cache_check(self, state: AgentState):
        if state.get("cache_hit"):
            return "format_response_node"
        return "gap_analysis_node"

    def _route_gaps(self, state: AgentState):
        """
        Always fan-out to jd_analyzer_node.
        Additionally fan-out to gap-filling agents based on identified gaps.
        Deduplicates: multiple gaps mapping to the same agent produce a single Send.
        """
        sends = [Send("jd_analyzer_node", state)]

        nodes_to_run: set[str] = set()
        for gap in state.get("gaps", []):
            node = _GAP_TO_NODE.get(gap)
            if node:
                nodes_to_run.add(node)

        for node in nodes_to_run:
            sends.append(Send(node, state))

        return sends

    # ------------------------------------------------------------------
    # Node implementations
    # ------------------------------------------------------------------

    async def _load_lead_node(self, state: AgentState) -> dict:
        """Load Stage 1 lead report from the database and populate state with category dicts."""
        lead_id = state.get("lead_id", "")
        if not lead_id:
            return {"errors": ["load_lead: lead_id is required"]}

        try:
            report = await self._lead_repo.get_by_lead_id(lead_id)
        except Exception as e:
            logger.error(f"load_lead_node DB error: {e}")
            return {"errors": [f"load_lead: DB error: {e}"]}

        if report is None:
            return {"errors": [f"load_lead: no lead report found for lead_id={lead_id}"]}

        update: dict = {"domain": report.metadata.resolved_domain}

        for category in [
            "company_info", "recent_activity", "competitive_context",
            "prospect_profile", "personal_interests", "buying_signals",
            "decision_hierarchy", "engagement_history",
        ]:
            vo = getattr(report, category, None)
            if vo is not None:
                update[category] = dataclasses.asdict(vo)

        return update

    async def _cache_check_node(self, state: AgentState) -> dict:
        """Check Redis for an existing prospect analysis."""
        raw = state.get("raw_inputs", {})
        prospect_id = state.get("prospect_id") or raw.get("prospect_id", "")
        if not prospect_id:
            return {"cache_hit": False}

        cache_key = f"prospect:{prospect_id}"
        try:
            cached = await self._cache.get(cache_key)
            if cached:
                return {"cache_hit": True, **cached}
        except Exception:
            pass

        return {"cache_hit": False}

    async def _gap_analysis_node(self, state: AgentState) -> dict:
        """
        Identify intelligence gaps (missing or low-confidence categories).
        Sets state["gaps"] to a list of category names that need enrichment.
        """
        gaps: list[str] = []
        for category in [
            "company_info", "recent_activity", "competitive_context",
            "prospect_profile", "personal_interests", "buying_signals",
            "decision_hierarchy",
        ]:
            cat_dict = state.get(category)
            if cat_dict is None:
                gaps.append(category)
            elif isinstance(cat_dict, dict):
                confidence = float(cat_dict.get("confidence", 0.0))
                if confidence < _GAP_THRESHOLD:
                    gaps.append(category)

        return {"gaps": gaps}

    async def _jd_analyzer_node(self, state: AgentState) -> dict:
        return await self._jd_analyzer.run(state)

    async def _company_research_node(self, state: AgentState) -> dict:
        return await self._company_research.run(state)

    async def _prospect_profile_node(self, state: AgentState) -> dict:
        return await self._prospect_profile.run(state)

    async def _signal_detection_node(self, state: AgentState) -> dict:
        return await self._signal_detection.run(state)

    async def _decision_hierarchy_node(self, state: AgentState) -> dict:
        return await self._decision_hierarchy.run(state)

    async def _merge_agent_results_node(self, state: AgentState) -> dict:
        """Synchronization barrier — all concurrent agent nodes converge here."""
        return {}

    async def _rag_pipeline_node(self, state: AgentState) -> dict:
        domain = state.get("domain", "")
        try:
            engagement_history = await self._rag.retrieve_engagement_history(domain)
            return {"engagement_history": dataclasses.asdict(engagement_history)}
        except Exception as e:
            logger.error(f"prospect rag_pipeline_node failed: {e}")
            return {"errors": [f"rag_pipeline: {e}"]}

    async def _signal_scoring_node(self, state: AgentState) -> dict:
        try:
            score = self._scoring.compute(state)
            return {"opportunity_score": score.normalized_score}
        except Exception as e:
            logger.error(f"prospect signal_scoring_node failed: {e}")
            return {
                "opportunity_score": 0,
                "errors": [f"signal_scoring: {e}"],
            }

    async def _persist_node(self, state: AgentState) -> dict:
        """Persist prospect + enriched report to DB and embed in the vector store."""
        from src.domain.value_objects.engagement_history import EngagementHistory
        from src.domain.value_objects.signal_score import SignalScore

        try:
            now = datetime.now(timezone.utc)
            lead_id = state.get("lead_id", "")
            raw = state.get("raw_inputs", {})
            prospect_id = state.get("prospect_id") or raw.get("prospect_id", str(uuid.uuid4()))

            def _safe_vo(cls, data):
                if not data:
                    return None
                try:
                    return cls(**data)
                except Exception:
                    return None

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
                opportunity_id=state.get("opportunity_id"),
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

            additional_contact = raw.get("additional_contact") or {}
            prospect = Prospect(
                prospect_id=prospect_id,
                lead_id=lead_id,
                contact_name=additional_contact.get("name"),
                contact_phone=additional_contact.get("phone"),
                contact_linkedin=additional_contact.get("linkedin_url") or raw.get("linkedin_url"),
                job_description=raw.get("job_description"),
                status=ProspectStatus.COMPLETED,
                created_at=now,
                updated_at=now,
            )

            await self._prospect_repo.save(prospect, report)
            await self._rag.embed_and_store_prospect(prospect_id, report, state.get("domain", ""))

            if jd_vo:
                await self._rag.embed_and_store_jd(
                    lead_id=lead_id,
                    prospect_id=prospect_id,
                    domain=state.get("domain", ""),
                    jd_analysis=jd_vo,
                )

            cache_key = f"prospect:{prospect_id}"
            await self._cache.set(
                cache_key,
                dataclasses.asdict(report),
                ttl_seconds=7 * 86400,
            )

            return {"prospect_id": prospect_id}

        except Exception as e:
            logger.error(f"prospect persist_node failed: {e}")
            return {"errors": [f"persist: {e}"]}

    async def _format_response_node(self, state: AgentState) -> dict:
        """Assemble the final response summary from state."""
        raw = state.get("raw_inputs", {})
        prospect_id = state.get("prospect_id") or raw.get("prospect_id", "")

        # Compute enriched categories: gaps that now have data
        original_gaps = set(state.get("gaps", []))
        enriched: list[str] = []
        for category in original_gaps:
            if state.get(category):
                enriched.append(category)

        return {
            "formatted_response": {
                "lead_id": state.get("lead_id"),
                "prospect_id": prospect_id,
                "domain": state.get("domain"),
                "cache_hit": state.get("cache_hit", False),
                "opportunity_score": state.get("opportunity_score"),
                "gaps": state.get("gaps", []),
                "enriched_categories": enriched,
                "gaps_filled": len(enriched),
                "errors": state.get("errors", []),
                "sources_used": state.get("sources_used", []),
                # Pass through all category data for response mapping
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
