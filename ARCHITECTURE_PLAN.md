# Sales Intelligence Engine — Full Architecture Plan

## 1. System Overview

A **3-stage AI Sales Intelligence Engine** integrated with ERP via 3 dedicated APIs.
Each stage builds on the previous — data is enriched progressively, never re-fetched unnecessarily.

```
ERP System
    │
    ├── POST /api/v1/lead/analyze          → Stage 1: Lead Intelligence
    │
    ├── POST /api/v1/prospect/analyze      → Stage 2: Prospect Deep Dive
    │
    └── POST /api/v1/opportunity/analyze   → Stage 3: Opportunity Matching
```

---

## 2. ERP Flow & Stage Responsibilities

### Stage 1 — Lead
**Trigger:** Someone clicks "Demo" on site, responds to LinkedIn post, or fills a form.

**Inputs (minimum one required):**
- `company_url` (website)
- `contact_email` (domain extracted automatically)
- `linkedin_url`
- `company_name`

**What we do:**
- Resolve domain from email if URL is absent
- Run Multi-Agent pipeline against external sources (Perplexity → Tavily → Firecrawl)
- Produce initial report covering all 8 intelligence categories
- Store full result in knowledge base (PostgreSQL + Milvus)

**Output:** Structured 8-category intelligence report + `lead_id`

---

### Stage 2 — Prospect (Lead → Prospect conversion)
**Trigger:** Sales rep qualifies the lead and converts to Prospect in ERP.

**New inputs that may arrive at this stage:**
- Additional contact info (name, phone, direct email)
- Job Description (JD) for the role they want to fill
- LinkedIn profile URL (if not captured in lead)
- Website URL (if not captured in lead)

**What we do:**
1. **Load existing knowledge** — retrieve Stage 1 data from knowledge base by `lead_id`
2. **Gap analysis** — identify which of the 8 categories are missing or low-confidence
3. **Cross-check & enrich** — if new URLs/LinkedIn arrived, cross-validate + fill gaps
4. **JD analysis** — extract technology stack, seniority, domain signals from the JD
5. **Re-run only what's needed** — targeted agent calls, not a full re-run
6. **Update knowledge base** — merge enriched data back

**Output:** Updated 8-category report with higher confidence scores + `prospect_id`

---

### Stage 3 — Opportunity (Prospect → Opportunity conversion)
**Trigger:** We have resources matching the JD — sales rep converts to Opportunity.

**What we do:**
1. **Load full context** — retrieve all Lead + Prospect data from knowledge base
2. **Auto-generate RAG queries** — from the enriched profile, auto-construct semantic queries
3. **Hybrid RAG search** — find similar leads/clients in knowledge base:
   - Same industry + similar company size
   - Matching technology stack / requirements
   - Same region or adjacent geographies
   - Previously closed/won deals with similar JDs
4. **Opportunity Matching Agent** — rank and score matching leads
5. **Market expansion insight** — surface patterns across similar clients

**Output:** Opportunity intelligence report + ranked list of similar leads/prospects + recommended outreach strategy

---

## 3. Architecture Pattern

### Clean Architecture (Onion Model)

```
┌─────────────────────────────────────────────────────────────┐
│                    Presentation Layer                        │
│         FastAPI routes, request/response schemas             │
├─────────────────────────────────────────────────────────────┤
│                    Application Layer                         │
│      Use Cases, Agents, Orchestrators, Pipelines            │
├─────────────────────────────────────────────────────────────┤
│                     Domain Layer                             │
│     Entities, Value Objects, Abstract Interfaces (Ports)     │
├─────────────────────────────────────────────────────────────┤
│                  Infrastructure Layer                        │
│   PostgreSQL, Milvus, Redis, Perplexity, Tavily, Firecrawl  │
└─────────────────────────────────────────────────────────────┘
```

**Dependency Rule:** Inner layers know nothing about outer layers. Infrastructure adapters implement domain interfaces.

---

## 4. Multi-Agent Design

### Agents and Their Responsibilities

| Agent | Categories | Used In Stage |
|---|---|---|
| Company Research Agent | 1 (Company Info), 3 (Recent Activity), 6 (Competitive Context) | Lead, Prospect |
| Prospect Profile Agent | 2 (Prospect Profile), 8 (Personal Interests) | Lead, Prospect |
| Signal Detection Agent | 4 (Buying Signals & Pain Points) | Lead, Prospect |
| Decision Hierarchy Agent | 5 (Decision-Making Structure) | Lead, Prospect |
| JD Analyzer Agent | JD parsing, tech stack extraction, seniority signals | Prospect only |
| Opportunity Matcher Agent | Similar lead discovery, market expansion | Opportunity only |

### Agent Execution Flow (Stages 1 & 2)

```
Orchestrator
    │
    ├── [Parallel Execution]
    │       ├── Company Research Agent ──────────────────┐
    │       ├── Prospect Profile Agent ──────────────────┤
    │       ├── Signal Detection Agent ──────────────────┤
    │       └── Decision Hierarchy Agent ────────────────┤
    │                                                     ▼
    │                                          Signal Scoring Engine
    │                                                     │
    └── RAG Pipeline (Engagement History) ───────────────┘
                                                          │
                                              Merge & Structure Response
```

### Agent Internal Flow

```
Agent Input (company domain, prospect info, JD)
    │
    ├── Tool Router
    │       ├── Try Perplexity Sonar → confidence check
    │       ├── Try Tavily → confidence check
    │       └── Try Firecrawl → scrape directly
    │
    └── Claude LLM (claude-sonnet-4-6)
            ├── Structured prompt with category template
            └── JSON output enforced via Pydantic schema
```

### Tool Router — Deterministic Fallback

```
Perplexity → confidence ≥ 0.7 → use result
           → confidence < 0.7 → try Tavily
                              → confidence ≥ 0.5 → use result
                              → confidence < 0.5 → try Firecrawl
                                                 → merge all available data
```

Confidence scoring: checks how many required fields are populated (industry, employee count, revenue, funding, products, etc.)

---

## 5. Agent Orchestration — LangGraph

### Why LangGraph

| Requirement | LangGraph | CrewAI / AutoGen |
|---|---|---|
| Deterministic, controlled flow (no autonomous loops) | Yes — explicit graph edges | No — conversation-driven |
| Parallel agent execution | Yes — native parallel nodes | Limited |
| Conditional branching (Gap Analyzer decides which agents run) | Yes — conditional edges | Not cleanly |
| State passed across nodes (progressive enrichment) | Yes — typed `AgentState` | Not natively |
| OpenAI native integration | Yes | Yes |

### LangGraph Graph Design

**Stage 1 — Lead Graph**

```
START
  │
  ▼
input_resolver_node          # extract domain, validate inputs
  │
  ▼
cache_check_node             # hit PostgreSQL cache
  │
  ├── [HIT] ──────────────────────────────────────────────► format_response_node
  │
  └── [MISS]
         │
         ▼
    ┌────────────────────────────────────────┐
    │         PARALLEL EXECUTION             │
    │  company_research_node (cats 1, 3, 6)  │
    │  prospect_profile_node (cats 2, 8)     │
    │  signal_detection_node (cat 4)         │
    │  decision_hierarchy_node (cat 5)       │
    └────────────────────────────────────────┘
         │
         ▼
    rag_pipeline_node        # engagement history (cat 7) from Milvus
         │
         ▼
    signal_scoring_node      # compute opportunity_score
         │
         ▼
    persist_node             # save to PostgreSQL + Milvus
         │
         ▼
    format_response_node
         │
        END
```

**Stage 2 — Prospect Graph**

```
START
  │
  ▼
load_lead_context_node       # fetch Stage 1 report from PostgreSQL
  │
  ▼
gap_analyzer_node            # identify missing/low-confidence categories
  │
  ▼
jd_analyzer_node             # parse JD if provided (gpt-4o-mini)
  │
  ▼
[Conditional edges — only nodes for gap categories are triggered]
  ├── company_research_node?
  ├── prospect_profile_node?
  ├── signal_detection_node?
  └── decision_hierarchy_node?
         │
         ▼
    cross_validate_node      # merge new data with existing, resolve conflicts
         │
         ▼
    signal_scoring_node      # recalculate opportunity_score
         │
         ▼
    persist_node             # upsert PostgreSQL + update Milvus
         │
        END
```

**Stage 3 — Opportunity Graph**

```
START
  │
  ▼
load_full_context_node       # fetch Lead + Prospect data from PostgreSQL
  │
  ▼
query_generator_node         # auto-generate RAG queries from profile (gpt-4o-mini)
  │
  ▼
rag_search_node              # multi-collection Milvus search
  │
  ▼
opportunity_matcher_node     # score + rank similar leads (gpt-4o)
  │
  ▼
market_insight_node          # generate outreach recommendations (gpt-4o)
  │
  ▼
persist_node
  │
 END
```

### Agent State Schema (LangGraph typed state)

```python
class AgentState(TypedDict):
    # Inputs
    lead_id: str
    prospect_id: str
    raw_inputs: dict

    # Resolved
    domain: str
    company_name: str

    # Per-category results
    company_info: dict
    recent_activity: dict
    competitive_context: dict
    prospect_profile: dict
    personal_interests: dict
    buying_signals: dict
    decision_hierarchy: dict
    engagement_history: dict

    # Derived
    opportunity_score: int
    jd_analysis: dict
    similar_leads: list

    # Control
    cache_hit: bool
    gaps: list[str]          # categories to re-run in Stage 2
    errors: list[str]
```

### Model Allocation

| Node | Model | Reason |
|---|---|---|
| Company Research, Prospect Profile, Signal Detection, Decision Hierarchy, Opportunity Matcher, Market Insight | gpt-4o | Complex reasoning, deep structured extraction |
| Gap Analyzer, JD Analyzer, Query Generator, Signal Scoring | gpt-4o-mini | Fast, cheap, simple extraction/classification |
| All embeddings | BAAI/bge-m3 (self-hosted) | 1024 dims, 8192 token limit, multilingual, dense + sparse retrieval |

---

## 6. Hybrid RAG Strategy

### Where RAG Is Used

| Stage | RAG Purpose |
|---|---|
| Stage 1 — Lead | Category 7 (Engagement History) — query internal docs by company domain |
| Stage 2 — Prospect | Category 7 update + cross-check enrichment from knowledge base |
| Stage 3 — Opportunity | Full semantic search for similar leads/clients/requirements |

### Vector Collections in Milvus

| Collection | Contents | Used For |
|---|---|---|
| `engagement_docs` | Call transcripts, emails, meeting notes | Category 7 RAG |
| `lead_profiles` | Enriched lead intelligence reports | Opportunity matching |
| `prospect_profiles` | Enriched prospect reports + JD analysis | Opportunity matching |
| `jd_embeddings` | Job Description text embeddings | Requirement similarity search |
| `company_profiles` | Company-level embeddings | Industry/size matching |

### Auto-Query Generation (Stage 3 — Opportunity)

The Opportunity Matcher Agent auto-constructs RAG queries from the lead/prospect data:

```
Lead Context:
  - Industry: FinTech
  - Size: 200-500 employees
  - Tech Stack: Python, AWS, React (from JD)
  - Region: Southeast Asia
  - Requirement: AI Engineers

Auto-Generated Queries:
  1. "FinTech companies 200-500 employees Southeast Asia AI hiring"
  2. "Python AWS React stack companies similar requirements"
  3. "Previously won deals AI development FinTech"
  4. "Leads with similar JD AI engineers 2024-2025"
```

---

## 7. Chunking Strategy

We have 4 distinct data types going into Milvus, each requiring a different chunking approach.

### Data Types & Milvus Collections

| Data Type | Source | Milvus Collection | Used For |
|---|---|---|---|
| Intelligence Reports (8 categories) | Agent output | `lead_profiles`, `prospect_profiles` | Stage 3 opportunity matching |
| Job Descriptions | Prospect stage input | `jd_embeddings` | JD similarity matching |
| Engagement Documents | Internal (transcripts, emails, notes) | `engagement_docs` | Category 7 RAG |
| Website Content | Firecrawl scraped pages | `company_profiles` | Agent research context |

---

### 1. Intelligence Reports — Category-Based Chunking

The report is structured JSON with 8 categories. Each category = 1 chunk. Never split randomly.

```
Full Report (1 document)
    │
    ├── Chunk 1 → company_info        { name, size, revenue, industry... }
    ├── Chunk 2 → prospect_profile    { title, seniority, career... }
    ├── Chunk 3 → recent_activity     { hires, launches, expansions... }
    ├── Chunk 4 → buying_signals      { funding, hiring spree... }
    ├── Chunk 5 → decision_hierarchy  { CEO, CFO, budget owners... }
    ├── Chunk 6 → competitive_context { competitors, market trends... }
    ├── Chunk 7 → engagement_history  { calls, demos, emails... }
    └── Chunk 8 → personal_interests  { speaking, content, causes... }
```

**Why category-based?** In Stage 3 when searching for "FinTech companies hiring AI engineers", we target only `buying_signals` and `company_info` chunks — not a random slice cutting across categories.

**Metadata stored per chunk:**
```json
{
  "lead_id": "erp-lead-001",
  "prospect_id": "erp-prospect-001",
  "category": "buying_signals",
  "domain": "stripe.com",
  "company_name": "Stripe",
  "industry": "FinTech",
  "region": "USA",
  "stage": "prospect",
  "opportunity_score": 88,
  "analyzed_at": "2026-03-11"
}
```

---

### 2. Job Descriptions — Section-Based Chunking

Split by natural JD sections. If the JD is short (< 500 tokens), treat as a single chunk.

```
JD Text
    │
    ├── Chunk 1 → About the role
    ├── Chunk 2 → Responsibilities
    ├── Chunk 3 → Required skills / qualifications
    └── Chunk 4 → Nice to have
```

**Why not fixed-size?** Fixed-size may split "Python" into one chunk and "5 years experience" into the next — breaking the semantic unit. Section-based keeps requirements together.

**Metadata per chunk:**
```json
{
  "prospect_id": "erp-prospect-001",
  "domain": "stripe.com",
  "section": "required_skills",
  "seniority": "Senior",
  "domain_area": "AI/ML"
}
```

---

### 3. Engagement Documents — Sliding Window Chunking

Call transcripts, emails, and meeting notes are unstructured narrative text. Use fixed-size chunks with overlap so context is not lost at boundaries.

```
Chunk size:  400 tokens
Overlap:     80 tokens (20%)

[--------Chunk 1--------]
              [--------Chunk 2--------]
                             [--------Chunk 3--------]
```

**Why overlap?** Key context like "budget approved in Q2" may fall at a chunk boundary. The 20% overlap ensures it appears fully in at least one chunk.

**Metadata per chunk:**
```json
{
  "lead_id": "erp-lead-001",
  "doc_type": "call_transcript",
  "date": "2026-02-15",
  "participants": ["John Smith", "Sales Rep"],
  "domain": "stripe.com"
}
```

---

### 4. Website Content — Heading-Based Chunking

Firecrawl returns cleaned markdown from scraped pages. Split by headings first, then apply a token cap if a section is too long.

```
Scraped Page
    │
    ├── H1: About Stripe              → Chunk 1
    ├── H2: Our Products              → Chunk 2
    │     (if > 600 tokens → split further with 80 token overlap)
    ├── H2: Careers                   → Chunk 3
    └── H2: Press / News              → Chunk 4
```

**Metadata per chunk:**
```json
{
  "domain": "stripe.com",
  "page_url": "https://stripe.com/about",
  "section_heading": "Our Products",
  "scraped_at": "2026-03-11"
}
```

---

### Chunking Summary

| Data Type | Strategy | Chunk Size | Overlap |
|---|---|---|---|
| Intelligence Reports | Category-based (8 fixed chunks) | 1 per category | None |
| Job Descriptions | Section-based | 1 per section | None |
| Engagement Documents | Sliding window | 400 tokens | 80 tokens |
| Website Content | Heading-based + token cap | 600 tokens max | 80 tokens if split |

### Pre-filtering Before Vector Search (Stage 3)

Metadata on each chunk acts as a **pre-filter** in Milvus before vector similarity runs — narrowing the search space before ranking by similarity score.

```
Stage 3 Opportunity Search Example:

Pre-filter (metadata):
  industry = "FinTech"
  region IN ["SEA", "APAC"]
  stage IN ["prospect", "opportunity"]
  opportunity_score >= 60

Then: vector similarity search on filtered subset
Then: rank by similarity score
Then: return top-K matches
```

This avoids brute-force search across all leads and makes retrieval fast and precise.

---

## 8. Milvus Metadata Schema

Metadata is stored as scalar fields alongside each vector in Milvus. It serves two purposes:
- **Pre-filtering** — narrow candidate set before vector similarity runs (uses scalar indexes, fast)
- **Result context** — return enough info with each match to avoid a PostgreSQL round-trip per hit

### `lead_profiles` & `prospect_profiles`

| Field | Type | Purpose | Pre-filter |
|---|---|---|---|
| `lead_id` | string | Link back to PostgreSQL | Lookup |
| `prospect_id` | string | Link to prospect record (null for lead-only) | Lookup |
| `category` | string | Which of the 8 categories (`company_info`, `buying_signals`, etc.) | Yes |
| `domain` | string | Company domain (`stripe.com`) | Yes |
| `company_name` | string | Human-readable company name | — |
| `industry` | string | e.g., `FinTech`, `HealthTech`, `SaaS` | Yes |
| `company_size_range` | string | e.g., `50-200`, `200-500`, `1000-5000` | Yes |
| `region` | string | e.g., `SEA`, `APAC`, `USA` | Yes |
| `country` | string | e.g., `Singapore`, `India` | Yes |
| `stage` | string | `lead`, `prospect`, `opportunity` | Yes |
| `opportunity_score` | int | 0–100 score threshold filtering | Yes |
| `confidence` | float | Confidence score for this category | Quality threshold |
| `has_jd` | bool | Whether a JD was analyzed (prospect only) | Yes |
| `jd_domain_area` | string | e.g., `AI/ML`, `DevOps` (prospect only) | Yes |
| `jd_seniority` | string | e.g., `Senior`, `Lead` (prospect only) | Yes |
| `tech_stack_tags` | string | Comma-separated — `Python,AWS,React` | Yes |
| `data_sources` | string | Comma-separated — `perplexity,tavily` | — |
| `analyzed_at` | string | ISO timestamp | Freshness checks |

**Stage 3 pre-filter example:**
```
category = "buying_signals"
industry = "FinTech"
region IN ["SEA", "APAC"]
opportunity_score >= 60
stage IN ["prospect", "opportunity"]
→ THEN run vector similarity on filtered subset
→ THEN rank by similarity score → return top-K
```

---

### `jd_embeddings`

| Field | Type | Purpose | Pre-filter |
|---|---|---|---|
| `prospect_id` | string | Link to prospect | Lookup |
| `lead_id` | string | Link to lead | Lookup |
| `domain` | string | Company domain | Yes |
| `company_name` | string | | — |
| `section` | string | `about`, `responsibilities`, `requirements`, `nice_to_have` | Yes |
| `seniority` | string | `Junior`, `Senior`, `Lead`, `Manager` | Yes |
| `domain_area` | string | `AI/ML`, `Backend`, `DevOps` | Yes |
| `tech_stack_tags` | string | `Python,PyTorch,AWS` | Yes |
| `urgency` | bool | JD has urgency signals (`immediate joiner`, `urgent`) | Yes |
| `created_at` | string | ISO timestamp | — |

---

### `engagement_docs`

| Field | Type | Purpose | Pre-filter |
|---|---|---|---|
| `lead_id` | string | Link to lead | Lookup |
| `prospect_id` | string | Link to prospect (if converted) | Lookup |
| `domain` | string | Company domain — primary filter for Cat 7 RAG | Yes |
| `company_name` | string | | — |
| `doc_type` | string | `call_transcript`, `email`, `meeting_note`, `demo_recording` | Yes |
| `doc_date` | string | Date of the interaction | Recency filter |
| `participants` | string | Comma-separated names | — |
| `sentiment` | string | `positive`, `neutral`, `negative` | Yes |
| `outcome` | string | `follow_up_scheduled`, `demo_requested`, `no_interest`, `closed_won` | Yes |
| `chunk_index` | int | Position of this chunk in the original document | Reconstruction |
| `chunk_total` | int | Total chunks in this document | Reconstruction |

---

### `company_profiles`

| Field | Type | Purpose | Pre-filter |
|---|---|---|---|
| `domain` | string | Company domain | Yes |
| `company_name` | string | | — |
| `page_url` | string | Source URL of the scraped page | — |
| `section_heading` | string | H1/H2 heading this chunk came from | — |
| `industry` | string | | Yes |
| `company_size_range` | string | | Yes |
| `region` | string | | Yes |
| `scraped_at` | string | ISO timestamp | Freshness checks |
| `chunk_index` | int | Position in the page | Reconstruction |

---

### Field Usage Summary

| Field | Pre-filter | Context Only |
|---|---|---|
| `category`, `industry`, `region`, `stage` | Yes | — |
| `opportunity_score`, `company_size_range` | Yes | — |
| `tech_stack_tags`, `domain_area`, `seniority` | Yes | — |
| `domain`, `doc_type`, `sentiment`, `outcome` | Yes | — |
| `lead_id`, `prospect_id` | Lookup only | Yes |
| `chunk_index`, `chunk_total` | No | Yes — reconstruct full doc order |
| `analyzed_at`, `scraped_at`, `confidence` | Freshness / quality thresholds | Yes |

---

## 9. Folder Structure (Clean Architecture)

```
sales_intelligence/
│
├── src/
│   │
│   ├── domain/                              # Core — no external dependencies
│   │   ├── entities/
│   │   │   ├── lead.py                      # Lead entity (id, inputs, status)
│   │   │   ├── prospect.py                  # Prospect entity (extends lead)
│   │   │   ├── opportunity.py               # Opportunity entity
│   │   │   ├── intelligence_report.py       # Full 8-category report entity
│   │   │   └── jd_analysis.py               # Job Description parsed entity
│   │   │
│   │   ├── value_objects/
│   │   │   ├── company_info.py              # Category 1 value object
│   │   │   ├── prospect_profile.py          # Category 2 value object
│   │   │   ├── recent_activity.py           # Category 3 value object
│   │   │   ├── buying_signal.py             # Category 4 value object
│   │   │   ├── decision_hierarchy.py        # Category 5 value object
│   │   │   ├── competitive_context.py       # Category 6 value object
│   │   │   ├── engagement_history.py        # Category 7 value object
│   │   │   ├── personal_interests.py        # Category 8 value object
│   │   │   └── signal_score.py              # Opportunity score value object
│   │   │
│   │   └── interfaces/                      # Abstract Ports
│   │       ├── repositories/
│   │       │   ├── lead_repository.py       # ILeadRepository (ABC)
│   │       │   ├── prospect_repository.py   # IProspectRepository (ABC)
│   │       │   ├── opportunity_repository.py
│   │       │   └── knowledge_base.py        # IKnowledgeBase (Milvus port)
│   │       └── services/
│   │           ├── search_service.py        # ISearchService (ABC)
│   │           ├── scraping_service.py      # IScrapingService (ABC)
│   │           ├── llm_service.py           # ILLMService (ABC)
│   │           └── embedding_service.py     # IEmbeddingService (ABC)
│   │
│   ├── application/                         # Use Cases & Orchestration
│   │   │
│   │   ├── use_cases/
│   │   │   ├── lead/
│   │   │   │   ├── analyze_lead.py          # AnalyzeLeadUseCase
│   │   │   │   └── get_lead_report.py       # GetLeadReportUseCase
│   │   │   ├── prospect/
│   │   │   │   ├── analyze_prospect.py      # AnalyzeProspectUseCase
│   │   │   │   └── get_prospect_report.py
│   │   │   └── opportunity/
│   │   │       ├── analyze_opportunity.py   # AnalyzeOpportunityUseCase
│   │   │       └── get_opportunity_report.py
│   │   │
│   │   ├── agents/
│   │   │   ├── base_agent.py                # BaseAgent (shared tool_router, llm)
│   │   │   ├── company_research_agent.py    # Categories 1, 3, 6
│   │   │   ├── prospect_profile_agent.py    # Categories 2, 8
│   │   │   ├── signal_detection_agent.py    # Category 4
│   │   │   ├── decision_hierarchy_agent.py  # Category 5
│   │   │   ├── jd_analyzer_agent.py         # JD parsing (Prospect stage)
│   │   │   └── opportunity_matcher_agent.py # Similar lead matching (Opportunity stage)
│   │   │
│   │   ├── orchestrators/
│   │   │   ├── lead_orchestrator.py         # Parallel agent execution for Lead
│   │   │   ├── prospect_orchestrator.py     # Gap analysis + selective re-run
│   │   │   └── opportunity_orchestrator.py  # RAG query gen + matching
│   │   │
│   │   └── pipelines/
│   │       ├── tool_router.py               # Perplexity → Tavily → Firecrawl
│   │       ├── rag_pipeline.py              # Embed → Store → Retrieve (Milvus)
│   │       ├── signal_scoring_engine.py     # Weighted signal → opportunity_score
│   │       └── gap_analyzer.py             # Detect missing/low-confidence fields
│   │
│   ├── infrastructure/                      # Adapters implementing domain interfaces
│   │   │
│   │   ├── db/
│   │   │   ├── postgres/
│   │   │   │   ├── connection.py            # SQLAlchemy engine + session
│   │   │   │   ├── models/
│   │   │   │   │   ├── lead_model.py
│   │   │   │   │   ├── prospect_model.py
│   │   │   │   │   └── opportunity_model.py
│   │   │   │   └── repositories/
│   │   │   │       ├── lead_repository.py   # Implements ILeadRepository
│   │   │   │       ├── prospect_repository.py
│   │   │   │       └── opportunity_repository.py
│   │   │   └── migrations/                  # Alembic migrations
│   │   │       └── versions/
│   │   │
│   │   ├── vector_db/
│   │   │   └── milvus/
│   │   │       ├── client.py                # Milvus connection
│   │   │       ├── collections/
│   │   │       │   ├── engagement_docs.py
│   │   │       │   ├── lead_profiles.py
│   │   │       │   ├── prospect_profiles.py
│   │   │       │   ├── jd_embeddings.py
│   │   │       │   └── company_profiles.py
│   │   │       └── knowledge_base_repo.py   # Implements IKnowledgeBase
│   │   │
│   │   ├── cache/
│   │   │   └── redis_cache.py               # TTL caching (7-day default)
│   │   │
│   │   ├── tools/
│   │   │   ├── perplexity.py                # Implements ISearchService
│   │   │   ├── tavily.py                    # Implements ISearchService
│   │   │   └── firecrawl.py                 # Implements IScrapingService
│   │   │
│   │   └── llm/
│   │       └── claude_client.py             # Implements ILLMService (Anthropic SDK)
│   │
│   └── presentation/                        # FastAPI — outermost layer
│       ├── main.py                          # FastAPI app entry point
│       ├── config.py                        # Pydantic Settings (.env)
│       ├── dependencies.py                  # DI container (inject repos, services)
│       └── api/
│           └── v1/
│               ├── router.py                # Mounts all route groups
│               ├── lead.py                  # POST /lead/analyze, GET /lead/{id}
│               ├── prospect.py              # POST /prospect/analyze, GET /prospect/{id}
│               └── opportunity.py           # POST /opportunity/analyze, GET /opportunity/{id}
│
├── frontend/
│   └── src/
│       ├── features/
│       │   ├── lead/
│       │   │   ├── LeadForm.jsx
│       │   │   └── LeadReport.jsx
│       │   ├── prospect/
│       │   │   ├── ProspectForm.jsx
│       │   │   └── ProspectReport.jsx
│       │   └── opportunity/
│       │       ├── OpportunityDashboard.jsx
│       │       └── SimilarLeadsList.jsx
│       ├── shared/
│       │   ├── components/
│       │   │   ├── IntelligenceCard.jsx     # Reusable 8-category card
│       │   │   ├── ScoreBadge.jsx
│       │   │   └── LoadingPipeline.jsx
│       │   └── hooks/
│       │       └── useAnalysis.js           # React Query hooks
│       └── app/
│           ├── App.jsx
│           └── routes.jsx
│
├── tests/
│   ├── unit/
│   │   ├── domain/
│   │   ├── application/
│   │   └── infrastructure/
│   └── integration/
│       ├── test_lead_api.py
│       ├── test_prospect_api.py
│       └── test_opportunity_api.py
│
├── docker/
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   └── docker-compose.yml               # postgres + milvus + redis + backend + frontend
│
├── .env.example
├── pyproject.toml
└── ARCHITECTURE_PLAN.md                 # This file
```

---

## 7. API Contracts

### Stage 1 — Lead API

**`POST /api/v1/lead/analyze`** (called by ERP when lead is created)

```json
// Request
{
  "lead_id": "erp-lead-001",           // ERP's internal lead ID
  "company_url": "https://stripe.com", // optional
  "contact_email": "john@stripe.com",  // optional
  "linkedin_url": "https://linkedin.com/company/stripe", // optional
  "company_name": "Stripe",            // optional
  "prospect_name": "John Smith",       // optional
  "job_title": "VP of Engineering"     // optional
}
// At least one of: company_url, contact_email, linkedin_url, company_name

// Response
{
  "report_id": "uuid",
  "lead_id": "erp-lead-001",
  "status": "completed",               // or "processing" if async
  "company_info": { ... },             // category 1
  "recent_activity": { ... },          // category 3
  "competitive_context": { ... },      // category 6
  "prospect_profile": { ... },         // category 2
  "personal_interests": { ... },       // category 8
  "buying_signals": { ... },           // category 4
  "decision_hierarchy": { ... },       // category 5
  "engagement_history": { ... },       // category 7 (RAG)
  "opportunity_score": 72,
  "metadata": {
    "sources_used": ["perplexity", "tavily"],
    "confidence": 0.81,
    "resolved_domain": "stripe.com",
    "cached": false,
    "analyzed_at": "2026-03-12T10:00:00Z"
  }
}
```

---

### Stage 2 — Prospect API

**`POST /api/v1/prospect/analyze`** (called by ERP when lead converts to prospect)

```json
// Request
{
  "lead_id": "erp-lead-001",           // required — links to Stage 1 data
  "prospect_id": "erp-prospect-001",   // ERP's prospect ID
  "additional_contact": {
    "name": "John Smith",
    "phone": "+1-555-0100",
    "linkedin_profile": "https://linkedin.com/in/johnsmith"
  },
  "job_description": "We are hiring Senior AI Engineers...", // optional full JD text
  "company_url": "https://stripe.com",     // optional — if not captured in lead
  "linkedin_url": "https://linkedin.com/company/stripe" // optional
}

// Response
{
  "report_id": "uuid",
  "prospect_id": "erp-prospect-001",
  "lead_id": "erp-lead-001",
  "status": "completed",
  "enriched_categories": ["company_info", "prospect_profile", "buying_signals"],
  "newly_resolved": ["linkedin_url"],     // what new data was found
  "company_info": { ... },               // updated/enriched
  "recent_activity": { ... },
  "competitive_context": { ... },
  "prospect_profile": { ... },           // enriched with LinkedIn data
  "personal_interests": { ... },
  "buying_signals": { ... },
  "decision_hierarchy": { ... },
  "engagement_history": { ... },
  "jd_analysis": {                       // new — from JD parsing
    "required_skills": ["Python", "LLMs", "AWS"],
    "seniority": "Senior",
    "domain": "AI/ML",
    "tech_stack": ["Python", "PyTorch", "AWS"],
    "urgency_signals": ["immediate joiner", "urgent hiring"]
  },
  "opportunity_score": 88,              // updated score
  "metadata": {
    "confidence": 0.91,
    "cross_validated": true,
    "gaps_filled": 3,
    "analyzed_at": "2026-03-12T11:00:00Z"
  }
}
```

---

### Stage 3 — Opportunity API

**`POST /api/v1/opportunity/analyze`** (called by ERP when prospect converts to opportunity)

```json
// Request
{
  "prospect_id": "erp-prospect-001",   // required — links to Stage 2 data
  "opportunity_id": "erp-opp-001",     // ERP's opportunity ID
  "region_scope": ["SEA", "APAC"]      // optional — limit similarity search scope
}

// Response
{
  "report_id": "uuid",
  "opportunity_id": "erp-opp-001",
  "status": "completed",
  "opportunity_summary": { ... },       // merged lead + prospect intelligence
  "similar_leads": [
    {
      "lead_id": "erp-lead-045",
      "company": "FinTech Corp",
      "match_score": 0.91,
      "match_reasons": ["Same industry", "Similar JD", "Same region"],
      "status": "prospect",
      "region": "Singapore"
    }
  ],
  "similar_prospects": [ ... ],
  "rag_queries_used": [
    "FinTech companies 200-500 employees Southeast Asia AI hiring",
    "Python AWS LLM stack companies similar requirements"
  ],
  "market_insights": {
    "pattern": "FinTech companies in SEA are actively hiring AI engineers",
    "avg_deal_size_similar": "mid-market",
    "recommended_outreach": "Lead with AI cost reduction ROI case study"
  },
  "metadata": {
    "similar_leads_found": 5,
    "rag_collections_searched": ["lead_profiles", "jd_embeddings", "company_profiles"],
    "analyzed_at": "2026-03-12T12:00:00Z"
  }
}
```

---

### Shared Endpoints

- `GET /api/v1/lead/{report_id}` — retrieve lead report
- `GET /api/v1/prospect/{report_id}` — retrieve prospect report
- `GET /api/v1/opportunity/{report_id}` — retrieve opportunity report
- `GET /api/v1/health` — service health check

---

## 8. Data Flow Across Stages

```
Stage 1 — Lead
═══════════════
ERP → POST /lead/analyze
        │
        ├── InputResolver (domain from email, validate URL)
        ├── Cache check (PostgreSQL TTL 7 days)
        ├── [Parallel] 4 Agents + RAG Pipeline
        ├── Signal Scoring Engine
        ├── Store in PostgreSQL (full report)
        └── Store embeddings in Milvus (lead_profiles, company_profiles)
              │
              └── Response → ERP + report_id stored in ERP


Stage 2 — Prospect
═══════════════════
ERP → POST /prospect/analyze  {lead_id, new data...}
        │
        ├── Load Stage 1 report from PostgreSQL (by lead_id)
        ├── Gap Analyzer (which fields are missing/low confidence?)
        ├── JD Analyzer Agent (if JD provided)
        ├── Selective enrichment (only run agents for low-confidence categories)
        ├── Cross-validate with new URLs/LinkedIn
        ├── Update PostgreSQL (merge enriched fields)
        └── Update Milvus (prospect_profiles, jd_embeddings)
              │
              └── Response → ERP


Stage 3 — Opportunity
══════════════════════
ERP → POST /opportunity/analyze  {prospect_id}
        │
        ├── Load full Lead + Prospect data from PostgreSQL
        ├── Opportunity Matcher Agent:
        │       ├── Auto-generate RAG queries from profile
        │       └── Query Milvus (lead_profiles, prospect_profiles, jd_embeddings, company_profiles)
        ├── Score and rank similar leads
        ├── Generate market insight summary via Claude
        └── Store opportunity report in PostgreSQL
              │
              └── Response → ERP
```

---

## 9. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| API Framework | FastAPI + uvicorn | REST API, async support |
| Agent Orchestration | LangGraph | Stateful multi-agent workflow graphs |
| AI Model (primary) | gpt-4o (OpenAI SDK) | Complex agent reasoning, structured output |
| AI Model (fast) | gpt-4o-mini (OpenAI SDK) | Gap analysis, JD parsing, query generation |
| Embeddings | BAAI/bge-m3 (self-hosted) | Milvus vectorization — 1024 dims, 8192 token limit, 100+ language support, dense + sparse + multi-vector retrieval |
| Primary Search | Perplexity Sonar API | Real-time web intelligence |
| Fallback Search | Tavily API | Structured search fallback |
| Scraping | Firecrawl v1 | Direct website scraping |
| Relational DB | PostgreSQL + SQLAlchemy | Reports, cache, job tracking |
| Vector DB | Milvus | RAG + opportunity matching |
| Embeddings | claude or openai embeddings | Vectorization |
| Cache | Redis | Hot result cache |
| Task Queue | Celery + Redis | Async background jobs (Phase 2+) |
| DB Migrations | Alembic | Schema version control |
| Frontend | React 19 (Vite) + React Query + Tailwind | Sales rep UI |
| Containerization | Docker + docker-compose | Local + production parity |

---

## 10. Signal Scoring Model

| Signal | Weight | Source |
|---|---|---|
| Recent funding round | +30 | Company Research Agent |
| CRM/sales tool job opening | +25 | Signal Detection Agent |
| Hiring spree (5+ open roles) | +20 | Signal Detection Agent |
| Tech stack matches our offering | +20 | JD Analyzer Agent |
| Office expansion / acquisition | +15 | Company Research Agent |
| High JD urgency signals | +15 | JD Analyzer Agent |
| Outdated tech stack detected | +10 | Company Research Agent |
| C-suite change in last 6 months | +10 | Decision Hierarchy Agent |

Max score: 145 → normalized to 0–100 in the response as `opportunity_score`.

---

## 11. Implementation Phases

### Phase 1 — Refactor + Lead Stage Complete
- [ ] Restructure existing code to clean architecture folders
- [ ] Implement domain entities and interfaces
- [ ] Wire existing agents into `application/agents/`
- [ ] Implement full Lead orchestrator (all 4 agents parallel)
- [ ] Complete all 8-category output schemas
- [ ] `POST /api/v1/lead/analyze` fully functional

### Phase 2 — Prospect Stage
- [ ] Gap Analyzer pipeline
- [ ] JD Analyzer Agent
- [ ] Prospect orchestrator (selective enrichment)
- [ ] Set up Milvus + RAG pipeline
- [ ] `POST /api/v1/prospect/analyze` fully functional
- [ ] React frontend: Lead form + Prospect enrichment view

### Phase 3 — Opportunity Stage
- [ ] Auto-query generation logic
- [ ] Opportunity Matcher Agent
- [ ] Multi-collection Milvus search
- [ ] Market insight generation
- [ ] `POST /api/v1/opportunity/analyze` fully functional
- [ ] React frontend: Opportunity dashboard + Similar leads view

### Phase 4 — Scale & Hardening
- [ ] Celery async job queue (long-running enrichment jobs)
- [ ] Redis cache layer
- [ ] Alembic migrations
- [ ] Docker compose (full stack)
- [ ] API key auth / ERP webhook security
- [ ] Rate limiting + retry logic for external tools

---

## 12. Key Design Decisions

1. **Clean Architecture** — Domain layer has zero external dependencies. All infrastructure adapters implement domain interfaces. This means swapping Perplexity for another search tool requires changing only one file in `infrastructure/tools/`.

2. **Progressive enrichment, not re-computation** — Stage 2 loads Stage 1 data and fills gaps. We never re-fetch data we already have. Gap Analyzer determines exactly which agents to re-run.

3. **Hybrid RAG** — Milvus is used for two distinct purposes: (a) engagement history lookup in Stages 1-2, and (b) full semantic similarity search in Stage 3 for opportunity matching.

4. **Auto-query generation** — Stage 3 does not rely on human-written queries. The Opportunity Matcher Agent constructs queries programmatically from the enriched lead/prospect profile, enabling fully automated similar-lead discovery.

5. **ERP-agnostic** — The 3 APIs receive `lead_id`, `prospect_id`, `opportunity_id` as ERP-provided identifiers. The intelligence engine stores these IDs and cross-references them, but has no knowledge of the ERP's internal data model.
