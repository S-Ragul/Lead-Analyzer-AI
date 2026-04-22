---
name: LangGraph Fan-Out Decision — Send API for all 3 stages
description: Architectural decision to use LangGraph Send API (not parallel node groups) for parallel agent dispatch in all 3 graphs
type: project
---

## Decision Date
2026-03-14

## Decision

Use LangGraph Send API for fan-out in Stage 1, Stage 2, and Stage 3 graphs.
Do NOT use parallel node groups (add_edge to multiple nodes).

## Rationale

Stage 2 gap_analyzer_node must dispatch a DYNAMIC list of agents based on the `gaps` field.
Send API supports dynamic fan-out via a list comprehension in the routing function.
Parallel node groups require static edge definitions and cannot express conditional parallel dispatch.
Standardizing on Send in Stage 1 means Stage 2 reuses the identical pattern with one routing function change.

## Version Constraint

langgraph>=0.2,<0.3 — Send API is stable from 0.2.x onward.
Do not upgrade to 0.3.x without re-validating graph compilation.

## Fan-Out Pattern (Stage 1)

Routing function `route_after_cache_check` returns either:
- list[Send] — one Send per agent node, each receiving full current state snapshot
- str "format_response_node" — cache hit path, skip all agents

Fan-in: all 4 parallel agent nodes have edges to merge_agent_results_node.
LangGraph barrier: merge_agent_results_node executes only after ALL 4 Send branches complete.

## Stage 2 Adaptation

Routing function `_route_gaps(state)` returns:
- [Send("company_research_node", state) for each node in state["gaps"]]
- "cross_validate_node" directly if gaps list is empty

## Key Implementation Detail — Disjoint State Keys

Each parallel agent owns disjoint output keys. No two agents write the same key.
LangGraph merges partial dicts with last-write-wins — overlapping keys silently drop one branch's result.
Key ownership is fixed and must not be changed without genai-architect review.
