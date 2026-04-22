# Sales Intelligence Engine — Implementation Plan

> This is a greenfield build. Every file listed below is CREATE unless marked MODIFY.
> Implementation order matters — each phase's deliverable must be working before the next starts.

---

## Root Structure

```
D:\analyzer_ai\
├── src/                    ← all backend Python (clean architecture)
├── frontend/               ← React 19 Vite app
├── tests/
│   ├── unit/
│   └── integration/
├── docker/
├── .env.example
├── pyproject.toml
└── alembic.ini
```

---

## Phase 0 — Foundation
**Goal:** Clean architecture skeleton compiles. FastAPI starts. `/health` returns 200. No business logic yet.

### Config Files

| File | What goes in it |
|---|---|
| `pyproject.toml` | All dependencies pinned: `fastapi>=0.115`, `uvicorn[standard]>=0.30`, `langgraph>=0.2`, `langchain-openai>=0.2`, `openai>=1.50`, `sqlalchemy[asyncio]>=2.0`, `asyncpg>=0.30`, `alembic>=1.13`, `pymilvus>=2.4`, `redis[hiredis]>=5.0`, `celery[redis]>=5.4`, `pydantic-settings>=2.0`, `httpx>=0.27`, `tiktoken>=0.7`, `pytest>=8.0`, `pytest-asyncio>=0.23` |
| `.env.example` | `OPENAI_API_KEY`, `PERPLEXITY_API_KEY`, `TAVILY_API_KEY`, `FIRECRAWL_API_KEY`, `DATABASE_URL`, `REDIS_URL`, `MILVUS_HOST`, `MILVUS_PORT=19530`, `BGE_M3_HOST`, `BGE_M3_EMBEDDING_DIM=1024`, `CACHE_TTL_DAYS=7`, `LOG_LEVEL`, `ENVIRONMENT` |
| `alembic.ini` | `script_location = src/infrastructure/db/migrations`, `sqlalchemy.url` reads from env |

---

### Domain Layer — Entities
> Zero external imports in this entire section. Only Python stdlib.

| File | Contents |
|---|---|
| `src/domain/entities/lead.py` | `Lead` frozen dataclass: `lead_id`, `domain`, `company_url`, `contact_email`, `linkedin_url`, `company_name`, `prospect_name`, `job_title`, `status: LeadStatus`, `created_at`, `updated_at`. + `LeadStatus` enum: `PENDING \| PROCESSING \| COMPLETED \| FAILED` |
| `src/domain/entities/prospect.py` | `Prospect` frozen dataclass: `prospect_id`, `lead_id`, `contact_name`, `contact_phone`, `contact_linkedin`, `job_description`, `status: ProspectStatus`, `created_at`, `updated_at` |
| `src/domain/entities/opportunity.py` | `Opportunity` frozen dataclass: `opportunity_id`, `prospect_id`, `lead_id`, `region_scope: list[str]`, `status: OpportunityStatus`, `created_at`, `updated_at` |
| `src/domain/entities/intelligence_report.py` | `IntelligenceReport` frozen dataclass holding all 8 category VOs (all `\| None`): `report_id`, `lead_id`, `prospect_id`, `opportunity_id`, `company_info`, `prospect_profile`, `recent_activity`, `buying_signals`, `decision_hierarchy`, `competitive_context`, `engagement_history`, `personal_interests`, `opportunity_score: SignalScore \| None`, `jd_analysis`, `metadata: ReportMetadata`. + `ReportMetadata` nested dataclass: `sources_used`, `confidence`, `resolved_domain`, `cached`, `analyzed_at` |
| `src/domain/entities/jd_analysis.py` | `JDAnalysis` frozen dataclass: `required_skills: list[str]`, `seniority`, `domain_area`, `tech_stack: list[str]`, `urgency_signals: list[str]`, `has_urgency: bool`, `raw_text` |

---

### Domain Layer — Value Objects
> One file per intelligence category. All frozen dataclasses with `__post_init__` validation.

| File | Fields |
|---|---|
| `src/domain/value_objects/company_info.py` | `name`, `domain`, `industry`, `employee_count_range`, `estimated_revenue`, `funding_stage`, `total_funding`, `headquarters`, `founded_year`, `products_services: list[str]`, `tech_stack: list[str]`, `confidence: float` |
| `src/domain/value_objects/prospect_profile.py` | `full_name`, `current_title`, `seniority_level`, `department`, `years_at_company`, `career_summary`, `linkedin_url`, `education: list[str]`, `confidence: float` |
| `src/domain/value_objects/recent_activity.py` | `recent_hires: list[str]`, `product_launches: list[str]`, `expansions: list[str]`, `press_mentions: list[str]`, `job_openings_count: int`, `last_funding_date: str \| None`, `confidence: float` |
| `src/domain/value_objects/buying_signal.py` | `has_recent_funding: bool`, `funding_amount: str \| None`, `has_hiring_spree: bool`, `open_roles_count: int`, `has_crm_job_opening: bool`, `has_expansion: bool`, `pain_points: list[str]`, `urgency_level: str`, `confidence: float` |
| `src/domain/value_objects/decision_hierarchy.py` | `ceo`, `cto`, `cfo`, `vp_engineering` (all `str \| None`), `budget_owners: list[str]`, `decision_process: str`, `committee_buying: bool`, `c_suite_change_recent: bool`, `confidence: float` |
| `src/domain/value_objects/competitive_context.py` | `main_competitors: list[str]`, `market_position`, `industry_trends: list[str]`, `differentiation: list[str]`, `market_size_estimate`, `confidence: float` |
| `src/domain/value_objects/engagement_history.py` | `past_interactions: list[dict]`, `last_contact_date: str \| None`, `interaction_count: int`, `overall_sentiment`, `key_themes: list[str]`, `retrieved_doc_count: int`, `confidence: float` |
| `src/domain/value_objects/personal_interests.py` | `speaking_topics: list[str]`, `publications: list[str]`, `community_involvement: list[str]`, `social_causes: list[str]`, `hobbies_inferred: list[str]`, `confidence: float` |
| `src/domain/value_objects/signal_score.py` | `raw_score: int`, `normalized_score: int` (0–100), `breakdown: dict[str, int]`, `MAX_RAW: ClassVar[int] = 145`. Class method `compute(buying_signals, jd_analysis, decision_hierarchy, recent_activity) -> SignalScore` — pure math, no external deps. Weights: funding=+30, crm_job=+25, hiring_spree=+20, tech_match=+20, expansion=+15, jd_urgency=+15, outdated_tech=+10, csuite_change=+10 |

---

### Domain Layer — Interfaces (Ports)
> All ABCs. No infrastructure imports anywhere in this section.

| File | Interface |
|---|---|
| `src/domain/interfaces/repositories/lead_repository.py` | `ILeadRepository`: `save(lead, report)`, `get_by_lead_id(lead_id) -> IntelligenceReport \| None`, `get_by_domain(domain) -> IntelligenceReport \| None`, `update_status(lead_id, status)` |
| `src/domain/interfaces/repositories/prospect_repository.py` | `IProspectRepository`: `save(prospect, report)`, `get_by_prospect_id(prospect_id)`, `get_by_lead_id(lead_id)`, `upsert_report(prospect_id, updated_report)` |
| `src/domain/interfaces/repositories/opportunity_repository.py` | `IOpportunityRepository`: `save(opportunity, report)`, `get_by_opportunity_id(opportunity_id)` |
| `src/domain/interfaces/repositories/knowledge_base.py` | `IKnowledgeBase`: 10 methods — 5 `insert_*` (one per Milvus collection) + 5 `search_*` (one per collection). Each insert takes text + metadata dict. Each search takes `query_embedding: list[float]`, `filters: dict`, `top_k: int`. |
| `src/domain/interfaces/services/search_service.py` | `ISearchService`: `search(query) -> SearchResult`. Props: `confidence_threshold: float`, `name: str`. + `SearchResult` dataclass: `content`, `source_url`, `confidence`, `metadata` |
| `src/domain/interfaces/services/scraping_service.py` | `IScrapingService`: `scrape(url) -> ScrapeResult`. + `ScrapeResult`: `markdown_content`, `page_url`, `scraped_at` |
| `src/domain/interfaces/services/llm_service.py` | `ILLMService`: `complete(system_prompt, user_prompt, response_schema: type, model="gpt-4o", temperature=0.0) -> BaseModel` |
| `src/domain/interfaces/services/embedding_service.py` | `IEmbeddingService`: `embed(text) -> list[float]`, `embed_batch(texts) -> list[list[float]]`. Prop: `dimension: int` (returns 1024) |

---

### Infrastructure Layer — PostgreSQL

| File | Contents |
|---|---|
| `src/infrastructure/db/postgres/connection.py` | `create_async_engine` + `async_sessionmaker`. `get_async_session()` async context manager. Pool: size=10, max_overflow=20 |
| `src/infrastructure/db/postgres/models/lead_model.py` | `LeadModel` SQLAlchemy ORM. Table: `leads`. Columns: `id` (UUID PK), `lead_id` (String, unique, indexed), `domain` (String, indexed), `status`, `raw_inputs` (JSONB), `report` (JSONB — full `IntelligenceReport`), `sources_used` (ARRAY), `confidence` (Float), `analyzed_at`, `created_at`, `updated_at`, `cache_expires_at` (DateTime — TTL for domain cache check) |
| `src/infrastructure/db/postgres/models/prospect_model.py` | `ProspectModel`. Table: `prospects`. Columns: `id`, `prospect_id` (unique, indexed), `lead_id` (FK to leads.lead_id, indexed), `status`, `raw_inputs` (JSONB), `report` (JSONB), `jd_analysis` (JSONB), `enriched_categories` (ARRAY), `gaps_filled` (Integer), `cross_validated` (Boolean), `confidence`, `analyzed_at`, `created_at`, `updated_at` |
| `src/infrastructure/db/postgres/models/opportunity_model.py` | `OpportunityModel`. Table: `opportunities`. Columns: `id`, `opportunity_id` (unique, indexed), `prospect_id` (FK), `lead_id`, `region_scope` (ARRAY), `report` (JSONB), `similar_leads` (JSONB), `rag_queries_used` (ARRAY), `market_insights` (JSONB), `status`, `analyzed_at`, `created_at`, `updated_at` |
| `src/infrastructure/db/postgres/repositories/lead_repository.py` | Implements `ILeadRepository`. Key pattern: `save()` uses `dataclasses.asdict()` to serialize `IntelligenceReport` into JSONB. `get_by_lead_id()` calls `_to_domain(row)` to reconstruct full entity tree from JSONB. `get_by_domain()` checks `cache_expires_at > now()` — this is Stage 1's TTL cache check |
| `src/infrastructure/db/postgres/repositories/prospect_repository.py` | Implements `IProspectRepository`. `upsert_report()` uses SQLAlchemy `merge` on `prospect_id` |
| `src/infrastructure/db/postgres/repositories/opportunity_repository.py` | Implements `IOpportunityRepository`. Simple save + get |
| `src/infrastructure/db/migrations/env.py` | Alembic env.py. Imports `Base` from postgres models. Async engine setup via `run_async_migrations()` |

---

### Infrastructure Layer — Milvus

| File | Contents |
|---|---|
| `src/infrastructure/vector_db/milvus/client.py` | Singleton `MilvusClient`. `connect()` / `disconnect()` called at FastAPI lifespan. Reconnection logic |
| `src/infrastructure/vector_db/milvus/collections/lead_profiles.py` | `LEAD_PROFILES_SCHEMA`: vector field `embedding` (FLOAT_VECTOR, dim=1024) + all metadata scalar fields from Architecture Plan §8. `create_collection()` + `create_indexes()` — HNSW index on `embedding`, scalar indexes on all pre-filter fields (`category`, `industry`, `region`, `stage`, `opportunity_score`, `tech_stack_tags`, etc.) |
| `src/infrastructure/vector_db/milvus/collections/prospect_profiles.py` | Same schema as `lead_profiles.py` — reuse schema builder with different collection name |
| `src/infrastructure/vector_db/milvus/collections/jd_embeddings.py` | Vector (dim=1024) + scalar fields: `prospect_id`, `lead_id`, `domain`, `company_name`, `section`, `seniority`, `domain_area`, `tech_stack_tags`, `urgency` (BOOL), `created_at`. Indexes on `section`, `seniority`, `domain_area`, `domain` |
| `src/infrastructure/vector_db/milvus/collections/engagement_docs.py` | Vector (dim=1024) + scalar fields: `lead_id`, `prospect_id`, `domain`, `company_name`, `doc_type`, `doc_date`, `participants`, `sentiment`, `outcome`, `chunk_index` (INT64), `chunk_total` (INT64). Indexes on `domain`, `doc_type`, `sentiment`, `outcome` |
| `src/infrastructure/vector_db/milvus/collections/company_profiles.py` | Vector (dim=1024) + scalar fields: `domain`, `company_name`, `page_url`, `section_heading`, `industry`, `company_size_range`, `region`, `scraped_at`, `chunk_index` (INT64). Indexes on `domain`, `industry`, `region` |
| `src/infrastructure/vector_db/milvus/knowledge_base_repo.py` | Implements `IKnowledgeBase`. Each `search_*` method: (1) builds Milvus `expr` string from `filters` dict, (2) calls `collection.search(data=[query_embedding], anns_field="embedding", param={"metric_type": "IP", "params": {"ef": 200}}, limit=top_k, expr=expr, output_fields=[...])`, (3) returns list of dicts |

---

### Infrastructure Layer — External Services

| File | Contents |
|---|---|
| `src/infrastructure/cache/redis_cache.py` | Wraps `redis.asyncio.Redis`. Methods: `get(key) -> dict \| None`, `set(key, value, ttl_seconds)`, `delete(key)`. Key pattern: `lead:{domain}`. Default TTL from `settings.CACHE_TTL_DAYS * 86400` |
| `src/infrastructure/tools/perplexity.py` | Implements `ISearchService`. `httpx.AsyncClient` POST to Perplexity API (`llama-3.1-sonar-large-128k-online`). Confidence = ratio of business signal fields found in response. `confidence_threshold=0.7`, `name="perplexity"` |
| `src/infrastructure/tools/tavily.py` | Implements `ISearchService`. `httpx.AsyncClient` POST to Tavily `/search`. `confidence_threshold=0.5`, `name="tavily"` |
| `src/infrastructure/tools/firecrawl.py` | Implements `IScrapingService`. `httpx.AsyncClient` POST to Firecrawl v1 `/scrape`. Returns cleaned markdown. Strips scripts/nav boilerplate |
| `src/infrastructure/llm/openai_client.py` | Implements `ILLMService`. Uses `openai.AsyncOpenAI`. `complete()` calls `client.beta.chat.completions.parse()` for Pydantic structured output. Exponential backoff retry (max 3, 2^n delay) on rate limits. Logs: prompt tokens, completion tokens, model, latency |
| `src/infrastructure/embeddings/bge_m3_client.py` | Implements `IEmbeddingService`. `httpx.AsyncClient` POST to `settings.BGE_M3_HOST/embed`. `embed_batch()` sends list in one request. `dimension` = 1024 |

---

### Presentation Layer — Foundation

| File | Contents |
|---|---|
| `src/presentation/config.py` | `pydantic_settings.BaseSettings` subclass `Settings`. Reads all env vars. Singleton via `@lru_cache` |
| `src/presentation/dependencies.py` | DI wiring — FastAPI `Depends()` functions that instantiate all infrastructure adapters and inject them. Functions: `get_settings`, `get_db_session`, `get_lead_repository`, `get_prospect_repository`, `get_opportunity_repository`, `get_knowledge_base`, `get_search_services`, `get_scraping_service`, `get_llm_service`, `get_embedding_service`, `get_redis_cache` |
| `src/presentation/main.py` | FastAPI app + lifespan. Startup: connect Milvus, create collections if not exist, init Redis, run Alembic `upgrade head` in dev. Shutdown: disconnect. Mounts `api/v1/router`. CORS middleware. Structured logging middleware with correlation ID. `GET /health` → `{"status": "ok"}` |
| `src/presentation/api/v1/router.py` | Mounts `lead_router` (`/lead`), `prospect_router` (`/prospect`), `opportunity_router` (`/opportunity`) |
| `src/presentation/api/v1/lead.py` | **STUB** — `POST /analyze` and `GET /{report_id}` routes wired, DI injected, returns `{"status": "not_implemented"}` until Phase 1 |
| `src/presentation/api/v1/prospect.py` | **STUB** — same pattern |
| `src/presentation/api/v1/opportunity.py` | **STUB** — same pattern |

**Phase 0 Deliverable:** `uvicorn presentation.main:app --reload` (from `src/`) starts cleanly. `/health` returns 200.

---

## Phase 1 — Lead Stage Complete
**Goal:** `POST /api/v1/lead/analyze` and `GET /api/v1/lead/{report_id}` fully functional end-to-end.

### Agents

| File | Contents |
|---|---|
| `src/application/agents/base_agent.py` | `BaseAgent` ABC. Constructor: `ILLMService`, `tool_router: ToolRouter`, `model: str`. Provides `_run_llm(system_prompt, user_prompt, response_schema, model_override)`. Abstract `run(state: AgentState) -> dict`. Agents receive state, return partial state dict, never store state |
| `src/application/agents/company_research_agent.py` | Extends `BaseAgent`. Model: `gpt-4o`. Builds 3 queries (company info, recent news, competitors). `asyncio.gather` for parallel tool_router calls. Sends assembled context to LLM with `COMPANY_RESEARCH_SYSTEM_PROMPT v1.0`. Maps LLM output → `CompanyInfo` + `RecentActivity` + `CompetitiveContext`. Returns `{"company_info": ..., "recent_activity": ..., "competitive_context": ..., "sources_used": [...]}` |
| `src/application/agents/prospect_profile_agent.py` | Extends `BaseAgent`. Model: `gpt-4o`. Queries: prospect name + company, LinkedIn if available. Returns `{"prospect_profile": ..., "personal_interests": ...}` |
| `src/application/agents/signal_detection_agent.py` | Extends `BaseAgent`. Model: `gpt-4o`. Query: hiring/funding/expansion signals. Returns `{"buying_signals": ...}` |
| `src/application/agents/decision_hierarchy_agent.py` | Extends `BaseAgent`. Model: `gpt-4o`. Query: leadership team, org structure. Returns `{"decision_hierarchy": ...}` |

### Pipelines

| File | Contents |
|---|---|
| `src/application/pipelines/tool_router.py` | `ToolRouter`. Constructor: `list[ISearchService]` + `IScrapingService`. `fetch(query, url=None) -> ToolResult`: tries each search service in order by confidence threshold, falls back to scraping if URL provided, merges if all fail threshold. `ToolResult`: `content`, `sources_used`, `confidence`, `merged` |
| `src/application/pipelines/signal_scoring_engine.py` | `SignalScoringEngine`. `compute(state: AgentState) -> SignalScore`. Extracts category fields from state, delegates to `SignalScore.compute()` domain method. Uses `gpt-4o-mini` only for ambiguous "outdated tech stack" detection |
| `src/application/pipelines/gap_analyzer.py` | `GapAnalyzer`. `analyze(report: IntelligenceReport, threshold=0.5) -> list[str]`. Iterates 8 categories, returns names where `confidence < threshold` or field is `None`. Used in Phase 2 only but defined now |
| `src/application/pipelines/rag_pipeline.py` | `RAGPipeline`. Constructor: `IKnowledgeBase`, `IEmbeddingService`, `ILLMService`. Methods: `embed_and_store_lead(lead_id, report, domain)` — serializes each of 8 category VOs to text, embeds, inserts into `lead_profiles` with full metadata. `embed_and_store_company_profile(domain, scraped_markdown)` — heading-based chunking (split on `## `/`### `, cap 600 tokens with 80-token overlap via tiktoken), embed, insert into `company_profiles`. `retrieve_engagement_history(domain, top_k=5) -> EngagementHistory` — embed query, search `engagement_docs`, summarize via LLM |

### Lead Orchestrator (LangGraph)

| File | Contents |
|---|---|
| `src/application/orchestrators/agent_state.py` | `AgentState(TypedDict)` — shared across all 3 graphs. All fields listed in ARCHITECTURE_PLAN.md §5. `NotRequired` for all optional fields (category results, derived fields). Required: `lead_id`, `cache_hit`, `errors`, `sources_used` |
| `src/application/orchestrators/lead_orchestrator.py` | `StateGraph(AgentState)` with nodes: `input_resolver_node` (domain from URL/email, validation), `cache_check_node` (Redis first, then PostgreSQL TTL check), 4 parallel agent nodes (company_research, prospect_profile, signal_detection, decision_hierarchy), `rag_pipeline_node` (engagement history), `signal_scoring_node`, `persist_node` (PostgreSQL + Milvus), `format_response_node`. Edges: START → resolver → cache_check → conditional (HIT → format, MISS → fan-out 4 parallel) → fan-in → rag → scoring → persist → format → END |

### Use Cases

| File | Contents |
|---|---|
| `src/application/use_cases/lead/analyze_lead.py` | `AnalyzeLeadUseCase`. `execute(request) -> IntelligenceReport`: builds initial `AgentState`, calls `lead_orchestrator.ainvoke(state)`, extracts + returns `IntelligenceReport` |
| `src/application/use_cases/lead/get_lead_report.py` | `GetLeadReportUseCase`. `execute(report_id) -> IntelligenceReport \| None`: calls `lead_repository.get_by_lead_id(report_id)` |

### Presentation — Lead API (replace Phase 0 stubs)

| File | Contents |
|---|---|
| `src/presentation/api/v1/schemas/lead_schemas.py` | `AnalyzeLeadRequest` (with validator: at least one identifier required). One Pydantic response model per category. `LeadAnalysisResponse`: full 8-category + `report_id`, `lead_id`, `status`, `opportunity_score`, `metadata: ResponseMetadata`. `ResponseMetadata`: `sources_used`, `confidence`, `resolved_domain`, `cached`, `analyzed_at` |
| `src/presentation/api/v1/lead.py` | **MODIFY** — replace stub. `POST /analyze` → `AnalyzeLeadUseCase`. `GET /{report_id}` → `GetLeadReportUseCase`. Private `_map_report_to_response(report) -> LeadAnalysisResponse` mapper — keeps domain objects clean from Pydantic |
| `src/presentation/dependencies.py` | **MODIFY** — add `get_analyze_lead_use_case` and `get_lead_report_use_case` dependency functions that wire all deps together |

### DB Migration

| File | Contents |
|---|---|
| `src/infrastructure/db/migrations/versions/001_initial_schema.py` | Generated via `alembic revision --autogenerate -m "initial_schema"`. Creates `leads`, `prospects`, `opportunities` tables. Includes DOWN migration |

**Phase 1 Deliverable:** POST `{"lead_id": "001", "company_name": "Stripe"}` → all 4 agents run in parallel → 8-category JSON response with `opportunity_score`.

---

## Phase 2 — Prospect Stage
**Goal:** `POST /api/v1/prospect/analyze` fully functional.

### New Agent

| File | Contents |
|---|---|
| `src/application/agents/jd_analyzer_agent.py` | Extends `BaseAgent`. Model: `gpt-4o-mini`. Does NOT call tool router — pure LLM extraction from JD text in state. `JD_ANALYZER_SYSTEM_PROMPT v1.0` extracts required skills, seniority, domain area, tech stack, urgency signals. Returns `{"jd_analysis": JDAnalysis(...)}` |

### Prospect Orchestrator (LangGraph)

| File | Contents |
|---|---|
| `src/application/orchestrators/prospect_orchestrator.py` | `StateGraph(AgentState)`. Nodes: `load_lead_context_node` (fetches Stage 1 report from PostgreSQL via `prospect_repository.get_by_lead_id`, hydrates full state), `gap_analyzer_node` (calls `gap_analyzer.analyze()`, returns `{"gaps": [...]}`), `jd_analyzer_node` (runs only if JD in inputs, gpt-4o-mini), conditional edges from gap_analyzer (routing function `_route_gaps(state) -> list[str]` returns node names to run — only for gap categories), `cross_validate_node` (merges new + existing data, gpt-4o-mini for conflict resolution), `signal_scoring_node` (recompute score), `persist_node` (upsert PostgreSQL + insert `prospect_profiles` + `jd_embeddings` into Milvus) |

### RAG Pipeline — additions

| File | Contents |
|---|---|
| `src/application/pipelines/rag_pipeline.py` | **MODIFY** — add: `embed_and_store_prospect(prospect_id, lead_id, report, jd_analysis)` — stores 8 category chunks into `prospect_profiles`. `embed_and_store_jd(prospect_id, lead_id, domain, jd_text)` — section-based JD chunking (split on section headers regex, single chunk if <500 tokens), embed, insert into `jd_embeddings` with metadata |

### Use Cases & API

| File | Contents |
|---|---|
| `src/application/use_cases/prospect/analyze_prospect.py` | `AnalyzeProspectUseCase`. Validates `lead_id` exists, invokes prospect orchestrator, returns updated `IntelligenceReport` |
| `src/application/use_cases/prospect/get_prospect_report.py` | `GetProspectReportUseCase`. Calls `prospect_repository.get_by_prospect_id(prospect_id)` |
| `src/presentation/api/v1/schemas/prospect_schemas.py` | `AdditionalContact`, `AnalyzeProspectRequest` (`lead_id` required, `prospect_id` required, + optional fields), `JDAnalysisResponse`, `ProspectAnalysisResponse` (all 8 categories + `jd_analysis`, `enriched_categories`, `newly_resolved`, `gaps_filled`, `cross_validated`, `opportunity_score`, `metadata`) |
| `src/presentation/api/v1/prospect.py` | **MODIFY** — replace stub. `POST /analyze` → `AnalyzeProspectUseCase`. `GET /{report_id}` → `GetProspectReportUseCase` |

**Phase 2 Deliverable:** POST with `lead_id` + `job_description` → loads Stage 1, identifies gaps, runs only needed agents, parses JD, re-scores → enriched report with `jd_analysis` and `enriched_categories`.

---

## Phase 3 — Opportunity Stage
**Goal:** `POST /api/v1/opportunity/analyze` fully functional.

### New Agent & Pipeline

| File | Contents |
|---|---|
| `src/application/agents/opportunity_matcher_agent.py` | Extends `BaseAgent`. Model: `gpt-4o`. Takes `state["rag_queries_used"]` + `state["similar_leads"]` (raw Milvus results). Builds scoring prompt: current profile summary + similar lead metadata + similarity scores. `OPPORTUNITY_MATCHER_SYSTEM_PROMPT v1.0`. Returns ranked `{"similar_leads": [{lead_id, company, match_score, match_reasons, status, region}]}` |
| `src/application/pipelines/query_generator.py` | `QueryGenerator`. Model: `gpt-4o-mini`. `generate(state) -> list[str]`. Builds compact profile summary from state (industry, size, region, tech_stack_tags, jd domain_area, seniority). `QUERY_GENERATOR_SYSTEM_PROMPT v1.0`: generates 4–6 diverse semantic search queries targeting similar leads. Returns query string list |

### Opportunity Orchestrator (LangGraph)

| File | Contents |
|---|---|
| `src/application/orchestrators/opportunity_orchestrator.py` | `StateGraph(AgentState)`. Nodes: `load_full_context_node` (loads both lead + prospect reports from PostgreSQL, merges into state), `query_generator_node` (calls `query_generator.generate(state)`, returns `{"rag_queries_used": [...]}`), `rag_search_node` (for each query: embed → build metadata pre-filter from state context → search all 4 relevant Milvus collections → deduplicate by `lead_id`, returns `{"similar_leads": [raw_results]}`), `opportunity_matcher_node` (calls `opportunity_matcher_agent.run(state)`, returns ranked leads), `market_insight_node` (gpt-4o, generates market patterns + outreach strategy, returns `{"market_insights": {...}}`), `persist_node` (saves `OpportunityModel` to PostgreSQL) |

### Use Cases & API

| File | Contents |
|---|---|
| `src/application/use_cases/opportunity/analyze_opportunity.py` | `AnalyzeOpportunityUseCase`. Validates `prospect_id` exists, invokes opportunity orchestrator, returns report |
| `src/application/use_cases/opportunity/get_opportunity_report.py` | `GetOpportunityReportUseCase`. Calls `opportunity_repository.get_by_opportunity_id(opportunity_id)` |
| `src/presentation/api/v1/schemas/opportunity_schemas.py` | `AnalyzeOpportunityRequest` (`prospect_id` required, `opportunity_id` required, `region_scope: list[str] \| None`). `SimilarLeadItem`, `MarketInsightsResponse`, `OpportunityAnalysisResponse` (full summary + `similar_leads`, `similar_prospects`, `rag_queries_used`, `market_insights`, `metadata`) |
| `src/presentation/api/v1/opportunity.py` | **MODIFY** — replace stub. `POST /analyze` → `AnalyzeOpportunityUseCase`. `GET /{report_id}` → `GetOpportunityReportUseCase` |

**Phase 3 Deliverable:** POST with `prospect_id` → auto-generates RAG queries → searches Milvus across 4 collections → ranks similar leads → returns market insights + outreach strategy.

---

## Phase 4 — Frontend
**Goal:** Sales rep UI for all 3 stages. React 19 + Vite + React Query + Tailwind.

| File | Contents |
|---|---|
| `frontend/src/app/routes.jsx` | React Router routes: `/` (LeadForm), `/results/lead/:id` (LeadReport), `/results/prospect/:id` (ProspectReport), `/opportunity/:id` (OpportunityDashboard), `/history` (Phase 5) |
| `frontend/src/shared/hooks/useAnalysis.js` | React Query hooks: `useAnalyzeLead(payload)`, `useAnalyzeProspect(payload)`, `useAnalyzeOpportunity(payload)`, `useGetReport(type, id)`. All use `useMutation` for POST, `useQuery` for GET |
| `frontend/src/shared/components/IntelligenceCard.jsx` | Reusable accordion/tab card for one intelligence category. Props: `title`, `data`, `confidence`, `loading` |
| `frontend/src/shared/components/ScoreBadge.jsx` | Color-coded `opportunity_score` badge. Red <40, Yellow 40–70, Green >70 |
| `frontend/src/shared/components/LoadingPipeline.jsx` | Animated pipeline visualization showing which agents are running (streams status via polling or SSE) |
| `frontend/src/features/lead/LeadForm.jsx` | Form: `company_url`, `contact_email`, `linkedin_url`, `company_name`, `prospect_name`, `job_title`. Submits to `POST /api/v1/lead/analyze`. Redirects to `/results/lead/:report_id` |
| `frontend/src/features/lead/LeadReport.jsx` | Loads report by ID. Header: company name + ScoreBadge. 8 IntelligenceCards (tabs or accordion). Metadata footer (sources, confidence, cached) |
| `frontend/src/features/prospect/ProspectForm.jsx` | Form for prospect conversion: `lead_id` (pre-filled from ERP), `prospect_id`, `additional_contact`, `job_description` textarea, optional new URLs |
| `frontend/src/features/prospect/ProspectReport.jsx` | Same as LeadReport + JD Analysis section + `enriched_categories` tags + `gaps_filled` indicator |
| `frontend/src/features/opportunity/OpportunityDashboard.jsx` | Header: opportunity summary + score. `rag_queries_used` list. Market insights panel. Delegates similar leads list to `SimilarLeadsList` |
| `frontend/src/features/opportunity/SimilarLeadsList.jsx` | Ranked list of similar leads: company name, region, `match_score` bar, `match_reasons` tags, link to existing lead report |

---

## Phase 5 — Hardening

| File | Contents |
|---|---|
| `docker/Dockerfile.backend` | Multi-stage: base (python:3.12-slim), deps stage (install from pyproject.toml), runtime stage. No secrets. Non-root user |
| `docker/Dockerfile.frontend` | Multi-stage: node:20-alpine build stage, nginx:alpine runtime stage |
| `docker/docker-compose.yml` | Services: `postgres` (postgres:16), `milvus` (milvusdb/milvus:v2.4), `redis` (redis:7-alpine), `bge-m3` (self-hosted embedding service), `backend`, `frontend`. Health checks on all services. `backend` depends_on all infra services healthy |
| `src/infrastructure/queue/celery_app.py` | Celery app configured with Redis broker. Used for long-running background enrichment jobs in Phase 5+ |
| `tests/unit/domain/test_signal_score.py` | Unit tests for `SignalScore.compute()` — all signal combinations, normalization, edge cases |
| `tests/unit/application/test_tool_router.py` | Unit tests for `ToolRouter.fetch()` — mock ISearchService, test fallback chain, confidence thresholds |
| `tests/unit/application/test_gap_analyzer.py` | Unit tests for `GapAnalyzer.analyze()` — reports with various confidence combinations |
| `tests/integration/test_lead_api.py` | Integration tests for `POST /api/v1/lead/analyze` and `GET /api/v1/lead/{id}` — real PostgreSQL, mocked external tools |
| `tests/integration/test_prospect_api.py` | Integration tests for prospect stage — seeds a lead record first, then tests enrichment |
| `tests/integration/test_opportunity_api.py` | Integration tests for opportunity stage — seeds lead + prospect, tests RAG search (mocked Milvus) |
| `src/infrastructure/db/migrations/versions/002_add_indexes.py` | Alembic migration adding composite indexes: `(domain, cache_expires_at)` on leads, `(lead_id)` on prospects, `(prospect_id)` on opportunities |

---

## Critical Files (Highest Risk — Get Right First)

| File | Why Critical |
|---|---|
| `src/domain/interfaces/repositories/knowledge_base.py` | All 5 Milvus collections flow through this one interface. Wrong method signatures cascade into every insert and search across all 3 stages |
| `src/application/orchestrators/agent_state.py` | Shared across all 3 LangGraph graphs. Adding/removing a field breaks every node function in the system |
| `src/application/orchestrators/lead_orchestrator.py` | Template for Stage 2 and 3. The parallel fan-out pattern, cache-check conditional, and persist node are replicated in prospect and opportunity orchestrators |
| `src/infrastructure/db/postgres/repositories/lead_repository.py` | `_to_domain()` deserializer must reconstruct the full nested dataclass tree from flat JSONB. Any field mismatch = runtime errors on every GET endpoint |
| `src/presentation/dependencies.py` | Composition root. Every use case, repo, service, and agent is wired here. Wrong injection = silent failures |
