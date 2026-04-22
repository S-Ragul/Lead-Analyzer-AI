# AI Sales Intelligence Engine — Project Plan

## What We Are Building

A standalone **AI-driven Sales Intelligence API** that accepts lead/prospect details, runs a multi-agent enrichment pipeline, and returns structured JSON intelligence across **8 categories**. Results are persisted by job ID for shareability. A React frontend allows sales reps to submit leads and view enriched intelligence dashboards.

> No ERP integration. Pure API-first design. Output is always structured JSON.

---

## Architecture

```
API Request (lead/prospect details)
            ↓
    FastAPI Gateway
            ↓
    Orchestrator
            ↓
    Tool Router (Perplexity → Tavily → Firecrawl)  ← deterministic fallback
            ↓
 ┌─────────────────────────────────────────────────────┐
 │  Company Research  │  Prospect Profile  │  Signal    │
 │  Agent (1,3,6)     │  Agent (2,8)       │  Detection │
 │                    │                    │  Agent (4) │
 │             Decision Hierarchy Agent (5)            │
 └─────────────────────────────────────────────────────┘
            ↓
    Signal Scoring Engine
            ↓
    RAG Pipeline (Milvus) ← engagement history only (category 7)
            ↓
    PostgreSQL (structured results + cache)
            ↓
    Structured JSON Response — 8 categories
            ↓
    React Frontend (Vite + React Query + Tailwind)
```

### Architecture Pattern: Hybrid RAG + Multi-Agent

- **Multi-Agent** — 4 controlled agents handle categories 1–6, 8 via live external research
- **RAG** — Milvus vector DB handles category 7 (engagement history) from internal documents
- Each agent follows: `Input → Tool Calls → Claude LLM → Structured JSON`
- No autonomous loops — deterministic, controlled execution

---

## 8 Output Categories

| # | Category | Agent | Source |
|---|---|---|---|
| 1 | Company Information | Company Research Agent | External (Perplexity/Tavily/Firecrawl) |
| 2 | Prospect Profile | Prospect Profile Agent | External |
| 3 | Recent Company Activity | Company Research Agent | External |
| 4 | Buying Signals & Pain Points | Signal Detection Agent | External |
| 5 | Decision-Making Structure | Decision Hierarchy Agent | External |
| 6 | Competitive & Industry Context | Company Research Agent | External |
| 7 | Engagement History | RAG Pipeline | Internal (Milvus vector DB) |
| 8 | Personal Interests & Motivations | Prospect Profile Agent | External |

---

## Tool Stack

| Layer | Technology |
|---|---|
| API Framework | FastAPI + uvicorn |
| AI Model | Claude (claude-sonnet-4-6) via Anthropic SDK |
| Search | Perplexity Sonar API |
| Search (fallback) | Tavily API |
| Scraping (fallback) | Firecrawl v1 |
| Relational DB | PostgreSQL + SQLAlchemy |
| Vector DB | Milvus (for RAG) |
| Cache | Redis |
| Task Queue | Celery |
| Frontend | React 19 (Vite) + React Router + React Query + Tailwind CSS |

---

## Tool Router — Deterministic Fallback

```
Try Perplexity → if confidence < 0.7 → Try Tavily → if confidence < 0.5 → Try Firecrawl
```

Confidence is scored by checking how many key business fields appear in the returned content (industry, employee count, revenue, products, funding, etc.).

---

## Signal Scoring Model (Category 4)

| Signal | Weight |
|---|---|
| Funding round detected | +30 |
| CRM/sales tool job opening | +25 |
| Hiring spree | +20 |
| Office expansion / acquisition | +15 |
| Outdated tech stack signals | +10 |

Score is included in the API response as `opportunity_score`.

---

## RAG Strategy (Category 7 — Engagement History)

```
Ingest: Documents (call transcripts, emails, meeting notes)
        → Embed (Claude / OpenAI embeddings)
        → Store in Milvus

Query:  Retrieve Top-K relevant docs by lead/company
        → Send to Claude
        → Summarize engagement context
        → Return as engagement_history in response
```

---

## API Contract

### Input (`POST /api/analyze`)

```json
{
  "company_url": "https://stripe.com",       // optional
  "contact_email": "john@stripe.com",        // optional
  "company_name": "Stripe",                  // optional
  "prospect_name": "John Smith",             // optional
  "job_title": "VP of Engineering"           // optional
}
```

At least one of `company_url`, `contact_email`, or `company_name` is required.

### Output

```json
{
  "job_id": "uuid",
  "status": "completed",
  "company": { ... },           // category 1
  "recent_activity": { ... },   // category 3
  "competitive_context": { ... },// category 6
  "prospect": { ... },          // category 2
  "personal_interests": { ... },// category 8
  "buying_signals": { ... },    // category 4
  "opportunity_score": 75,      // derived from signal scoring
  "decision_hierarchy": { ... },// category 5
  "engagement_history": { ... },// category 7 (RAG)
  "metadata": {
    "sources_used": ["perplexity", "tavily"],
    "confidence": 0.85,
    "cached": false,
    "analyzed_at": "2026-03-12T10:00:00Z"
  }
}
```

### Other Endpoints
- `GET /api/analyze/{job_id}` — retrieve persisted result by ID (shareable)

---

## Frontend

**Stack:** React 19 (Vite) + React Router + React Query + Tailwind CSS

**Routes:**
- `/` — Input form (new analysis)
- `/results/:id` — Results dashboard (shareable by job ID)
- `/history` — Past analyses list *(Phase 3)*

**Results Dashboard Layout:**
- Header: Prospect name, company, role, opportunity score badge
- Tabs / accordion for each of the 8 categories
- Buying signals with color-coded score indicators
- Decision hierarchy as a list/tree
- Engagement history as a timeline

---

## Memory & Storage

**PostgreSQL** — `analysis_jobs` table:
- Stores input, full result JSON, status, sources used, confidence, timestamps
- TTL-based cache (default 7 days) — re-uses result for same domain within TTL

**Milvus** — Vector collections:
- Website chunks, meeting transcripts, AI summaries
- Used exclusively for engagement history RAG (category 7)

**Redis** — Cache layer for hot results *(Phase 3)*

---

## Implementation Phases

### Phase 1 — MVP (Current Focus)
- [x] FastAPI app, config, CORS
- [x] Input schema with validation
- [x] Tool Router (Perplexity → Tavily → Firecrawl)
- [x] Company Research Agent (category 1 only)
- [x] PostgreSQL persistence + TTL caching
- [x] `POST /api/analyze` + `GET /api/analyze/{id}`
- [ ] Expand Company Research Agent → add categories 3 and 6
- [ ] Build Signal Detection Agent (category 4) + scoring engine
- [ ] Expand output schema to all supported categories
- [ ] Build React frontend:
  - [ ] Install React Router, React Query, Tailwind
  - [ ] Input form (`/`)
  - [ ] Results page (`/results/:id`) — Company Info + Buying Signals
  - [ ] Loading state while agents run

### Phase 2 — Full Intelligence
- [ ] Build Prospect Profile Agent (categories 2, 8)
- [ ] Build Decision Hierarchy Agent (category 5)
- [ ] Set up Milvus + RAG pipeline (category 7)
- [ ] Wire all 4 agents into orchestrator (parallel execution)
- [ ] Full output schema (all 8 categories)
- [ ] Full 8-category results dashboard in React

### Phase 3 — Scale & Polish
- [ ] Add Celery for async background job processing
- [ ] Add Redis cache layer
- [ ] `/history` page (past analyses list)
- [ ] Market expansion output
- [ ] Visual lead scoring display
- [ ] Alembic migrations for DB schema management

---

## Current File Structure

```
ai_analyzer/
├── CLAUDE.md                        # Architecture & project instructions
├── PROJECT_PLAN.md                  # This file
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   └── app/
│       ├── main.py                  # FastAPI app entry point
│       ├── config.py                # Pydantic settings (.env)
│       ├── agents/
│       │   └── company_research.py  # ✅ Agent 1 (category 1 only)
│       ├── api/routes/
│       │   └── analyze.py           # ✅ POST + GET /api/analyze
│       ├── models/
│       │   └── db_models.py         # ✅ AnalysisJob SQLAlchemy model
│       ├── orchestrator/
│       │   ├── input_resolver.py    # ✅ Parses domain from URL/email
│       │   ├── orchestrator.py      # ✅ Cache check → agents → save
│       │   └── tool_router.py       # ✅ Perplexity → Tavily → Firecrawl
│       ├── schemas/
│       │   ├── input.py             # ✅ AnalyzeRequest
│       │   └── output.py            # ⚠️  Partial — category 1 only
│       ├── memory/
│       │   └── cache.py             # ✅ PostgreSQL TTL cache
│       └── tools/
│           ├── perplexity.py        # ✅ Perplexity Sonar API
│           ├── tavily.py            # ✅ Tavily search API
│           └── firecrawl.py         # ✅ Firecrawl scrape API
└── frontend/
    ├── package.json                 # ⚠️  Missing: React Router, React Query, Tailwind
    └── src/
        └── App.jsx                  # ❌ Default Vite scaffold — not built yet
```

---

## How to Run (Current State)

```bash
# Backend
cd backend
pip install -r requirements.txt
cp .env.example .env          # fill in API keys
uvicorn app.main:app --reload

# Test
curl -X POST http://localhost:8001/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"company_name": "Stripe"}'

# Frontend (scaffold only)
cd frontend
npm install
npm run dev
```
