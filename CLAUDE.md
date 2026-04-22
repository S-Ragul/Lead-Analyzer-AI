# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## MANDATORY: Meta-Orchestrator Governance Rule

> **No implementation, refactor, architectural change, or multi-file operation may proceed without first invoking the `meta-orchestrator` agent.**

This is a hard rule. The `meta-orchestrator` is the decision authority for this project. Every task — no matter how small it appears — must be routed through it before any code is written, files are changed, or agents are invoked.

### What this means in practice

Before doing anything, invoke `meta-orchestrator` with:
- What the task is
- Which layers/files it touches
- Any constraints or context known so far

The `meta-orchestrator` will:
1. Decide which agents need to be engaged
2. Define execution order (sequential or parallel)
3. Identify conflicts or risks
4. Grant or block execution

**No agent — including `python-backend-developer`, `genai-developer`, `data-engineer`, `frontend-developer`, or any other — may begin work without a `meta-orchestrator` decision document.**

### The only exception

Read-only exploration (using `Explore` agent or file reads to understand existing code) does not require meta-orchestrator approval. Any action that **changes** files or **generates** new code does.

### Governance layers enforced by meta-orchestrator

```
Strategy      → product-strategist
Architecture  → genai-architect, ai-systems-architect, prompt-systems-architect, security-architect
Implementation→ python-backend-developer, genai-developer, data-engineer, frontend-developer, devops
Review        → code-quality-reviewer, security-code-reviewer, performance-code-reviewer, tester, api-contract-reviewer
Intelligence  → ai-evaluation-lead, cost-intelligence, performance-optimizer, sre-observability
```

No layer may be skipped. The meta-orchestrator enforces this sequence and resolves any conflicts between agents.

---

## What This Project Is

A **3-stage AI Sales Intelligence Engine** that integrates with an ERP system via 3 REST APIs. Each stage maps to an ERP flow: Lead → Prospect → Opportunity. Data is enriched progressively across stages — never re-fetched if already available.

---

## Architecture: Clean Architecture (Onion Model)

```
src/
├── domain/          # Zero external dependencies — entities, value objects, abstract interfaces (ports)
├── application/     # Use cases, LangGraph orchestrators, agents, pipelines
├── infrastructure/  # Adapters: PostgreSQL, Milvus, Redis, OpenAI, Perplexity, Tavily, Firecrawl
└── presentation/    # FastAPI routes + Pydantic schemas
```

**Dependency rule:** Domain ← Application ← Infrastructure ← Presentation. Inner layers never import from outer layers. All infrastructure adapters implement domain interfaces (ABCs in `domain/interfaces/`).

Swapping a tool (e.g. Perplexity → another search API) = change one file in `infrastructure/tools/`. No other layers touched.

---

## 3-Stage Flow

| Stage | ERP Trigger | API Endpoint | Key Behaviour |
|---|---|---|---|
| Lead | Lead created in ERP | `POST /api/v1/lead/analyze` | Run all 4 agents in parallel, cache result 7 days |
| Prospect | Lead → Prospect conversion | `POST /api/v1/prospect/analyze` | Load Stage 1 data, gap-analyze, selectively re-run only missing categories, parse JD |
| Opportunity | Prospect → Opportunity conversion | `POST /api/v1/opportunity/analyze` | Auto-generate RAG queries from profile, multi-collection Milvus search, rank similar leads |

**Minimum input for Lead:** one of `company_url`, `contact_email`, `linkedin_url`, `company_name`. Domain is always resolved from email if URL is absent.

---

## Agent Orchestration — LangGraph

All 3 stages are LangGraph state graphs with typed `AgentState`. No autonomous loops — every edge is explicit.

**Stage 1 Lead Graph (critical path):**
```
input_resolver → cache_check → [PARALLEL: 4 agents] → rag_pipeline → signal_scoring → persist → response
```

**Stage 2 Prospect Graph:**
```
load_lead_context → gap_analyzer → jd_analyzer → [conditional: only agents for gap categories] → cross_validate → signal_scoring → persist
```

**Stage 3 Opportunity Graph:**
```
load_full_context → query_generator → rag_search → opportunity_matcher → market_insight → persist
```

`AgentState` carries all fields across nodes: raw inputs, resolved domain, all 8 category results, opportunity_score, jd_analysis, similar_leads, gaps list, errors list.

---

## Agents & Model Allocation

| Agent | Categories | Model | Stage |
|---|---|---|---|
| Company Research Agent | 1 (Company Info), 3 (Recent Activity), 6 (Competitive Context) | gpt-4o | Lead, Prospect |
| Prospect Profile Agent | 2 (Prospect Profile), 8 (Personal Interests) | gpt-4o | Lead, Prospect |
| Signal Detection Agent | 4 (Buying Signals & Pain Points) | gpt-4o | Lead, Prospect |
| Decision Hierarchy Agent | 5 (Decision-Making Structure) | gpt-4o | Lead, Prospect |
| JD Analyzer Agent | JD parsing, tech stack, seniority | gpt-4o-mini | Prospect |
| Opportunity Matcher Agent | Similar lead discovery, market expansion | gpt-4o | Opportunity |
| Gap Analyzer, Query Generator, Signal Scoring | Pipeline nodes | gpt-4o-mini | Prospect, Opportunity |

All agents extend `BaseAgent` in `application/agents/base_agent.py` which holds the shared tool router and LLM client.

---

## Tool Router — Deterministic Fallback

```
Perplexity Sonar → confidence ≥ 0.7 → use result
                 → confidence < 0.7 → try Tavily
                                    → confidence ≥ 0.5 → use result
                                    → confidence < 0.5 → try Firecrawl → merge all
```

Confidence = ratio of key business fields populated (industry, employee count, revenue, funding, products, etc.).

---

## Hybrid RAG

Milvus serves two distinct purposes:

1. **Stages 1 & 2** — Category 7 (Engagement History): retrieve internal docs (call transcripts, emails, meeting notes) by company domain.
2. **Stage 3** — Opportunity matching: multi-collection semantic search to find similar leads/prospects.

### Milvus Collections & Chunking

| Collection | Contents | Chunking Strategy |
|---|---|---|
| `lead_profiles` | 8-category intelligence reports | Category-based (1 chunk per category) |
| `prospect_profiles` | Enriched prospect reports + JD analysis | Category-based |
| `jd_embeddings` | Job Description text | Section-based (About / Responsibilities / Requirements / Nice-to-have) |
| `engagement_docs` | Transcripts, emails, meeting notes | Sliding window — 400 tokens, 80 token overlap |
| `company_profiles` | Scraped website content | Heading-based — 600 token cap, 80 token overlap if split |

**Stage 3 search pattern:** metadata pre-filter → vector similarity → top-K ranked results. Never brute-force across all collections.

**Embedding model:** `BAAI/bge-m3` (self-hosted) — 1024 dims, 8192 token limit, multilingual, supports dense + sparse + multi-vector retrieval.

### Milvus Metadata Fields

Each collection stores scalar metadata alongside the vector for pre-filtering and result context.

**`lead_profiles` / `prospect_profiles`** — key fields:
`lead_id`, `prospect_id`, `category`, `domain`, `company_name`, `industry`, `company_size_range`, `region`, `country`, `stage`, `opportunity_score` (int), `confidence` (float), `has_jd` (bool), `jd_domain_area`, `jd_seniority`, `tech_stack_tags` (comma-separated), `data_sources`, `analyzed_at`

**`jd_embeddings`** — key fields:
`prospect_id`, `lead_id`, `domain`, `company_name`, `section`, `seniority`, `domain_area`, `tech_stack_tags`, `urgency` (bool), `created_at`

**`engagement_docs`** — key fields:
`lead_id`, `prospect_id`, `domain`, `company_name`, `doc_type`, `doc_date`, `participants`, `sentiment`, `outcome`, `chunk_index`, `chunk_total`

**`company_profiles`** — key fields:
`domain`, `company_name`, `page_url`, `section_heading`, `industry`, `company_size_range`, `region`, `scraped_at`, `chunk_index`

**Fields used as pre-filters:** `category`, `industry`, `region`, `stage`, `opportunity_score`, `company_size_range`, `tech_stack_tags`, `domain_area`, `seniority`, `domain`, `doc_type`, `sentiment`, `outcome`

**Fields used for context only:** `lead_id`, `prospect_id`, `chunk_index`, `chunk_total`, `participants`, `page_url`

---

## Storage

| Store | Role |
|---|---|
| **PostgreSQL** | Primary storage — full intelligence report JSON (JSONB), job status, lead→prospect→opportunity relational links, 7-day TTL domain cache |
| **Milvus** | Vector search — 5 collections (see above) |
| **Redis** | Hot result cache, Celery task broker |

PostgreSQL stores the full report. Milvus stores only embeddings + metadata. Redis is cache only — not primary storage.

---

## Signal Scoring

Signals are weighted and summed, then normalized to 0–100 as `opportunity_score` in all API responses.

| Signal | Weight |
|---|---|
| Recent funding round | +30 |
| CRM/sales tool job opening | +25 |
| Hiring spree (5+ open roles) | +20 |
| Tech stack matches our offering | +20 |
| Office expansion / acquisition | +15 |
| High JD urgency signals | +15 |
| Outdated tech stack detected | +10 |
| C-suite change in last 6 months | +10 |

Max raw score: 145 → normalized to 100.

---

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI + uvicorn |
| Agent Orchestration | LangGraph |
| LLM (primary) | gpt-4o (OpenAI SDK) |
| LLM (fast/cheap) | gpt-4o-mini (OpenAI SDK) |
| Embeddings | BAAI/bge-m3 (self-hosted) |
| Search | Perplexity Sonar API → Tavily API → Firecrawl v1 |
| Relational DB | PostgreSQL + SQLAlchemy + Alembic |
| Vector DB | Milvus |
| Cache / Queue | Redis + Celery |
| Frontend | React 19 (Vite) + React Query + Tailwind CSS |
| Containers | Docker + docker-compose |

---

## Run Commands

```bash
# Backend (uses pyproject.toml — NOT requirements.txt)
pip install -e ".[dev]"
cp .env.example .env          # fill in API keys
uvicorn presentation.main:app --reload

# Celery Worker (required for async task processing)
celery -A src.infrastructure.queue.celery_app worker --concurrency=2

# Frontend
cd frontend
npm install
npm run dev

# Tests
pytest tests/unit/
pytest tests/integration/

# Single test
pytest tests/unit/application/test_company_research_agent.py

# DB migrations
alembic upgrade head
alembic revision --autogenerate -m "description"

# Full stack (Docker — includes postgres, redis, etcd, minio, milvus, backend, worker, frontend)
docker-compose -f docker/docker-compose.yml up
```

---

## Environment Variables Required

```
# External APIs
OPENAI_API_KEY=
PERPLEXITY_API_KEY=
TAVILY_API_KEY=
FIRECRAWL_API_KEY=

# Databases & Cache
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5433/sales_intel
REDIS_URL=redis://localhost:6379/0
MILVUS_HOST=localhost
MILVUS_PORT=19530

# Embeddings
BGE_M3_HOST=http://localhost:8080     # self-hosted BAAI/bge-m3 endpoint
BGE_M3_EMBEDDING_DIM=1024             # must match Milvus collection schema

# App Config
CACHE_TTL_DAYS=7
LOG_LEVEL=INFO
ENVIRONMENT=development
```

> **Note:** `DATABASE_URL` must use the `postgresql+asyncpg://` async driver prefix. Plain `postgresql://` will not work with SQLAlchemy asyncio mode.

---

## Agents — When to Use Which

All agents live in `.claude/agents/`. Use them for the right task to stay within each agent's scope.

### Orchestration

| Agent | When to Use |
|---|---|
| `meta-orchestrator` | Any multi-agent task, complex feature planning, production readiness review, conflict resolution between agents. Start here for large features. |

---

### Architecture Agents

| Agent | When to Use in This Project |
|---|---|
| `genai-architect` | LangGraph graph design/review, RAG pipeline changes, Milvus schema, embedding model decisions, agent architecture, Hybrid RAG + Multi-Agent pattern reviews |
| `ai-systems-architect` | RAG pipeline internals, retrieval strategy (dense/sparse/hybrid), chunking strategy, embedding model selection, multi-model orchestration (tool router design) |
| `prompt-systems-architect` | Designing system prompts for the 6 agents (Company Research, Prospect Profile, Signal Detection, Decision Hierarchy, JD Analyzer, Opportunity Matcher), instruction hierarchy, structured output formatting, prompt versioning |
| `security-architect` | Threat modeling for ERP API integration, prompt injection defense (external content scraped by Firecrawl goes into RAG — sanitize before ingestion), API auth between ERP and this engine |
| `enterprise-architect` | Cross-service concerns — ERP integration contracts, service boundary decisions |
| `system-architect` | General system design questions not specific to GenAI |

---

### Implementation Agents

| Agent | When to Use in This Project |
|---|---|
| `python-backend-developer` | FastAPI routes, use cases, repository implementations, SQLAlchemy models, Alembic migrations, dependency injection wiring, async service layer |
| `genai-developer` | Implementing RAG pipelines (`application/pipelines/rag_pipeline.py`), LangGraph node implementations, OpenAI SDK calls, Milvus insert/query logic, retry/fallback wiring |
| `data-engineer` | Milvus collection schema, ingestion pipelines for engagement documents, chunking implementation, metadata tagging, embedding pipeline, index strategy for all 5 collections |
| `frontend-developer` | React 19 features (LeadForm, LeadReport, ProspectForm, ProspectReport, OpportunityDashboard, SimilarLeadsList, shared components), React Query hooks, Tailwind styling |
| `devops` | Docker + docker-compose setup (PostgreSQL + Milvus + Redis + backend + frontend), CI/CD pipelines, multi-stage builds, environment config |

---

### Review & Quality Agents

| Agent | When to Use in This Project |
|---|---|
| `api-contract-reviewer` | Any change to the 3 ERP-facing API contracts (`/lead/analyze`, `/prospect/analyze`, `/opportunity/analyze`) — breaking changes require version bump |
| `code-quality-reviewer` | After implementing any layer — checks clean architecture discipline, dependency rule violations, missing abstractions |
| `security-code-reviewer` | After any code that touches external data (Perplexity/Tavily/Firecrawl responses, scraped content before RAG ingestion) |
| `performance-code-reviewer` | After implementing LangGraph parallel nodes, Milvus search queries, PostgreSQL JSONB operations |
| `tester` | After implementation — enforce 80%+ coverage, regression tests for each agent node, golden dataset tests for LLM outputs |

---

### Intelligence & Analysis Agents

| Agent | When to Use in This Project |
|---|---|
| `ai-evaluation-lead` | Before production release of any stage — evaluate retrieval accuracy (RAGAS), hallucination rate in agent outputs, opportunity matching quality in Stage 3 |
| `cost-intelligence` | When evaluating model allocation (gpt-4o vs gpt-4o-mini per node), BAAI/bge-m3 self-hosting cost vs API, Redis caching strategy impact on token costs |
| `performance-optimizer` | Milvus pre-filter index tuning, LangGraph parallel execution bottlenecks, PostgreSQL JSONB query optimization |
| `sre-observability` | LangSmith/Langfuse tracing setup for LangGraph nodes, SLO definition for each API endpoint, alerting on agent failures |
| `product-strategist` | Scope decisions — what's in/out for each implementation phase |
| `ui-ux-designer` | Sales rep dashboard UX — opportunity score display, 8-category report layout, loading states for long-running agent pipelines |

---

### Agent Coordination Pattern for New Features

```
meta-orchestrator
    │
    ├── Architecture: genai-architect + ai-systems-architect + prompt-systems-architect
    │
    ├── Implementation (parallel):
    │       ├── python-backend-developer  (use cases, FastAPI, DB)
    │       ├── genai-developer           (LangGraph nodes, RAG, LLM calls)
    │       └── data-engineer             (Milvus schema, ingestion pipeline)
    │
    └── Review (parallel):
            ├── api-contract-reviewer
            ├── code-quality-reviewer
            ├── security-code-reviewer
            ├── tester
            └── ai-evaluation-lead
```

---

## Key Design Rules

1. **Domain layer has zero imports from infrastructure.** If you find yourself importing SQLAlchemy or OpenAI SDK inside `domain/`, you are breaking the architecture.
2. **Stage 2 never re-runs agents for categories that already have confidence ≥ threshold.** Gap Analyzer in `application/pipelines/gap_analyzer.py` controls this — do not bypass it.
3. **Stage 3 auto-generates its own RAG queries** — the Opportunity Matcher Agent builds queries from the enriched profile. Do not hardcode or accept user-provided queries in the opportunity endpoint.
4. **ERP IDs (`lead_id`, `prospect_id`, `opportunity_id`) are always ERP-provided** — this engine stores and cross-references them but never generates them.
5. **Full report JSON lives in PostgreSQL.** Milvus holds only embeddings + small metadata. Never try to reconstruct a full report from Milvus.
6. **Celery worker is required** for async task dispatch. The FastAPI endpoint returns 202 immediately; actual agent pipeline runs in a Celery task.
7. **Stage 2 requires Stage 1 to be completed.** `load_lead_context` raises 404 if the lead is not in PostgreSQL with `status = 'completed'`.
8. **Stage 3 requires Stage 2.** `load_full_context` raises 404 if the prospect is not completed. It also loads Stage 1 via the `lead_id` FK on the prospect record.
9. **Redis cache invalidation after Stage 2.** When a prospect enriches a lead, the Redis cache for that domain is deleted so the next lead fetch returns fresh data.
10. **Milvus is never used for report reconstruction.** Only PostgreSQL JSONB is the source of truth for full report reads.

---

## AgentState — Full TypedDict Schema

Defined in `application/orchestrators/agent_state.py`. Shared across all 3 LangGraph graphs.

```python
class AgentState(TypedDict):
    # --- Identity ---
    lead_id: str
    domain: str
    cache_hit: bool

    # --- Safe list reducers (operator.add — parallel Send-safe) ---
    errors: Annotated[list[str], operator.add]
    sources_used: Annotated[list[str], operator.add]
    source_citations: Annotated[list, operator.add]
    rag_queries_used: Annotated[list[str], operator.add]

    # --- Raw inputs ---
    raw_inputs: dict  # {company_url, contact_email, linkedin_url, company_name, prospect_name, job_title}

    # --- Optional ERP IDs ---
    prospect_id: str | None
    opportunity_id: str | None
    company_name: str | None

    # --- 8 Intelligence Categories (dicts, populated by agents) ---
    company_info: dict | None         # Category 1
    prospect_profile: dict | None     # Category 2
    recent_activity: dict | None      # Category 3
    buying_signals: dict | None       # Category 4
    decision_hierarchy: dict | None   # Category 5
    competitive_context: dict | None  # Category 6
    engagement_history: dict | None   # Category 7 (RAG)
    personal_interests: dict | None   # Category 8

    # --- Derived & Pipeline Fields ---
    opportunity_score: int | None
    signal_breakdown: dict | None
    overall_confidence: float | None
    jd_analysis: dict | None
    similar_leads: list | None
    market_insights: dict | None

    # --- Control Fields ---
    gaps: list[str] | None            # Categories identified by gap_analyzer
    formatted_response: dict | None   # Final serialized output
```

**Reducer rule:** All `list` fields that are written by parallel Send nodes MUST use `Annotated[list, operator.add]` to avoid last-writer-wins collision. Dict category fields are safe because each agent writes to isolated keys.

---

## Docker Services (docker-compose.yml)

| Service | Image | Port | Purpose |
|---|---|---|---|
| `postgres` | postgres:16-alpine | 5433:5432 | Primary relational store |
| `redis` | redis:7-alpine | 6379:6379 | Cache + Celery broker |
| `etcd` | bitnami/etcd | (internal) | Milvus metadata store |
| `minio` | minio/minio | (internal) | Milvus blob storage |
| `milvus` | milvusdb/milvus:v2.4.15 | 19530, 9091 | Vector database |
| `backend` | Dockerfile.backend | 8000:8000 | FastAPI app |
| `worker` | Dockerfile.backend | — | Celery worker (concurrency=2) |
| `frontend` | Dockerfile.frontend | 80:80 | React 19 SPA (via nginx) |

Startup order: `postgres` + `redis` + `etcd` + `minio` → `milvus` → `backend` → `worker` → `frontend`

---

## Frontend Routes

| Route | Component | Purpose |
|---|---|---|
| `/` | `LeadForm` | Stage 1 input form |
| `/results/lead/:id` | `LeadReport` | Stage 1 results dashboard |
| `/leads` | `LeadsDashboard` | Paginated list of all analyzed leads |
| `/results/prospect/:id` | `ProspectReport` | Stage 2 enriched report + JD analysis |
| `/opportunity/:id` | `OpportunityDashboard` | Stage 3 similar leads + market insights |

---

## Critical Files — Highest Risk

| File | Why Critical |
|---|---|
| `src/application/orchestrators/agent_state.py` | Shared across all 3 LangGraph graphs. Adding/removing a field breaks every node function. |
| `src/domain/interfaces/repositories/knowledge_base.py` | All 5 Milvus collections flow through this one ABC. Wrong signatures cascade into every insert/search. |
| `src/application/pipelines/tool_router.py` | Confidence calculation logic must match the documented spec exactly. Deviations break the fallback chain. |
| `src/infrastructure/db/postgres/repositories/lead_repository.py` | The `_to_domain()` deserializer reconstructs the full nested dataclass tree from flat JSONB. Any field mismatch = runtime errors on every GET. |
| `src/presentation/dependencies.py` | Composition root. Every use case, repo, service, and agent is wired here. Wrong injection = silent failures. |
| `src/application/orchestrators/lead_orchestrator.py` | Template for the parallel fan-out pattern used in all 3 stages. |

---

## End-to-End Flow Reference

For the complete request lifecycle (HTTP → use case → LangGraph → agents → tools → storage → response), see **`FLOW.md`** in the project root.
