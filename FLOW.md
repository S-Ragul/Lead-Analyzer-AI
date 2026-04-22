# Backend End-to-End Flow

> This document traces the complete request lifecycle for all 3 stages — from HTTP request to persisted response.
> Read alongside `CLAUDE.md` for architecture rules and `ARCHITECTURE_PLAN.md` for schema details.

---

## Table of Contents

1. [System Bootstrap (Startup)](#1-system-bootstrap-startup)
2. [Dependency Injection Wiring](#2-dependency-injection-wiring)
3. [Stage 1 — Lead Analysis (Full Intelligence)](#3-stage-1--lead-analysis-full-intelligence)
4. [Stage 2 — Prospect Analysis (Selective Enrichment)](#4-stage-2--prospect-analysis-selective-enrichment)
5. [Stage 3 — Opportunity Analysis (Similarity Search)](#5-stage-3--opportunity-analysis-similarity-search)
6. [Shared Subsystems](#6-shared-subsystems)
   - [Tool Router (Confidence-Driven Fallback)](#61-tool-router-confidence-driven-fallback)
   - [Signal Scoring Engine](#62-signal-scoring-engine)
   - [RAG Pipeline](#63-rag-pipeline)
   - [Cache Layer](#64-cache-layer)
7. [Data Flow Map — What Lives Where](#7-data-flow-map--what-lives-where)
8. [Error Handling Contract](#8-error-handling-contract)

---

## 1. System Bootstrap (Startup)

When `uvicorn presentation.main:app` starts, the `lifespan` context manager runs:

```
uvicorn starts
  ↓
presentation/main.py → lifespan()
  ├── SQLAlchemy async engine created  (asyncpg driver → PostgreSQL)
  ├── Alembic migrations checked       (alembic upgrade head)
  ├── Milvus client connects           (infrastructure/vector_db/milvus/client.py)
  ├── All 5 Milvus collections ensured (create if not exist, else load)
  │     lead_profiles, prospect_profiles, jd_embeddings, engagement_docs, company_profiles
  ├── Redis connection pool established
  └── FastAPI app ready to serve
```

**Key file:** [src/presentation/main.py](src/presentation/main.py)

---

## 2. Dependency Injection Wiring

Every request goes through FastAPI's `Depends()` chain defined in [src/presentation/dependencies.py](src/presentation/dependencies.py).

```
HTTP Request
  ↓
FastAPI route handler
  ↓ Depends(get_analyze_lead_use_case)
    ↓ Depends(get_lead_repository)
    │   ↓ Depends(get_db_session) → AsyncSession from SQLAlchemy engine
    │   → PostgresLeadRepository(session)
    │
    ↓ Depends(get_knowledge_base)
    │   → MilvusKnowledgeBaseRepo(milvus_client)
    │
    ↓ Depends(get_embedding_service)
    │   → BGE_M3_EmbeddingService(BGE_M3_HOST from settings)
    │
    ↓ Depends(get_llm_service)
    │   → OpenAILLMService(OPENAI_API_KEY from settings)
    │
    ↓ Depends(get_search_services)
    │   → [PerplexitySearchService, TavilySearchService]
    │
    ↓ Depends(get_scraping_service)
    │   → FirecrawlScrapingService(FIRECRAWL_API_KEY from settings)
    │
    ↓ Depends(get_redis_cache)
    │   → RedisCache(REDIS_URL from settings)
    │
    → AnalyzeLeadUseCase(all above injected)
```

All concrete classes implement ABCs defined in `domain/interfaces/`. This is the composition root — nothing in Application or Domain knows about concrete implementations.

---

## 3. Stage 1 — Lead Analysis (Full Intelligence)

### 3.1 HTTP Entry

```
POST /api/v1/lead/analyze
Body: {
  company_url:    "https://acme.com"   (optional)
  contact_email:  "cto@acme.com"       (optional)
  linkedin_url:   "..."                (optional)
  company_name:   "Acme Corp"          (optional)
  prospect_name:  "Jane Smith"         (optional)
  job_title:      "CTO"               (optional)
}
Validation: at least one of [company_url, contact_email, linkedin_url, company_name] must be present
Response: 202 Accepted → { lead_id, status: "processing" }
```

**Key file:** [src/presentation/api/v1/lead.py](src/presentation/api/v1/lead.py)

### 3.2 Use Case

[src/application/use_cases/lead/analyze_lead.py](src/application/use_cases/lead/analyze_lead.py) `AnalyzeLeadUseCase.execute()`:

```python
1. Validate at least one input field present
2. Build initial AgentState dict:
     { lead_id, raw_inputs, domain: None, cache_hit: False,
       errors: [], all 8 category fields: None, ... }
3. Call lead_orchestrator.run(state)
4. Return formatted_response from final AgentState
```

### 3.3 LangGraph — Lead Orchestrator

**File:** [src/application/orchestrators/lead_orchestrator.py](src/application/orchestrators/lead_orchestrator.py)

```
START
  │
  ▼
[input_resolver]
  │  Resolves domain from email (strip @domain.com) or URL (extract hostname)
  │  Sets state.domain, state.company_name (if derivable)
  │
  ▼
[cache_check]
  │  1. Redis lookup: key = "lead:{domain}:{contact_hash}"
  │  2. If miss → PostgreSQL lookup by domain WHERE cache_expires_at > NOW()
  │  Result: state.cache_hit = True/False
  │
  ├──[HIT]──────────────────────────────────→ [format_response] → END
  │
  └──[MISS]
       │
       ▼
   [PARALLEL FAN-OUT via LangGraph Send API]
   ┌──────────────────────────────────────────────────────────┐
   │  All 4 agents run concurrently in separate graph threads │
   │                                                          │
   │  [company_research_agent]   → cats 1, 3, 6              │
   │  [prospect_profile_agent]   → cats 2, 8                 │
   │  [signal_detection_agent]   → cat 4                     │
   │  [decision_hierarchy_agent] → cat 5                     │
   └──────────────────────────────────────────────────────────┘
       │
       │  Each agent independently:
       │    a. Calls ToolRouter.search(query, context)
       │    b. Calls OpenAI gpt-4o with structured output schema
       │    c. Returns dict patch for its categories
       │
       │  AgentState merges via operator.add on list fields
       │  (errors, sources_used, source_citations, rag_queries_used)
       │  Category dicts: last-writer-wins (no conflict, isolated fields)
       │
       ▼
   [rag_pipeline]  ← Category 7: Engagement History
   │  Query: embed(domain) → search engagement_docs collection
   │  Filter: domain = state.domain
   │  Returns: past interactions, sentiment, themes
   │  Sets: state.engagement_history
   │
   ▼
[signal_scoring]
   │  Reads all 8 category dicts from state
   │  Applies weighted signal table (max raw = 145)
   │  Normalizes: min(100, raw * 100 / 145)
   │  Sets: state.opportunity_score, state.signal_breakdown
   │
   ▼
[persist]
   │  a. PostgreSQL upsert (lead_model with full report JSONB)
   │  b. Redis cache set: key = "lead:{domain}:{hash}", TTL = 7 days
   │  c. Milvus inserts (1 vector per category, 8 total):
   │       → lead_profiles collection
   │       Metadata: lead_id, domain, category, industry, score, etc.
   │
   ▼
[format_response]
   │  Serialize AgentState → LeadAnalysisResponse Pydantic model
   │  Includes: all 8 categories, opportunity_score, source_citations,
   │            confidence per category, sources_used, analyzed_at
   │
   ▼
  END → 200 OK with full response body
```

### 3.4 Agent Internal Flow (per agent, e.g. CompanyResearchAgent)

```
CompanyResearchAgent.run(state: AgentState) → dict
  │
  ├── Build search query from state.domain + context clues
  │
  ├── ToolRouter.search(query)
  │    [See Section 6.1 for full tool router flow]
  │    Returns: { content, sources_used, confidence, citations }
  │
  ├── OpenAILLMService.parse(
  │     model="gpt-4o",
  │     system_prompt=COMPANY_RESEARCH_SYSTEM_PROMPT,
  │     user_content=tool_results.content,
  │     response_format=CompanyResearchOutputSchema   ← Pydantic
  │   )
  │   Uses client.beta.chat.completions.parse() for structured output
  │   Retries with exponential backoff on rate limit
  │
  └── Return {
        company_info: CompanyInfo.to_dict(),
        recent_activity: RecentActivity.to_dict(),
        competitive_context: CompetitiveContext.to_dict(),
        sources_used: [...],
        source_citations: [...]
      }
```

**All agents follow this pattern. Only the query, system prompt, output schema, and target categories differ.**

---

## 4. Stage 2 — Prospect Analysis (Selective Enrichment)

### 4.1 HTTP Entry

```
POST /api/v1/prospect/analyze
Body: {
  lead_id:            "erp-lead-123"     (required — ERP-provided)
  prospect_id:        "erp-prospect-456" (required — ERP-provided)
  additional_contact: {                  (optional)
    name:     "Jane Smith"
    phone:    "+1-555-0100"
    linkedin: "https://linkedin.com/in/jane"
  }
  job_description:    "..."              (optional — raw JD text)
  company_url:        "..."              (optional — override Stage 1)
  linkedin_url:       "..."              (optional — override Stage 1)
}
Response: 202 Accepted → { prospect_id, status: "processing" }
```

### 4.2 Use Case

[src/application/use_cases/prospect/analyze_prospect.py](src/application/use_cases/prospect/analyze_prospect.py) `AnalyzeProspectUseCase.execute()`:

```python
1. Validate lead_id and prospect_id present
2. Load Stage 1 report from PostgreSQL by lead_id
   → If not found: raise 404 (cannot proceed without Stage 1)
3. Deserialize Stage 1 JSONB report → AgentState
4. Append new prospect inputs to state
5. Call prospect_orchestrator.run(state)
6. Return formatted_response
```

### 4.3 LangGraph — Prospect Orchestrator

**File:** [src/application/orchestrators/prospect_orchestrator.py](src/application/orchestrators/prospect_orchestrator.py)

```
START (state loaded from Stage 1 report)
  │
  ▼
[load_lead_context]
  │  Reconstructs full AgentState from PostgreSQL lead JSONB
  │  All 8 categories already populated from Stage 1
  │
  ▼
[gap_analyzer]
  │  File: application/pipelines/gap_analyzer.py
  │  For each of 8 categories:
  │    → Check confidence score in existing category dict
  │    → If confidence < THRESHOLD (default 0.6): add to gaps list
  │    → If category is None (never fetched): add to gaps list
  │  Sets: state.gaps = ["company_info", "buying_signals", ...]
  │  Rule: NEVER re-run categories with confidence ≥ threshold
  │
  ▼
[jd_analyzer]  ← Runs only if job_description present in state.raw_inputs
  │  Agent: JDAnalyzerAgent (gpt-4o-mini — fast/cheap for structured parsing)
  │  Parses JD into sections: about, responsibilities, requirements, nice_to_have
  │  Extracts: tech_stack_tags[], seniority, domain_area, urgency signals
  │  Sets: state.jd_analysis
  │  Also triggers Milvus insert: jd_embeddings collection (4 chunks, 1 per section)
  │
  ▼
[CONDITIONAL EDGES — only gap categories get re-run]
  │
  │  gap includes "company_info"/"recent_activity"/"competitive_context"?
  ├──→ [company_research_agent] (gpt-4o)
  │
  │  gap includes "prospect_profile"/"personal_interests"?
  ├──→ [prospect_profile_agent] (gpt-4o)
  │
  │  gap includes "buying_signals"?
  ├──→ [signal_detection_agent] (gpt-4o)
  │
  │  gap includes "decision_hierarchy"?
  └──→ [decision_hierarchy_agent] (gpt-4o)

  (Selected agents run in PARALLEL — only those covering gap categories)
  │
  ▼
[cross_validate]
  │  Merges newly fetched categories with Stage 1 data
  │  Resolves conflicts: newer data wins for same field, higher confidence wins
  │  Validates consistency: e.g. employee_count vs hiring_count make sense together
  │  Computes state.overall_confidence = mean(confidence of all 8 categories)
  │
  ▼
[signal_scoring]
  │  Re-runs full signal scoring with enriched data + JD signals
  │  JD urgency signals now contribute weight (+15 if urgency=True in JD)
  │  Re-normalizes: new state.opportunity_score
  │
  ▼
[persist]
  │  a. PostgreSQL upsert prospects table
  │       → prospect_id, lead_id, full enriched report JSONB
  │       → enriched_categories[], gaps_filled count, cross_validated=True
  │  b. Milvus upsert: prospect_profiles collection
  │       → 8 new vectors (enriched categories replace Stage 1 vectors)
  │       → Updated metadata: has_jd, jd_seniority, tech_stack_tags
  │  c. Redis: invalidate lead cache for this domain (force re-fetch on next lead request)
  │
  ▼
[format_response]
  │  ProspectAnalysisResponse:
  │    → All 8 enriched categories
  │    → jd_analysis section (if JD was provided)
  │    → enriched_categories[] (which were re-run)
  │    → gaps_filled count
  │    → cross_validated: true
  │    → opportunity_score (updated)
  │
  ▼
  END → 200 OK
```

---

## 5. Stage 3 — Opportunity Analysis (Similarity Search)

### 5.1 HTTP Entry

```
POST /api/v1/opportunity/analyze
Body: {
  prospect_id:   "erp-prospect-456"  (required)
  opportunity_id: "erp-opp-789"      (required — ERP-provided)
  region_scope:  ["NA", "EU"]        (optional — filter similar leads by region)
}
Response: 202 Accepted → { opportunity_id, status: "processing" }
```

**Important:** No user-provided queries. All RAG queries are auto-generated by the pipeline.

### 5.2 Use Case

[src/application/use_cases/opportunity/analyze_opportunity.py](src/application/use_cases/opportunity/analyze_opportunity.py) `AnalyzeOpportunityUseCase.execute()`:

```python
1. Validate prospect_id and opportunity_id present
2. Load Stage 2 report from PostgreSQL by prospect_id
   → Also loads linked Stage 1 report (via lead_id FK)
   → If Stage 2 not found: raise 404
3. Merge Stage 1 + Stage 2 into full AgentState
4. Call opportunity_orchestrator.run(state)
5. Return formatted_response
```

### 5.3 LangGraph — Opportunity Orchestrator

**File:** [src/application/orchestrators/opportunity_orchestrator.py](src/application/orchestrators/opportunity_orchestrator.py)

```
START (state = Stage 1 + Stage 2 merged)
  │
  ▼
[load_full_context]
  │  Fetches and merges:
  │    → Stage 1 lead report (PostgreSQL)
  │    → Stage 2 prospect report (PostgreSQL, if exists)
  │    → JD analysis (from prospect report)
  │  Builds a rich unified AgentState
  │
  ▼
[query_generator]
  │  File: application/pipelines/query_generator.py
  │  Model: gpt-4o-mini (fast — structured query generation)
  │  Reads from state: industry, tech_stack, company_size_range,
  │                    pain_points, buying_signals, jd_domain_area
  │  Auto-generates 4–6 targeted RAG search queries, e.g.:
  │    - "SaaS company 200-500 employees seeking CRM integration"
  │    - "fintech startup recent funding Salesforce competitor"
  │    - "VP Engineering hiring backend engineers AWS stack"
  │  Sets: state.rag_queries_used = [query1, query2, ...]
  │  Rule: Never hardcode. Never accept user-provided queries.
  │
  ▼
[rag_search]
  │  File: application/pipelines/rag_pipeline.py → multi_search()
  │  For each generated query:
  │    a. Embed query: BGE_M3_EmbeddingService.embed(query) → 1024d vector
  │    b. Search across 4 Milvus collections in parallel:
  │         lead_profiles    → filter by region_scope, industry, company_size_range
  │         prospect_profiles → same filters
  │         jd_embeddings    → filter by domain_area, seniority, tech_stack_tags
  │         company_profiles → filter by industry, region
  │         (engagement_docs NOT searched here — it's for cat 7 only)
  │    c. Each search: metadata pre-filter → HNSW ANN → top-K (default K=10)
  │    d. Deduplicate results across queries by lead_id/prospect_id
  │    e. Build candidate pool: [(entity_id, collection, score, metadata), ...]
  │  Sets: state.raw_rag_results = candidate_pool
  │
  ▼
[opportunity_matcher]
  │  Agent: OpportunityMatcherAgent (gpt-4o)
  │  Receives: candidate_pool + current company profile (state)
  │  For each candidate lead/prospect:
  │    → Retrieves full report from PostgreSQL (not Milvus)
  │    → Computes match_score based on:
  │         * vector similarity (from Milvus)
  │         * shared industry + tech_stack overlap
  │         * similar opportunity_score range
  │         * JD role alignment (if both have JD)
  │  Ranks candidates by match_score DESC
  │  Generates match_reasons[] for each (human-readable explanations)
  │  Sets: state.similar_leads = [
  │    { lead_id, company_name, match_score, match_reasons[], region, industry }
  │    ... top 10 results
  │  ]
  │
  ▼
[market_insight]
  │  Agent: same OpportunityMatcherAgent with different prompt
  │  Reads: similar_leads[], current company profile
  │  Generates:
  │    → avg_deal_size_estimate: "$X–$Y based on company size patterns"
  │    → industry_patterns: ["Most similar companies evaluate within 45 days"]
  │    → outreach_strategy: "Lead with cost reduction angle given tech debt signals"
  │    → competitive_warnings: ["2 similar leads chose Competitor X"]
  │  Sets: state.market_insights = { ... }
  │
  ▼
[persist]
  │  a. PostgreSQL insert opportunities table:
  │       opportunity_id, prospect_id, lead_id, full report JSONB,
  │       similar_leads JSONB, rag_queries_used[], market_insights JSONB
  │  b. No Milvus insert for opportunities (opportunities are not indexed for search)
  │  c. No Redis cache for opportunities (non-cacheable, point-in-time analysis)
  │
  ▼
[format_response]
  │  OpportunityAnalysisResponse:
  │    → opportunity_id, prospect_id, lead_id
  │    → Full merged profile (8 categories)
  │    → similar_leads[] (ranked, with match reasons)
  │    → rag_queries_used[] (auto-generated queries, shown for transparency)
  │    → market_insights { avg_deal_size, patterns, outreach_strategy, warnings }
  │    → opportunity_score (from Stage 2)
  │
  ▼
  END → 200 OK
```

---

## 6. Shared Subsystems

### 6.1 Tool Router (Confidence-Driven Fallback)

**File:** [src/application/pipelines/tool_router.py](src/application/pipelines/tool_router.py)

Called by every agent's `run()` method before LLM inference.

```
ToolRouter.search(query: str, context: dict) → ToolResult
  │
  ▼
[Step 1] Perplexity Sonar API call
  │  POST https://api.perplexity.ai/chat/completions
  │  Model: sonar-pro (real-time web search)
  │  Confidence calculation:
  │    → Parse response for 14 business signal fields:
  │         industry, employee_count, revenue, funding, products,
  │         HQ, founded_year, tech_stack, competitors, recent_activity,
  │         hiring, decision_makers, contact_info, market_context
  │    → confidence = count(populated_fields) / 14
  │
  ├── confidence ≥ 0.7 → return ToolResult(content, sources=["perplexity"], confidence)
  │
  └── confidence < 0.7
       ↓
      [Step 2] Tavily Search API call
        │  POST https://api.tavily.com/search
        │  Confidence calculation:
        │    → count(populated_fields from 10 fields) / 10 * 0.7
        │    → + mean(top_3_result_scores, clamped) * 0.3
        │
        ├── confidence ≥ 0.5 → return ToolResult(
        │                         content = perplexity_content + tavily_content,
        │                         sources = ["perplexity", "tavily"],
        │                         confidence, merged=True
        │                       )
        │
        └── confidence < 0.5
             ↓
            [Step 3] Firecrawl API call
              │  POST https://api.firecrawl.dev/v1/scrape
              │  Scrapes company URL directly (no threshold — always merge)
              │  Returns cleaned markdown of company website
              │
              └── return ToolResult(
                    content = all_three_merged,
                    sources = ["perplexity", "tavily", "firecrawl"],
                    confidence = best_achieved,
                    merged = True,
                    all_failed = (content is empty)
                  )

ToolResult fields:
  content: str          ← concatenated text from all successful tools
  sources_used: list    ← which tools contributed
  confidence: float     ← best confidence achieved
  citations: list       ← SourceCitation objects with URLs (deduplicated)
  merged: bool          ← True if multiple tools combined
  all_failed: bool      ← True if every tool returned empty/error
```

### 6.2 Signal Scoring Engine

**File:** [src/application/pipelines/signal_scoring_engine.py](src/application/pipelines/signal_scoring_engine.py)
**Domain Value Object:** [src/domain/value_objects/signal_score.py](src/domain/value_objects/signal_score.py)

```
SignalScoringEngine.compute(state: AgentState) → SignalScore
  │
  │  Reads from state:
  │    buying_signals.has_recent_funding      → +30 if True
  │    buying_signals.has_crm_job_opening     → +25 if True
  │    buying_signals.has_hiring_spree        → +20 if open_roles_count ≥ 5
  │    buying_signals.tech_stack_match        → +20 if True
  │    recent_activity.has_expansion          → +15 if True
  │    jd_analysis.urgency                    → +15 if True (Stage 2+ only)
  │    company_info.tech_stack_outdated       → +10 if True
  │    decision_hierarchy.c_suite_change_recent → +10 if True
  │
  │  raw_score = sum of all matched weights (max 145)
  │  normalized_score = min(100, int(raw_score * 100 / 145))
  │
  └── Return SignalScore(raw=raw_score, normalized=normalized_score, breakdown={...})
```

### 6.3 RAG Pipeline

**File:** [src/application/pipelines/rag_pipeline.py](src/application/pipelines/rag_pipeline.py)

**Two distinct operations:**

**A. Engagement History Lookup (Stages 1 & 2 — Category 7)**
```
rag_pipeline.retrieve_engagement_history(domain: str) → EngagementHistory
  │
  ├── Embed query: f"engagement history for {domain}"
  │     BGE_M3_EmbeddingService.embed(text) → 1024d vector
  │
  ├── Milvus search: engagement_docs collection
  │     Filter: domain = {domain}          ← scalar pre-filter (exact match)
  │     Vector: ANN search (inner product)
  │     Top-K: 20 chunks
  │
  ├── Reconstruct chunks using chunk_index ordering
  ├── Extract metadata: doc_type, sentiment, outcome, participants, doc_date
  │
  └── Return EngagementHistory value object:
        past_interactions, last_contact_date, sentiment, key_themes, doc_count
```

**B. Opportunity Matching Search (Stage 3)**
```
rag_pipeline.multi_search(queries: list[str], filters: dict) → list[RagResult]
  │
  │  For each query:
  │    ├── Embed: BGE_M3_EmbeddingService.embed(query)
  │    │
  │    ├── Search lead_profiles (with filter: industry, region, company_size_range)
  │    ├── Search prospect_profiles (same filters)
  │    ├── Search jd_embeddings (filter: domain_area, seniority, tech_stack_tags)
  │    └── Search company_profiles (filter: industry, region)
  │
  │  Merge results across queries (deduplicate by lead_id/prospect_id)
  │  Sort by similarity score DESC
  │
  └── Return: [(lead_id, collection, score, metadata), ...]
```

**C. Ingest (after Lead/Prospect persist)**
```
rag_pipeline.store_lead_profile(lead_id, domain, categories, metadata)
  │
  │  For each category (1–8):
  │    text = serialize_category_to_text(category_dict)
  │    vector = BGE_M3_EmbeddingService.embed(text)
  │    MilvusKnowledgeBaseRepo.insert_lead_profile(
  │      vector=vector,
  │      metadata={lead_id, domain, category, industry, ...}
  │    )
  │
  └── 8 vectors inserted, 1 per category
```

### 6.4 Cache Layer

**File:** [src/infrastructure/cache/redis_cache.py](src/infrastructure/cache/redis_cache.py)

```
Cache key format: "lead:{domain}:{sha256(email or name)[:8]}"

cache_check node:
  1. Redis GET → hit? return cached report immediately
  2. Redis miss → PostgreSQL query:
       SELECT * FROM leads WHERE domain = {domain}
         AND cache_expires_at > NOW()
         AND status = 'completed'
       LIMIT 1
  3. PostgreSQL hit → set Redis (warm cache), return cached report
  4. Both miss → proceed with full agent pipeline

TTL: 7 days (configurable via CACHE_TTL_DAYS env var)
Invalidation: After Stage 2 persist, Redis cache for the domain is deleted
              (because prospect enrichment may change the result)
```

---

## 7. Data Flow Map — What Lives Where

```
                    ┌─────────────────────────────────────────────────┐
                    │              PostgreSQL (Primary Store)          │
                    │                                                  │
                    │  leads table: full report JSONB, status, TTL    │
                    │  prospects table: enriched report JSONB         │
                    │  opportunities table: similarity results JSONB  │
                    │                                                  │
                    │  → Source of truth for ALL report reconstruction│
                    │  → Used for Stage 2 "load_lead_context"         │
                    │  → Used for Stage 3 "load_full_context"         │
                    └─────────────────────────────────────────────────┘

                    ┌─────────────────────────────────────────────────┐
                    │              Milvus (Vector Store)               │
                    │                                                  │
                    │  lead_profiles: 8 vectors per lead              │
                    │  prospect_profiles: 8 vectors per prospect      │
                    │  jd_embeddings: 4 vectors per JD (sections)     │
                    │  engagement_docs: N chunks per document          │
                    │  company_profiles: M chunks per website          │
                    │                                                  │
                    │  → Used ONLY for semantic search                 │
                    │  → Never for report reconstruction               │
                    │  → Pre-filtered by scalar metadata before ANN   │
                    └─────────────────────────────────────────────────┘

                    ┌─────────────────────────────────────────────────┐
                    │              Redis (Cache Only)                  │
                    │                                                  │
                    │  "lead:{domain}:{hash}": full report JSON       │
                    │  TTL: 7 days (configurable)                     │
                    │  Celery task queue (broker role)                │
                    │                                                  │
                    │  → Hot cache, NOT primary storage               │
                    │  → Never used for cross-stage data loading      │
                    └─────────────────────────────────────────────────┘

Field ownership by stage:
  Stage 1 → Populates: leads table, lead_profiles Milvus, Redis cache
  Stage 2 → Reads:     leads table
             Writes:   prospects table, prospect_profiles Milvus,
                       jd_embeddings Milvus (if JD provided)
             Updates:  Invalidates lead Redis cache
  Stage 3 → Reads:     leads table + prospects table
             Writes:   opportunities table
             Searches: lead_profiles, prospect_profiles,
                       jd_embeddings, company_profiles (Milvus)
```

---

## 8. Error Handling Contract

```
AgentState.errors: Annotated[list[str], operator.add]
  → Each agent appends its own errors (parallel-safe via reducer)
  → Orchestrator does NOT stop on single agent error
  → If ALL agents fail: status = "failed", return partial response

HTTP Status Codes:
  202 Accepted  → async analysis started (POST endpoints)
  200 OK        → GET report retrieved successfully
  404 Not Found → lead_id/prospect_id not in PostgreSQL
  422 Unprocessable Entity → request validation failed (missing required fields)
  500 Internal Server Error → unrecoverable orchestrator failure

Tool Router failure:
  → all_failed=True in ToolResult
  → Agent still calls LLM with empty content
  → LLM returns low-confidence output with error notes
  → Category confidence will be low → gap_analyzer will re-run it in Stage 2

LLM failure (rate limit / timeout):
  → OpenAILLMService retries with exponential backoff (3 attempts)
  → On exhaustion: raises, agent catches, appends to state.errors
  → Category field remains None for this run

Milvus insert failure:
  → Logged, appended to state.errors
  → Does NOT block PostgreSQL persist (storage-first guarantee)
  → Agent will re-index on next call to the same lead

Redis failure:
  → Cache miss assumed, proceed with full pipeline
  → No error surfaced to API consumer
```

---

## Summary: End-to-End in One Diagram

```
ERP System
    │
    │ POST /api/v1/lead/analyze
    ▼
FastAPI (presentation layer)
    │ Depends() wires all services
    ▼
AnalyzeLeadUseCase
    │
    ▼
LeadOrchestrator (LangGraph)
    │
    ├─ input_resolver → domain extraction
    ├─ cache_check → Redis → PostgreSQL → HIT: return / MISS: continue
    │
    ├─ [PARALLEL] ──────────────────────────────────────────────────
    │   CompanyResearchAgent  → ToolRouter → Perplexity/Tavily/Firecrawl
    │   ProspectProfileAgent  → ToolRouter → Perplexity/Tavily/Firecrawl    → gpt-4o structured output
    │   SignalDetectionAgent  → ToolRouter → Perplexity/Tavily/Firecrawl
    │   DecisionHierarchyAgent→ ToolRouter → Perplexity/Tavily/Firecrawl
    │  ─────────────────────────────────────────────────────────────
    │
    ├─ rag_pipeline → BGE-M3 embed → Milvus engagement_docs search
    ├─ signal_scoring → weighted sum → normalize 0-100
    ├─ persist → PostgreSQL + Redis + Milvus (8 vectors)
    └─ format_response
    │
    ▼
202 / 200 → Full 8-category report + opportunity_score + citations
    │
    │ (ERP converts Lead → Prospect)
    │ POST /api/v1/prospect/analyze
    ▼
ProspectOrchestrator (LangGraph)
    │
    ├─ load_lead_context → PostgreSQL read Stage 1
    ├─ gap_analyzer → identify low-confidence categories
    ├─ jd_analyzer → gpt-4o-mini parse JD → Milvus jd_embeddings insert
    ├─ [CONDITIONAL PARALLEL] → only gap agents re-run
    ├─ cross_validate → merge + resolve conflicts
    ├─ signal_scoring → updated score with JD signals
    └─ persist → prospects table + prospect_profiles Milvus
    │
    ▼
200 → Enriched report + jd_analysis + gaps_filled
    │
    │ (ERP converts Prospect → Opportunity)
    │ POST /api/v1/opportunity/analyze
    ▼
OpportunityOrchestrator (LangGraph)
    │
    ├─ load_full_context → PostgreSQL read Stage 1 + Stage 2
    ├─ query_generator → gpt-4o-mini auto-generate 4-6 RAG queries
    ├─ rag_search → BGE-M3 embed × N queries → 4 Milvus collections parallel
    ├─ opportunity_matcher → gpt-4o rank candidates + fetch full reports from PG
    ├─ market_insight → gpt-4o generate patterns + outreach strategy
    └─ persist → opportunities table (no Milvus, no Redis)
    │
    ▼
200 → similar_leads[] + market_insights + rag_queries_used[]
```
