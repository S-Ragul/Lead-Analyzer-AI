---
name: AgentState TypedDict Schema — Authoritative V1
description: Finalized AgentState TypedDict for all 3 LangGraph graphs; documents Required vs NotRequired field decisions and section ownership
type: project
---

## Decision Date
2026-03-14

## Canonical File Location
src/application/orchestrators/agent_state.py

## Schema Structure

7 sections in the TypedDict:
1. ERP-provided identifiers: lead_id (Required), prospect_id (NotRequired), opportunity_id (NotRequired)
2. Lead stage inputs: domain (Required), company_url/contact_email/linkedin_url/company_name/prospect_name/job_title (all NotRequired)
3. Prospect stage inputs: additional_contact, job_description (both NotRequired)
4. Opportunity stage inputs: region_scope (NotRequired)
5. 8 intelligence categories: all NotRequired (dict — serialized VOs)
6. Derived fields: opportunity_score, overall_confidence, jd_analysis, similar_leads, market_insights, rag_queries_used (all NotRequired)
7. Control fields: cache_hit (Required bool), gaps (NotRequired list[str]), errors (Required list[str]), sources_used (Required list[str]), raw_inputs (Required dict)

## Required Fields (must be present for all 3 graph invocations)
- lead_id: str
- domain: str (resolved by input_resolver_node; may be empty string for company_name-only inputs)
- cache_hit: bool
- errors: list[str]
- sources_used: list[str]
- raw_inputs: dict

## Critical Governance Rules for This File

- Shared across all 3 LangGraph graphs — changes cascade everywhere
- Adding NotRequired field: low risk, still requires meta-orchestrator authorization
- Changing/removing Required field: high risk, requires coordinated update across all node functions in all 3 orchestrators
- All 3 orchestrators must be tested together before any AgentState change is merged

## State Mutation Rules

Nodes return partial dict — never mutate state in place.
List append pattern: state["errors"] + [new_item] — NEVER .append()
These rules are enforced to maintain LangGraph immutability guarantees in parallel branches.
