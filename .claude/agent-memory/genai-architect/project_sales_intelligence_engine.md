---
name: Sales Intelligence Engine — Project Context
description: Core project identity, 3-stage ERP flow, and clean architecture conventions for the Sales Intelligence Engine
type: project
---

## What This Project Is

A 3-stage AI Sales Intelligence Engine integrated with an ERP system via 3 REST APIs.
Stages map to ERP flows: Lead → Prospect → Opportunity. Data is enriched progressively — never re-fetched if already available.

## Stage Responsibilities

- **Stage 1 (Lead):** POST /api/v1/lead/analyze — run 4 agents in parallel, cache result 7 days
- **Stage 2 (Prospect):** POST /api/v1/prospect/analyze — load Stage 1 data, gap-analyze, selectively re-run only missing categories, parse JD
- **Stage 3 (Opportunity):** POST /api/v1/opportunity/analyze — auto-generate RAG queries from profile, multi-collection Milvus search, rank similar leads

## Architecture

Clean Architecture (Onion Model): domain/ ← application/ ← infrastructure/ ← presentation/
Dependency rule strictly enforced — domain layer has zero external imports.

## Current Implementation Status (as of 2026-03-14)

Greenfield build. No implementation files exist yet. Architecture and planning documents are complete.
T1 architecture work authorized by meta-orchestrator on 2026-03-14.
The three T1 deliverables (AgentState schema, LangGraph fan-out pattern, model confirmation) were produced on 2026-03-14.
