# Analyzer AI — 3-Stage Sales Intelligence Engine

An AI-powered sales intelligence engine that turns a minimal ERP-provided
input (an email, URL, or company name) into a fully-enriched sales report,
and progressively deepens that report as the record advances through the
**Lead → Prospect → Opportunity** lifecycle.

It combines a **multi-agent LangGraph orchestrator**, a **deterministic tool
router** (Perplexity → Tavily → Firecrawl fallback chain), and a **hybrid
RAG layer** (Milvus + self-hosted BAAI/bge-m3) behind a FastAPI service.

---

## What It Does

The engine exposes **three REST endpoints**, each mapped to a stage in the
ERP funnel. Data enriched in an earlier stage is never re-fetched in a
later one.

| Stage | Endpoint | Trigger | Behaviour |
|---|---|---|---|
| **Lead** | `POST /api/v1/lead/analyze` | Lead created in ERP | Runs 4 research agents in parallel, produces an 8-category intelligence report, caches for 7 days |
| **Prospect** | `POST /api/v1/prospect/analyze` | Lead → Prospect conversion | Loads Stage 1, gap-analyses, re-runs only missing categories, parses the job description |
| **Opportunity** | `POST /api/v1/opportunity/analyze` | Prospect → Opportunity conversion | Auto-generates RAG queries, searches 5 Milvus collections, ranks similar leads, produces market insights |

Every report includes an **Opportunity Score (0–100)** derived from weighted
buying signals — recent funding, hiring spree, tech-stack match, JD urgency,
C-suite changes, etc.

### The 8 Intelligence Categories

1. Company Info
2. Prospect Profile
3. Recent Activity
4. Buying Signals & Pain Points
5. Decision-Making Structure
6. Competitive Context
7. Engagement History *(RAG over internal transcripts/emails)*
8. Personal Interests

---

## Architecture

Clean Architecture (onion model) — inner layers never import from outer
layers. Swapping a tool (e.g. Perplexity → another search API) is a
one-file change.

```
src/
├── domain/          # Entities, value objects, abstract interfaces (ports)
├── application/     # Use cases, LangGraph orchestrators, agents, pipelines
├── infrastructure/  # Adapters: PostgreSQL, Milvus, Redis, OpenAI, Perplexity, Tavily, Firecrawl
└── presentation/    # FastAPI routes + Pydantic schemas
```

### Agent Orchestration (LangGraph)

All three stages are typed state graphs over a shared `AgentState`.

```
Stage 1 (Lead):
  input_resolver → cache_check → [PARALLEL: 4 agents] → rag_pipeline → signal_scoring → persist

Stage 2 (Prospect):
  load_lead_context → gap_analyzer → jd_analyzer → [conditional agents] → cross_validate → signal_scoring → persist

Stage 3 (Opportunity):
  load_full_context → query_generator → rag_search → opportunity_matcher → market_insight → persist
```

### Tool Router — Deterministic Fallback

```
Perplexity Sonar → confidence ≥ 0.7 → use
                 → confidence < 0.7 → Tavily
                                    → confidence ≥ 0.5 → use
                                    → confidence < 0.5 → Firecrawl → merge
```

Confidence = ratio of key business fields populated (industry, employee
count, revenue, funding, products, …).

### Hybrid RAG — Milvus Collections

| Collection | Contents | Chunking |
|---|---|---|
| `lead_profiles` | 8-category intelligence reports | Category-based |
| `prospect_profiles` | Enriched prospect reports + JD analysis | Category-based |
| `jd_embeddings` | Job Description text | Section-based |
| `engagement_docs` | Transcripts, emails, meeting notes | Sliding window (400 / 80 overlap) |
| `company_profiles` | Scraped website content | Heading-based (600 / 80 overlap) |

**Embedding model:** `BAAI/bge-m3` (self-hosted) — 1024 dims, 8192-token
limit, multilingual, dense + sparse + multi-vector.

### Storage Split

| Store | Role |
|---|---|
| **PostgreSQL** | Source of truth — full intelligence report JSON (JSONB), job status, lead↔prospect↔opportunity relational links, 7-day TTL domain cache |
| **Milvus** | Vector search only — embeddings + small metadata for pre-filtering |
| **Redis** | Hot result cache + Celery task broker |

---

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI + uvicorn |
| Agent Orchestration | LangGraph |
| LLM (primary) | gpt-4o |
| LLM (fast/cheap) | gpt-4o-mini |
| Embeddings | BAAI/bge-m3 (self-hosted) |
| Search | Perplexity Sonar → Tavily → Firecrawl v1 |
| Relational DB | PostgreSQL 16 + SQLAlchemy 2 (async) + Alembic |
| Vector DB | Milvus 2.4 |
| Cache / Queue | Redis 7 + Celery |
| Frontend | React 19 (Vite) + React Query + Tailwind |
| Containers | Docker + docker-compose |

---

## Setup

### Prerequisites

- **Python 3.11+**
- **Node 18+** (for the frontend)
- **Docker + docker-compose** (recommended — brings up PostgreSQL, Redis, Milvus, bge-m3)
- API keys for **OpenAI**, **Perplexity**, **Tavily**, **Firecrawl**

### 1. Clone & configure environment

```bash
git clone <repo-url> analyzer_ai
cd analyzer_ai

# Copy the example and fill in your keys
cp .env.example .env
# Then edit .env — see "Environment Variables" below
```

### 2. Option A — Docker (full stack, easiest)

```bash
docker-compose -f docker/docker-compose.yml up
```

This starts, in the correct order:

`postgres` + `redis` + `etcd` + `minio` → `milvus` → `backend` → `worker` → `frontend`

- Backend:  http://localhost:8000
- Frontend: http://localhost:80
- Milvus:   localhost:19530
- Postgres: localhost:5433

### 2. Option B — Local development

```bash
# Backend
pip install -e ".[dev]"
alembic upgrade head
uvicorn src.presentation.main:app --reload

# Celery worker (required — API returns 202, pipeline runs in the worker)
celery -A src.infrastructure.queue.celery_app worker --concurrency=2

# Frontend
cd frontend
npm install
npm run dev
```

Bring up **only the data services** via Docker if you prefer running the
app natively:

```bash
docker-compose -f docker/docker-compose.yml up postgres redis milvus etcd minio bge-m3
```

### 3. Environment Variables

```env
# External APIs
OPENAI_API_KEY=
PERPLEXITY_API_KEY=
TAVILY_API_KEY=
FIRECRAWL_API_KEY=

# Databases & Cache
DATABASE_URL=postgresql+asyncpg://sales:sales@localhost:5433/sales_intel
REDIS_URL=redis://localhost:6379/0
MILVUS_HOST=localhost
MILVUS_PORT=19530

# Embeddings
BGE_M3_HOST=http://localhost:8080
BGE_M3_EMBEDDING_DIM=1024

# App Config
CACHE_TTL_DAYS=7
LOG_LEVEL=INFO
ENVIRONMENT=development
```

> **Important:** `DATABASE_URL` must use the `postgresql+asyncpg://` prefix
> — plain `postgresql://` will not work with SQLAlchemy asyncio mode.

---

## API Quick Reference

### Stage 1 — Analyse a Lead

```bash
curl -X POST http://localhost:8000/api/v1/lead/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "lead_id": "ERP-LEAD-123",
    "contact_email": "jane@acme.com"
  }'
```

Minimum one of: `company_url`, `contact_email`, `linkedin_url`,
`company_name`. Domain is resolved from email if URL is absent.

### Stage 2 — Enrich to Prospect

```bash
curl -X POST http://localhost:8000/api/v1/prospect/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "lead_id": "ERP-LEAD-123",
    "prospect_id": "ERP-PROSPECT-456",
    "prospect_name": "Jane Doe",
    "job_description": "..."
  }'
```

Stage 2 requires Stage 1 completed. Gap Analyzer ensures only missing
categories are re-run.

### Stage 3 — Opportunity Analysis

```bash
curl -X POST http://localhost:8000/api/v1/opportunity/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "prospect_id": "ERP-PROSPECT-456",
    "opportunity_id": "ERP-OPP-789"
  }'
```

Auto-generates its own RAG queries — do not supply them.

All three endpoints return **202 Accepted** immediately with a `job_id`.
Poll `GET /api/v1/jobs/{job_id}` to retrieve the report.

---

## Opportunity Score

Weighted buying-signal sum, normalised to 0–100:

| Signal | Weight |
|---|---|
| Recent funding round | +30 |
| CRM / sales-tool job opening | +25 |
| Hiring spree (5+ open roles) | +20 |
| Tech stack matches our offering | +20 |
| Office expansion / acquisition | +15 |
| High JD urgency signals | +15 |
| Outdated tech stack | +10 |
| C-suite change in last 6 months | +10 |

Max raw = 145 → scaled to 100.

---

## Testing

```bash
pytest tests/unit/               # Unit tests
pytest tests/integration/        # Integration tests (requires services up)
pytest tests/unit/application/test_company_research_agent.py   # Single file
```

---

## Project Layout

```
analyzer_ai/
├── src/
│   ├── domain/
│   ├── application/
│   │   ├── agents/            # Company Research, Prospect Profile, Signal Detection, …
│   │   ├── orchestrators/     # LangGraph state graphs per stage
│   │   ├── pipelines/         # tool_router, gap_analyzer, rag_pipeline, signal_scoring
│   │   └── use_cases/
│   ├── infrastructure/
│   │   ├── db/postgres/       # SQLAlchemy models, repositories, migrations
│   │   ├── vector_db/milvus/  # Client + 5 collection schemas
│   │   ├── embeddings/        # bge-m3 client
│   │   ├── tools/             # Perplexity, Tavily, Firecrawl adapters
│   │   ├── llm/               # OpenAI client wrappers
│   │   └── queue/             # Celery app
│   └── presentation/
│       ├── api/v1/            # FastAPI routers
│       ├── schemas/           # Pydantic request/response
│       ├── config.py          # pydantic-settings
│       ├── dependencies.py    # DI composition root
│       └── main.py            # FastAPI app + lifespan
├── frontend/                  # React 19 + Vite + Tailwind
├── tests/
│   ├── unit/
│   └── integration/
├── docker/
│   ├── docker-compose.yml
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   └── Dockerfile.embeddings
├── alembic.ini
├── pyproject.toml
└── .env.example
```

---

## Frontend Routes

| Route | Component | Purpose |
|---|---|---|
| `/` | `LeadForm` | Stage 1 input form |
| `/results/lead/:id` | `LeadReport` | Stage 1 dashboard |
| `/leads` | `LeadsDashboard` | Paginated list of analysed leads |
| `/results/prospect/:id` | `ProspectReport` | Stage 2 enriched report + JD analysis |
| `/opportunity/:id` | `OpportunityDashboard` | Stage 3 similar leads + market insights |

---

## Key Design Rules

1. **Domain layer has zero infrastructure imports.** SQLAlchemy or OpenAI
   SDK in `domain/` is an architecture violation.
2. **Stage 2 never re-runs agents for categories above the confidence
   threshold.** `gap_analyzer.py` is authoritative.
3. **Stage 3 auto-generates its own RAG queries.** Do not accept
   user-provided queries in the opportunity endpoint.
4. **ERP IDs (`lead_id`, `prospect_id`, `opportunity_id`) are always
   ERP-provided.** This engine stores them, never generates them.
5. **PostgreSQL is the source of truth for the full report.** Milvus
   holds only embeddings + metadata.
6. **Celery is mandatory** — API returns 202 immediately, pipelines run
   in the worker.
7. **Stage 2 needs Stage 1 completed; Stage 3 needs Stage 2 completed.**
   Missing precedents return 404.
8. **Redis cache is invalidated after Stage 2** so the next lead fetch
   for that domain returns fresh data.

For the full request lifecycle, see **`FLOW.md`**.
For the implementation roadmap, see **`IMPLEMENTATION_PLAN.md`**.
For the architecture rationale, see **`ARCHITECTURE_PLAN.md`**.

---

## License

Internal project — all rights reserved.
