# Agent Memory Index — genai-architect

## Project Context
- [Sales Intelligence Engine — Project Context](project_sales_intelligence_engine.md) — Core project identity, 3-stage ERP flow, clean architecture conventions, implementation status as of 2026-03-14

## Architectural Decisions
- [Authoritative Model Decision — gpt-4o / gpt-4o-mini](decision_model_allocation.md) — OpenAI SDK is the only LLM provider; corrections to stale Claude references in ARCHITECTURE_PLAN.md
- [LangGraph Fan-Out Decision — Send API](decision_langgraph_fanout.md) — Use Send API (not parallel node groups) for dynamic conditional fan-out across all 3 stages; langgraph>=0.2,<0.3
- [AgentState TypedDict Schema — Authoritative V1](decision_agent_state_schema.md) — Required vs NotRequired field decisions, section ownership, governance rules for schema changes
