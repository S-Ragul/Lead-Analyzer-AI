from __future__ import annotations
import dataclasses
import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from src.application.orchestrators.agent_state import AgentState
from src.application.agents.company_research_agent import CompanyResearchAgent
from src.application.agents.prospect_profile_agent import ProspectProfileAgent
from src.application.agents.signal_detection_agent import SignalDetectionAgent
from src.application.agents.decision_hierarchy_agent import DecisionHierarchyAgent
from src.application.pipelines.rag_pipeline import RAGPipeline
from src.application.pipelines.signal_scoring_engine import SignalScoringEngine
from src.domain.entities.intelligence_report import IntelligenceReport, ReportMetadata
from src.domain.value_objects.company_info import CompanyInfo
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.value_objects.competitive_context import CompetitiveContext
from src.domain.value_objects.prospect_profile import ProspectProfileVO
from src.domain.value_objects.personal_interests import PersonalInterests
from src.domain.value_objects.buying_signal import BuyingSignal
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy

logger = logging.getLogger(__name__)


class LeadOrchestrator:
    """
    Stage 1 LangGraph orchestrator for the Lead Intelligence pipeline.

    Graph flow:
        START
          → input_resolver_node      (derive domain from raw_inputs)
          → cache_check_node         (check Redis + DB cache)
          → [cache_hit]  → format_response_node → END
          → [no cache]   → fan-out via Send API:
              company_research_node ─┐
              prospect_profile_node  ├─→ merge_agent_results_node
              signal_detection_node  │      → rag_pipeline_node
              decision_hierarchy_node┘         → signal_scoring_node
                                                    → persist_node
                                                        → format_response_node
                                                            → END

    All nodes return dict (partial state update). State is never mutated in-place.
    """

    def __init__(
        self,
        company_research_agent: CompanyResearchAgent,
        prospect_profile_agent: ProspectProfileAgent,
        signal_detection_agent: SignalDetectionAgent,
        decision_hierarchy_agent: DecisionHierarchyAgent,
        rag_pipeline: RAGPipeline,
        signal_scoring_engine: SignalScoringEngine,
        lead_repository,   # ILeadRepository — injected at runtime
        redis_cache,       # ICacheService — injected at runtime
    ) -> None:
        self._company_research = company_research_agent
        self._prospect_profile = prospect_profile_agent
        self._signal_detection = signal_detection_agent
        self._decision_hierarchy = decision_hierarchy_agent
        self._rag = rag_pipeline
        self._scoring = signal_scoring_engine
        self._lead_repo = lead_repository
        self._cache = redis_cache
        self.compiled_graph = self._build_graph()

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self):
        graph = StateGraph(AgentState)

        graph.add_node("input_resolver_node", self._input_resolver_node)
        graph.add_node("cache_check_node", self._cache_check_node)
        graph.add_node("company_research_node", self._company_research_node)
        graph.add_node("prospect_profile_node", self._prospect_profile_node)
        graph.add_node("signal_detection_node", self._signal_detection_node)
        graph.add_node("decision_hierarchy_node", self._decision_hierarchy_node)
        graph.add_node("merge_agent_results_node", self._merge_agent_results_node)
        graph.add_node("rag_pipeline_node", self._rag_pipeline_node)
        graph.add_node("signal_scoring_node", self._signal_scoring_node)
        graph.add_node("persist_node", self._persist_node)
        graph.add_node("format_response_node", self._format_response_node)

        graph.add_edge(START, "input_resolver_node")
        graph.add_edge("input_resolver_node", "cache_check_node")

        # Conditional: cache hit → skip to format; no cache → fan-out via Send
        graph.add_conditional_edges(
            "cache_check_node",
            self._route_after_cache_check,
            [
                "format_response_node",
                "company_research_node",
                "prospect_profile_node",
                "signal_detection_node",
                "decision_hierarchy_node",
            ],
        )

        # All 4 agent nodes converge at merge barrier
        for node in [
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
        """
        Router function for the conditional edge after cache_check_node.

        If cache hit: return a direct edge to format_response_node.
        If no cache:  return a list of Send objects to fan-out all 4 agents in parallel.
        """
        if state.get("cache_hit"):
            return "format_response_node"
        return [
            Send("company_research_node", state),
            Send("prospect_profile_node", state),
            Send("signal_detection_node", state),
            Send("decision_hierarchy_node", state),
        ]

    # ------------------------------------------------------------------
    # Node implementations
    # ------------------------------------------------------------------

    async def _input_resolver_node(self, state: AgentState) -> dict:
        """Derive the company domain from raw_inputs fields."""
        logger.info("[lead] NODE: input_resolver")
        raw = state.get("raw_inputs", {})
        domain = ""
        errors = list(state.get("errors", []))

        company_url = raw.get("company_url", "")
        contact_email = raw.get("contact_email", "")

        if company_url:
            import re
            m = re.search(r"(?:https?://)?(?:www\.)?([^/\s]+)", str(company_url))
            domain = m.group(1) if m else ""
        elif contact_email and "@" in contact_email:
            domain = contact_email.split("@")[1]
        elif raw.get("company_name"):
            domain = raw["company_name"].lower().replace(" ", "") + ".com"
        else:
            errors.append(
                "input_resolver: no domain derivable — "
                "missing company_url, contact_email, and company_name"
            )

        logger.info(f"[lead] input_resolver → domain={domain!r}")
        return {
            "domain": domain,
            "company_name": raw.get("company_name"),
            "errors": errors,
        }

    async def _cache_check_node(self, state: AgentState) -> dict:
        """Check Redis cache then DB for an existing report by domain.

        Cache is keyed by domain. If the incoming prospect name differs from the
        cached prospect name, the cache is treated as a MISS so all 4 agents
        re-run for the new person.
        """
        logger.info(f"[lead] NODE: cache_check | domain={state.get('domain')!r}")
        domain = state.get("domain", "")
        if not domain:
            return {"cache_hit": False}

        raw_inputs = state.get("raw_inputs") or {}
        contact_email = (raw_inputs.get("contact_email") or "").strip().lower()
        prospect_name = (raw_inputs.get("prospect_name") or "").strip().lower()

        # Cache key includes email when provided so different people at the
        # same company each get their own cache entry
        if contact_email:
            cache_key = f"lead:{domain}:{contact_email}"
        elif prospect_name:
            cache_key = f"lead:{domain}:{prospect_name}"
        else:
            cache_key = f"lead:{domain}"

        # force_refresh: bypass all cache lookups and delete stale Redis entry
        if state.get("force_refresh", False):
            logger.info(
                f"[lead] cache_check → FORCE REFRESH requested, bypassing cache for "
                f"domain={domain!r} key={cache_key!r}"
            )
            try:
                await self._cache.delete(cache_key)
                logger.info(f"[lead] cache_check → deleted Redis cache key {cache_key!r}")
            except Exception:
                pass  # non-critical — persist_node will overwrite TTL anyway
            return {"cache_hit": False}

        logger.info(f"[lead] cache_check → cache_key={cache_key!r}")

        try:
            cached = await self._cache.get(cache_key)
            if cached:
                logger.info(f"[lead] cache_check → CACHE HIT (Redis) for {cache_key!r}")
                return {"cache_hit": True, **cached}
        except Exception:
            pass

        try:
            report = await self._lead_repo.get_by_domain_and_email(
                domain, contact_email or None, prospect_name or None,
            )
            if report:
                logger.info(f"[lead] cache_check → CACHE HIT (PostgreSQL) for {cache_key!r}")
                return {
                    "cache_hit": True,
                    "company_info": dataclasses.asdict(report.company_info)
                    if report.company_info
                    else None,
                    "prospect_profile": dataclasses.asdict(report.prospect_profile)
                    if report.prospect_profile
                    else None,
                    "recent_activity": dataclasses.asdict(report.recent_activity)
                    if report.recent_activity
                    else None,
                    "buying_signals": dataclasses.asdict(report.buying_signals)
                    if report.buying_signals
                    else None,
                    "decision_hierarchy": dataclasses.asdict(report.decision_hierarchy)
                    if report.decision_hierarchy
                    else None,
                    "competitive_context": dataclasses.asdict(report.competitive_context)
                    if report.competitive_context
                    else None,
                    "engagement_history": dataclasses.asdict(report.engagement_history)
                    if report.engagement_history
                    else None,
                    "personal_interests": dataclasses.asdict(report.personal_interests)
                    if report.personal_interests
                    else None,
                    "opportunity_score": report.opportunity_score.normalized_score
                    if report.opportunity_score
                    else None,
                }
        except Exception:
            pass

        logger.info(f"[lead] cache_check → CACHE MISS — running all 4 agents in parallel")
        return {"cache_hit": False}

    async def _company_research_node(self, state: AgentState) -> dict:
        logger.info("[lead] NODE: company_research_agent [parallel]")
        result = await self._company_research.run(state)
        logger.info("[lead] company_research_agent DONE")
        return result

    async def _prospect_profile_node(self, state: AgentState) -> dict:
        logger.info("[lead] NODE: prospect_profile_agent [parallel]")
        result = await self._prospect_profile.run(state)
        logger.info("[lead] prospect_profile_agent DONE")
        return result

    async def _signal_detection_node(self, state: AgentState) -> dict:
        logger.info("[lead] NODE: signal_detection_agent [parallel]")
        result = await self._signal_detection.run(state)
        logger.info("[lead] signal_detection_agent DONE")
        return result

    async def _decision_hierarchy_node(self, state: AgentState) -> dict:
        logger.info("[lead] NODE: decision_hierarchy_agent [parallel]")
        result = await self._decision_hierarchy.run(state)
        logger.info("[lead] decision_hierarchy_agent DONE")
        return result

    async def _merge_agent_results_node(self, state: AgentState) -> dict:
        """
        Synchronization barrier — all 4 agent nodes converge here.
        LangGraph's state reducer has already merged the partial dicts.
        No additional processing is required.
        """
        logger.info("[lead] NODE: merge_agent_results (all 4 agents converged)")
        return {}

    async def _rag_pipeline_node(self, state: AgentState) -> dict:
        """Retrieve engagement history from the vector store for this domain."""
        logger.info(f"[lead] NODE: rag_pipeline | domain={state.get('domain')!r}")
        domain = state.get("domain", "")
        try:
            engagement_history = await self._rag.retrieve_engagement_history(domain)
            return {"engagement_history": dataclasses.asdict(engagement_history)}
        except Exception as e:
            logger.error(f"rag_pipeline_node failed: {e}")
            return {"errors": state.get("errors", []) + [f"rag_pipeline: {e}"]}

    async def _signal_scoring_node(self, state: AgentState) -> dict:
        """Compute the opportunity score from populated agent state."""
        logger.info("[lead] NODE: signal_scoring")
        try:
            score = self._scoring.compute(state)
            logger.info(f"[lead] signal_scoring → opportunity_score={score.normalized_score}")
            return {"opportunity_score": score.normalized_score}
        except Exception as e:
            logger.error(f"signal_scoring_node failed: {e}")
            return {
                "opportunity_score": 0,
                "errors": state.get("errors", []) + [f"signal_scoring: {e}"],
            }

    async def _persist_node(self, state: AgentState) -> dict:
        """Persist the lead + report to the database and embed in the vector store."""
        logger.info(f"[lead] NODE: persist | lead_id={state.get('lead_id')!r}")
        from src.domain.entities.lead import Lead, LeadStatus

        try:
            now = datetime.now(timezone.utc)
            domain = state.get("domain", "")
            lead_id = state.get("lead_id", "")

            report = _build_report_from_state(state, now)
            lead = Lead(
                lead_id=lead_id,
                domain=domain,
                company_url=state["raw_inputs"].get("company_url"),
                contact_email=state["raw_inputs"].get("contact_email"),
                linkedin_url=state["raw_inputs"].get("linkedin_url"),
                company_name=state.get("company_name"),
                prospect_name=state["raw_inputs"].get("prospect_name"),
                job_title=state["raw_inputs"].get("job_title"),
                status=LeadStatus.COMPLETED,
                created_at=now,
                updated_at=now,
            )

            logger.info(f"[lead] persist → saving to PostgreSQL")
            await self._lead_repo.save(lead, report)
            logger.info(f"[lead] persist → embedding in Milvus")
            await self._rag.embed_and_store_lead(lead_id, report, domain)
            logger.info(f"[lead] persist → caching in Redis (7d TTL)")

            contact_email = (state.get("raw_inputs", {}).get("contact_email") or "").strip().lower()
            prospect_name = (state.get("raw_inputs", {}).get("prospect_name") or "").strip().lower()
            if contact_email:
                cache_key = f"lead:{domain}:{contact_email}"
            elif prospect_name:
                cache_key = f"lead:{domain}:{prospect_name}"
            else:
                cache_key = f"lead:{domain}"
            cache_payload = dataclasses.asdict(report)
            cache_payload["source_citations"] = state.get("source_citations", [])
            await self._cache.set(
                cache_key,
                cache_payload,
                ttl_seconds=7 * 86400,
            )
        except Exception as e:
            logger.error(f"persist_node failed: {e}")
            return {"errors": state.get("errors", []) + [f"persist: {e}"]}

        return {}

    async def _format_response_node(self, state: AgentState) -> dict:
        """Assemble the final response summary from state."""
        logger.info("[lead] NODE: format_response → pipeline complete")
        return {
            "formatted_response": {
                "lead_id": state.get("lead_id"),
                "domain": state.get("domain"),
                "cache_hit": state.get("cache_hit", False),
                "opportunity_score": state.get("opportunity_score"),
                "errors": state.get("errors", []),
                "sources_used": state.get("sources_used", []),
                "source_citations": state.get("source_citations", []),
            }
        }


# ---------------------------------------------------------------------------
# Helper: reconstruct IntelligenceReport from AgentState dicts
# ---------------------------------------------------------------------------

def _build_report_from_state(state: AgentState, now: datetime) -> IntelligenceReport:
    """
    Reconstruct an IntelligenceReport from the dict representations stored in
    AgentState. Each category dict is validated back into its domain VO via a
    safe constructor that returns None on any field mismatch.
    """

    def _safe_vo(cls, data):
        if not data:
            return None
        try:
            return cls(**data)
        except Exception:
            return None

    from src.domain.value_objects.engagement_history import EngagementHistory
    from src.domain.value_objects.signal_score import SignalScore

    score = None
    if state.get("opportunity_score") is not None:
        score = SignalScore(
            raw_score=state["opportunity_score"],
            normalized_score=state["opportunity_score"],
            breakdown={},
        )

    return IntelligenceReport(
        report_id=str(uuid.uuid4()),
        lead_id=state.get("lead_id", ""),
        prospect_id=state.get("prospect_id"),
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
        jd_analysis=None,
        metadata=ReportMetadata(
            sources_used=state.get("sources_used", []),
            confidence=state.get("overall_confidence", 0.0),
            resolved_domain=state.get("domain", ""),
            cached=state.get("cache_hit", False),
            analyzed_at=now,
        ),
    )
