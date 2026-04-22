# META-ORCHESTRATOR AUTHORIZATION REQUIRED for any changes to AgentState fields.
# T1 Architecture Gate Approved: 2026-03-14
# T4 Amendment: errors/sources_used annotated with operator.add reducer for LangGraph
#   Send API fan-out correctness. Approved: 2026-03-14.
# T4 Amendment: rag_queries_used annotated with operator.add reducer for consistency
#   with other list fields and future topology changes. Approved: 2026-03-14.
# Amendment: source_citations annotated with operator.add reducer so all 4 parallel
#   agent nodes can append citation dicts without last-writer-wins collision. 2026-03-17.
# Amendment: force_refresh NotRequired[bool] added to allow cache bypass on demand. 2026-03-19.
from __future__ import annotations
import operator
from typing import Annotated, TypedDict, NotRequired


class AgentState(TypedDict):
    # Required — always present in every state
    lead_id: str
    domain: str
    cache_hit: bool
    # operator.add reducer: concurrent Send-API nodes append to these lists (no last-writer-wins)
    errors: Annotated[list[str], operator.add]
    sources_used: Annotated[list[str], operator.add]
    raw_inputs: dict

    # Optional — populated as the pipeline progresses
    prospect_id: NotRequired[str]
    opportunity_id: NotRequired[str]
    company_name: NotRequired[str]

    # Category results (8 intelligence categories)
    company_info: NotRequired[dict]
    recent_activity: NotRequired[dict]
    competitive_context: NotRequired[dict]
    prospect_profile: NotRequired[dict]
    personal_interests: NotRequired[dict]
    buying_signals: NotRequired[dict]
    decision_hierarchy: NotRequired[dict]
    engagement_history: NotRequired[dict]

    # Derived results
    opportunity_score: NotRequired[int]
    jd_analysis: NotRequired[dict]
    similar_leads: NotRequired[list]
    market_insights: NotRequired[dict]
    rag_queries_used: NotRequired[Annotated[list[str], operator.add]]

    # Source citations — collected from all agents as JSON-serialisable dicts
    # operator.add reducer required: 4 parallel Send-API nodes each append their citations
    source_citations: NotRequired[Annotated[list, operator.add]]

    # Control fields
    gaps: NotRequired[list[str]]
    overall_confidence: NotRequired[float]
    force_refresh: NotRequired[bool]

    # Output — written by format_response_node, read by the use case layer
    formatted_response: NotRequired[dict]
