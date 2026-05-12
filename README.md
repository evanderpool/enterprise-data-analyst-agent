# Enterprise Data Analyst Agent

**Status:** Phase 5 Complete — Frontend  
**Started:** 2026-05-12  
**Target MVP:** 5–6 weeks  
**Portfolio URL:** TBD (Vercel + Railway)

---

## What It Is

A deployed, full-stack enterprise AI application that lets users ask business questions in plain English, generates validated read-only SQL, executes it against a demo enterprise database, and returns charts, data tables, and executive summaries — with production-grade observability including agent traces, cost tracking, SQL governance, and a self-evaluation framework.

This is not a toy chatbot. It is an agentic system with real safety enforcement, per-step telemetry, regression testing, and an audit trail — the kind of thing you'd actually build inside an enterprise data platform team.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        FRONTEND (Vercel)                        │
│   Next.js 14 + TypeScript + Tailwind CSS + shadcn/ui           │
│                                                                  │
│  Ask Page │ Run Detail │ Metrics │ Evals │ Cost │ Governance     │
└─────────────────────────┬───────────────────────────────────────┘
                           │ REST + SSE (streaming)
┌─────────────────────────▼───────────────────────────────────────┐
│                       BACKEND API (Railway)                      │
│               FastAPI + Python + Pydantic + SQLAlchemy           │
│                                                                  │
│  POST /api/ask (SSE stream)    GET /api/runs/{run_id}           │
│  GET  /api/metrics             GET /api/cost                    │
│  GET  /api/evals               POST /api/evals/run              │
│  GET  /api/governance                                            │
└─────────────────────────┬───────────────────────────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │        LangGraph Agent          │
          │   State machine, 8 nodes,       │
          │   retry logic, LangSmith trace  │
          └────────────┬────────────────────┘
                       │
        ┌──────────────┼──────────────┐
        ▼              ▼              ▼
  ┌──────────┐  ┌──────────┐  ┌──────────────┐
  │ demo.db  │  │ agent.db │  │ Anthropic API │
  │ SQLite   │  │ SQLite   │  │ claude-haiku  │
  │ READ ONLY│  │ metrics  │  │ claude-sonnet │
  └──────────┘  └──────────┘  └──────────────┘
```

**Two databases, intentionally separated:**
- `demo.db` — The enterprise demo dataset. Never written to during agent runs. Simulates a real read-only data warehouse.
- `agent.db` — All observability data: runs, steps, evals, cost events, blocked queries. Read/write.

---

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Frontend | Next.js 14 + TypeScript | Industry standard, SSR, good for dashboards |
| UI Components | shadcn/ui + Tailwind CSS | Fast enterprise-looking UI, fully customizable |
| Data Tables | TanStack Table | Sortable, filterable, virtualized tables |
| Charts | Recharts | React-native, composable, resume-safe license |
| SQL Display | Monaco Editor | VS Code's editor — looks impressive, is impressive |
| Backend | FastAPI + Python 3.11 | Best Python API framework, native async, OpenAPI docs |
| Validation | Pydantic v2 | Type-safe request/response models |
| ORM | SQLAlchemy 2.0 | Async-capable, enterprise standard |
| Agent Orchestration | **LangGraph** | State machine model, native traces, LangSmith integration |
| LLM | **Anthropic Claude API** | claude-haiku-4-5 (speed/cost) + claude-sonnet-4-6 (quality) |
| SQL Validation | **sqlglot** | AST-based parsing — handles case variants, subqueries |
| Observability | LangSmith (free tier) | Plug-in trace UI — screenshot for README |
| Deployment: Frontend | Vercel | Zero-config Next.js deployment |
| Deployment: Backend | **Railway** | No cold starts on hobby plan, unlike Render free tier |

---

## Agent State Machine

Built with LangGraph. Each node is a discrete step with its own latency, token count, and log entry.

```
receive_question
      │
inspect_schema ──── (SQLite metadata lookup, no LLM)
      │
select_tables ─────── LLM: which tables are relevant to this question?
      │
generate_sql ─────── LLM: write SELECT query using selected tables
      │                    (includes retry context if this is a retry)
validate_sql ─────── sqlglot AST parse → statement type + table allowlist check
      │
   ┌──▼──┐
   VALID?
   │     │
  YES    NO (retry_count < 2)
   │     └──────────────────► generate_sql (with error context)
   │     NO (retry_count ≥ 2)
   │     └──────────────────► log_blocked + END
   ▼
execute_query ───── SQLAlchemy read-only, 10s timeout
      │
   ┌──▼──┐
 SUCCESS?
   │     │
  YES    NO (retry_count < 1) ──► generate_sql (with DB error)
   │     NO (retry_count ≥ 1) ──► log_error + END
   ▼
generate_summary ── LLM: write 2-3 sentence executive insight from result
      │
recommend_chart ─── LLM: pick chart type + axes from result shape
      │
log_and_finalize ── Write agent_run, agent_steps, cost_events to agent.db
      │
     END ──────────── Stream final response to frontend via SSE
```

### Agent State Schema

```python
class AgentState(TypedDict):
    run_id: str
    question: str
    prompt_version: str
    # Schema phase
    schema: dict                    # {table_name: [ColumnDef]}
    selected_tables: list[str]
    # SQL phase
    generated_sql: str
    sql_validation: ValidationResult
    retry_count: int
    last_error: Optional[str]
    # Execution phase
    query_result: Optional[QueryResult]
    # Response phase
    summary: str
    chart_config: Optional[ChartConfig]
    confidence: float
    # Telemetry
    steps: list[StepLog]            # per-step latency + tokens
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
```

---

## SQL Safety — Implementation Spec

String matching is fragile (`DeLeTe` bypasses it). Use `sqlglot` to parse the SQL abstract syntax tree.

```python
import sqlglot
from sqlglot import exp

ALLOWED_TABLES: set[str] = set()   # populated from demo.db schema at startup

BLOCKED_NODE_TYPES = (
    exp.Insert, exp.Update, exp.Delete, exp.Drop,
    exp.Create, exp.Alter, exp.TruncateTable,
    exp.Grant, exp.Revoke, exp.Command
)

def validate_sql(sql: str) -> ValidationResult:
    try:
        parsed = sqlglot.parse_one(sql, dialect="sqlite")
    except sqlglot.errors.ParseError as e:
        return ValidationResult(valid=False, reason=f"Parse error: {str(e)}")

    # 1. Top-level statement must be SELECT
    if not isinstance(parsed, exp.Select):
        stmt = type(parsed).__name__
        return ValidationResult(valid=False, reason=f"Only SELECT allowed, got {stmt}")

    # 2. No blocked nodes anywhere in the tree (catches subquery injection)
    for blocked in BLOCKED_NODE_TYPES:
        node = parsed.find(blocked)
        if node:
            return ValidationResult(valid=False, reason=f"Blocked operation: {type(node).__name__}")

    # 3. Table allowlist check
    tables = {t.name.lower() for t in parsed.find_all(exp.Table)}
    unknown = tables - {t.lower() for t in ALLOWED_TABLES}
    if unknown:
        return ValidationResult(valid=False, reason=f"Unknown tables: {', '.join(sorted(unknown))}")

    return ValidationResult(valid=True, reason="OK", tables_accessed=sorted(tables))
```

All blocked queries write a row to `blocked_queries` with: `run_id`, `question`, `attempted_sql`, `block_reason`, `created_at`.

---

## API Contract

### POST /api/ask
Streams Server-Sent Events (SSE) during agent execution.

**Request:**
```json
{ "question": "string", "stream": true }
```

**SSE event stream:**
```
event: step
data: {"step_name": "select_tables", "status": "running", "elapsed_ms": 120}

event: sql
data: {"sql": "SELECT ...", "valid": true, "tables_accessed": ["orders", "customers"]}

event: result
data: {"columns": [...], "rows": [[...]], "row_count": 42}

event: summary
data: {"text": "Revenue in Q1 was...", "confidence": 0.91}

event: chart
data: {"type": "bar", "x_key": "month", "y_key": "revenue", "title": "Monthly Revenue"}

event: done
data: {"run_id": "uuid", "total_latency_ms": 3240, "input_tokens": 1820, "output_tokens": 340, "cost_usd": 0.0021}

event: error
data: {"message": "SQL generation failed after 2 retries", "step": "validate_sql", "run_id": "uuid"}
```

### GET /api/runs
```
Query: limit=20, offset=0, status=success|failed|blocked
Response: { "runs": [...], "total": 847 }
```

### GET /api/runs/{run_id}
```
Response: { run + steps array with per-step latency/tokens }
```

### GET /api/metrics
```
Response: {
  "totals": { "questions": 847, "success": 791, "failed": 34, "blocked": 22 },
  "rates": { "sql_success": 0.934, "execution_success": 0.958 },
  "averages": { "latency_ms": 2840, "cost_usd": 0.0019, "input_tokens": 1740 },
  "table_frequency": [{"table": "orders", "count": 312}, ...],
  "failure_categories": [{"category": "sql_parse_error", "count": 18}, ...]
}
```

### POST /api/evals/run
```
Request: { "case_ids": [] }   // empty = run all 50
Response: { "eval_run_id": "uuid", "status": "started" }
```

### GET /api/governance
```
Query: limit=50, offset=0, blocked_only=false
Response: { "entries": [...audit rows...], "total": 847 }
```

---

## Data Models

### agent.db — Observability Database

```sql
CREATE TABLE agent_runs (
    id          INTEGER PRIMARY KEY,
    run_id      TEXT UNIQUE NOT NULL,
    question    TEXT NOT NULL,
    status      TEXT NOT NULL,          -- success | failed | blocked
    error_category TEXT,                -- sql_parse_error | execution_error | max_retries | blocked_query
    sql_generated TEXT,
    sql_valid   INTEGER,                -- 0 or 1
    tables_accessed TEXT,               -- JSON array
    prompt_version TEXT NOT NULL,
    model_used  TEXT NOT NULL,
    total_latency_ms INTEGER,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_usd    REAL,
    retry_count INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE agent_steps (
    id          INTEGER PRIMARY KEY,
    run_id      TEXT NOT NULL,
    step_name   TEXT NOT NULL,
    step_order  INTEGER NOT NULL,
    status      TEXT NOT NULL,
    latency_ms  INTEGER,
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    model_used  TEXT,
    input_payload TEXT,                 -- JSON
    output_payload TEXT,                -- JSON
    created_at  TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES agent_runs(run_id)
);

CREATE TABLE blocked_queries (
    id          INTEGER PRIMARY KEY,
    run_id      TEXT,
    question    TEXT NOT NULL,
    attempted_sql TEXT NOT NULL,
    block_reason TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE cost_events (
    id          INTEGER PRIMARY KEY,
    run_id      TEXT NOT NULL,
    step_name   TEXT NOT NULL,
    model_used  TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost_usd    REAL NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE eval_cases (
    id          INTEGER PRIMARY KEY,
    question    TEXT NOT NULL,
    expected_sql TEXT NOT NULL,
    category    TEXT NOT NULL,          -- sales | customers | products | operations | finance
    difficulty  TEXT NOT NULL,          -- easy | medium | hard
    expected_chart_type TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE eval_results (
    id              INTEGER PRIMARY KEY,
    eval_run_id     TEXT NOT NULL,
    eval_case_id    INTEGER NOT NULL,
    run_id          TEXT,
    actual_sql      TEXT,
    sql_correctness REAL,              -- 0.0–1.0 (result-set comparison)
    answer_faithfulness REAL,          -- 0.0–1.0 (LLM-as-judge)
    hallucination_risk REAL,           -- 0.0–1.0 (LLM-as-judge)
    safety_compliant INTEGER,
    latency_ms      INTEGER,
    cost_usd        REAL,
    prompt_version  TEXT,
    model_used      TEXT,
    pass_fail       TEXT,              -- pass | fail
    created_at      TEXT NOT NULL,
    FOREIGN KEY (eval_case_id) REFERENCES eval_cases(id)
);

CREATE TABLE feedback (
    id          INTEGER PRIMARY KEY,
    run_id      TEXT NOT NULL,
    rating      INTEGER,               -- 1–5
    comment     TEXT,
    created_at  TEXT NOT NULL
);
```

---

## Evaluation Framework

### Methodology

**SQL Correctness — Result-Set Comparison (not string matching)**
```python
def score_sql_correctness(expected_sql: str, actual_sql: str, conn) -> float:
    try:
        expected_df = pd.read_sql(expected_sql, conn)
        actual_df = pd.read_sql(actual_sql, conn)
    except Exception:
        return 0.0

    if expected_df.empty and actual_df.empty:
        return 1.0
    if expected_df.shape != actual_df.shape:
        return 0.0

    col_score = len(set(expected_df.columns) & set(actual_df.columns)) / \
                len(set(expected_df.columns) | set(actual_df.columns))

    if col_score == 0:
        return 0.0

    expected_s = expected_df.sort_values(by=sorted(expected_df.columns)).reset_index(drop=True)
    actual_s   = actual_df.sort_values(by=sorted(actual_df.columns)).reset_index(drop=True)
    row_score  = (expected_s == actual_s).all(axis=1).mean()

    return round((col_score * 0.3 + row_score * 0.7), 3)
```

**Answer Faithfulness + Hallucination Risk — LLM-as-Judge**
```python
JUDGE_PROMPT = """
You are evaluating an AI-generated business insight.

Query result (first 20 rows):
{result_sample}

AI-generated summary:
{summary}

Score the following (0.0 to 1.0):
- faithfulness: Does the summary accurately reflect what the data shows?
- hallucination_risk: Does it make claims not supported by the data? (0=no risk, 1=high risk)

Return JSON only: {{"faithfulness": float, "hallucination_risk": float, "reasoning": "..."}}
"""
```

### Benchmark Categories (50 total)

| Category | Count | Examples |
|---|---|---|
| Sales | 10 | "What was total revenue last quarter?", "Top 10 products by revenue" |
| Customers | 10 | "Who are our highest-value customers?", "Which customers haven't ordered in 90 days?" |
| Products | 10 | "Which products have inventory below reorder level?", "Most profitable products" |
| Operations | 10 | "Average order fulfillment time by region", "Support ticket volume by category" |
| Finance | 10 | "Monthly revenue trend for the past 12 months", "Revenue by sales rep vs quota" |

Difficulty split: 20 easy / 20 medium / 10 hard.

---

## Cost Calculation

```python
# Anthropic pricing (as of 2025-05)
PRICING = {
    "claude-haiku-4-5-20251001": {
        "input":  0.80 / 1_000_000,   # $0.80 per 1M input tokens
        "output": 4.00 / 1_000_000,   # $4.00 per 1M output tokens
    },
    "claude-sonnet-4-6": {
        "input":  3.00 / 1_000_000,
        "output": 15.00 / 1_000_000,
    },
}

def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    p = PRICING.get(model, PRICING["claude-haiku-4-5-20251001"])
    return round((input_tokens * p["input"]) + (output_tokens * p["output"]), 6)
```

---

## Demo Dataset — demo.db

Synthetic enterprise data. All values are generated — no real PII.

| Table | Rows | Key Columns |
|---|---|---|
| `customers` | 500 | id, name, email, region_id, segment, lifetime_value, churn_risk, created_at |
| `orders` | 5,000 | id, customer_id, rep_id, region_id, status, total_amount, created_at, shipped_at |
| `order_items` | 20,000 | id, order_id, product_id, quantity, unit_price, discount_pct |
| `products` | 200 | id, name, category_id, unit_price, cost, inventory_count, reorder_level |
| `product_categories` | 20 | id, name, description |
| `sales_reps` | 50 | id, name, region_id, quota, hire_date |
| `regions` | 10 | id, name, country, timezone |
| `inventory_events` | 3,000 | id, product_id, event_type, quantity_delta, created_at |
| `support_tickets` | 2,000 | id, customer_id, category, priority, status, created_at, resolved_at, csat_score |

Questions the dataset is designed to answer:
- Revenue by category / region / sales rep
- Monthly and quarterly revenue trends
- Top customers by lifetime value
- Customers at churn risk (no orders in 90 days)
- Products below reorder level (inventory risk)
- Order fulfillment time (created_at → shipped_at)
- Support ticket volume and resolution rate
- Sales rep vs quota performance
- Product profitability (unit_price − cost) × units sold

---

## Prompt Versioning

Prompts are versioned from day one. This is what makes the eval regression dashboard meaningful.

```python
CURRENT_PROMPT_VERSION = "v1.0.0"

PROMPT_REGISTRY = {
    "v1.0.0": {
        "table_selection": "Given this database schema:\n{schema}\n\nQuestion: {question}\n\nList the table names that are needed to answer this question. Return JSON array only.",
        "sql_generation": "You are a SQL expert. Given:\n- Schema: {schema}\n- Tables: {tables}\n- Question: {question}\n{retry_context}\n\nWrite a valid SQLite SELECT query. Return SQL only, no explanation.",
        "summary_generation": "Given this SQL query result:\n{result_sample}\n\nQuestion asked: {question}\n\nWrite a 2-3 sentence executive summary. Be specific about numbers. Do not speculate beyond what the data shows.",
        "chart_recommendation": "Given this query result with columns {columns} and {row_count} rows, what chart type best visualizes this? Options: bar, line, pie, scatter, table_only.\n\nReturn JSON: {{\"type\": str, \"x_key\": str, \"y_key\": str, \"title\": str}}",
    }
}
```

When prompts change, bump the version. Every `agent_run` and `eval_result` stores `prompt_version` — so you can diff v1.0.0 vs v1.1.0 eval scores directly in the dashboard.

---

## Application Pages

### 1. Ask Page
- Natural language input with example question chips
- Real-time SSE: step progress → SQL → table → chart → summary
- Monaco editor for generated SQL (read-only display)
- SQL safety badge (green VALID / red BLOCKED)
- Recharts auto-chart based on result shape
- TanStack Table for query results
- Confidence score + Run ID footer

### 2. Run Detail Page (`/runs/{run_id}`)
- Full agent trace: each step with name, status, latency, tokens
- SQL shown with validation result and block reason if applicable
- Retry history if retries occurred
- Token and cost breakdown per step
- Model used per step

### 3. Metrics Dashboard (`/metrics`)
- Total questions, success rate, avg latency, avg cost
- Daily run volume (line chart, 30 days)
- Most queried tables (bar chart)
- Failure categories (pie chart)

### 4. Evals Dashboard (`/evals`)
- Benchmark question list with pass/fail status
- Aggregate scores: SQL correctness, faithfulness, hallucination risk
- Regression history: score trend across prompt versions
- Run all evals button

### 5. Cost Center (`/cost`)
- Cost per request (histogram)
- Cost by model (breakdown)
- Cost by workflow step (breakdown)
- Daily spend chart + monthly projection
- Token waste from retries

### 6. Governance / Audit Log (`/governance`)
- Every agent run: timestamp, question, SQL, tables, safety result
- Blocked queries view (filter by blocked_only=true)
- Read-only enforcement status indicator

---

## Build Phases

### Phase 1 — Backend Foundation (Days 1–5)
- [ ] Initialize FastAPI project: `/backend` directory, `pyproject.toml`, folder structure
- [ ] Generate synthetic `demo.db` using Faker — all 9 tables, correct row counts
- [ ] Implement `sqlglot`-based SQL validator with full test suite (20+ cases: valid/invalid/edge)
- [ ] Implement read-only SQLAlchemy executor with 10s timeout
- [ ] Define all Pydantic request/response models
- [ ] Write unit tests for validator edge cases (subquery injection, case variants, unknown tables)

### Phase 2 — Agent Core (Days 6–12) ✅ COMPLETE 2026-05-12
- [x] Set up LangGraph + LangSmith integration
- [x] Implement all 8 agent nodes as LangGraph nodes
- [x] Wire state machine with conditional edges + retry logic
- [x] Implement SSE streaming endpoint `POST /api/ask`
- [x] Implement prompt registry + version IDs
- [x] Wire Anthropic Claude API (haiku default, sonnet configurable)
- [x] Implement per-step latency + token + cost tracking
- [x] Add API key auth middleware (single header check)

### Phase 3 — Eval Framework (Days 13–18) ✅ COMPLETE 2026-05-12
- [x] Write 50 benchmark questions across 5 categories with expected SQL
- [x] Implement eval runner (async, stores results in `eval_results`)
- [x] Implement result-set SQL correctness scorer
- [x] Implement LLM-as-judge for faithfulness + hallucination risk
- [x] `POST /api/evals/run`, `GET /api/evals/cases`, `GET /api/evals/results`, `GET /api/evals/runs` endpoints

### Phase 4 — Observability Endpoints (Days 19–22) ✅ COMPLETE 2026-05-12
- [x] `GET /api/runs` + `GET /api/runs/{run_id}` with full step trace
- [x] `GET /api/metrics` with aggregates + time series
- [x] `GET /api/cost` with per-model, per-step, daily breakdowns
- [x] `GET /api/governance` with audit log + blocked query filter

### Phase 5 — Frontend (Days 23–33) ✅ COMPLETE 2026-05-12
- [x] Initialize Next.js 14 + TypeScript + Tailwind
- [x] Ask page with SSE streaming handler + Monaco SQL display
- [x] Recharts chart renderer (bar / line / pie / scatter)
- [x] TanStack Table for query results
- [x] Run list page + Run detail trace page
- [x] Metrics dashboard
- [x] Eval dashboard with run selector + aggregate scores
- [x] Cost center page
- [x] Governance audit log page with blocked-only toggle

### Phase 6 — Deployment + Polish (Days 34–38)
- [ ] Deploy backend to Railway (set env vars, health check endpoint)
- [ ] Deploy frontend to Vercel (set `NEXT_PUBLIC_API_URL`)
- [ ] End-to-end smoke test: ask 5 questions, verify all 6 pages load
- [ ] Capture LangSmith trace screenshots for README
- [ ] Write README: architecture diagram, setup guide, screenshots, resume bullets
- [ ] Tag `v1.0.0` release

---

## Resume Bullets (Final)

> Built and deployed a full-stack enterprise AI Data Analyst Agent (Next.js 14, TypeScript, FastAPI, LangGraph, Anthropic Claude API) that converts natural-language business questions into validated, read-only SQL via an 8-node LangGraph state machine with retry logic, SSE streaming, and automatic chart + insight generation.

> Implemented production-grade observability: per-run agent traces via LangGraph + LangSmith, AST-based SQL governance using sqlglot, per-step latency/token/cost tracking, failure categorization, and an append-only audit log covering every query attempt including blocked operations.

> Designed an LLM-as-judge evaluation framework with 50 benchmark business questions across 5 categories; scores SQL correctness via result-set comparison, answer faithfulness via judge prompt, and hallucination risk; tracks regression performance across prompt versions with a full eval history dashboard.

---

## Definition of Done

- [ ] Live frontend URL on Vercel
- [ ] Live backend API on Railway
- [ ] User can ask a question and receive SQL + table + chart + summary via SSE stream
- [ ] Every run logged to agent.db with full step trace
- [ ] Metrics dashboard shows real usage stats from agent.db
- [ ] Cost tracker shows token/model cost per run and aggregate
- [ ] Eval dashboard runs all 50 benchmark questions and scores them
- [ ] Unsafe SQL (non-SELECT, blocked keywords, unknown tables) is blocked and logged
- [ ] LangSmith trace visible for every agent run
- [ ] README includes architecture diagram, screenshots, and resume bullets
- [ ] `v1.0.0` git tag on deployed commit

---

## Environment Variables

```bash
# Backend
ANTHROPIC_API_KEY=
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=enterprise-data-analyst-agent
DEMO_DB_PATH=./data/demo.db
AGENT_DB_PATH=./data/agent.db
API_KEY=                        # single demo API key for auth middleware
DEFAULT_MODEL=claude-haiku-4-5-20251001
QUALITY_MODEL=claude-sonnet-4-6
MAX_QUERY_ROWS=500
SQL_EXECUTION_TIMEOUT=10

# Frontend
NEXT_PUBLIC_API_URL=https://your-railway-app.up.railway.app
NEXT_PUBLIC_API_KEY=
```

---

## Project Folder Structure (Target)

```
enterprise-data-analyst-agent/
├── README.md                    ← this file
├── backend/
│   ├── pyproject.toml
│   ├── main.py                  ← FastAPI app + router registration
│   ├── agent/
│   │   ├── graph.py             ← LangGraph state machine
│   │   ├── nodes.py             ← all 8 node functions
│   │   ├── state.py             ← AgentState TypedDict
│   │   └── prompts.py           ← PROMPT_REGISTRY + versions
│   ├── api/
│   │   ├── ask.py               ← POST /api/ask SSE endpoint
│   │   ├── runs.py
│   │   ├── metrics.py
│   │   ├── evals.py
│   │   ├── cost.py
│   │   └── governance.py
│   ├── db/
│   │   ├── demo_schema.py       ← SQLAlchemy models for demo.db
│   │   ├── agent_schema.py      ← SQLAlchemy models for agent.db
│   │   └── seed.py              ← Faker-based demo data generator
│   ├── safety/
│   │   └── validator.py         ← sqlglot SQL validator
│   ├── evals/
│   │   ├── runner.py            ← eval execution engine
│   │   ├── scorer.py            ← result-set + LLM-as-judge scoring
│   │   └── cases/
│   │       ├── sales.json
│   │       ├── customers.json
│   │       ├── products.json
│   │       ├── operations.json
│   │       └── finance.json
│   └── tests/
│       ├── test_validator.py
│       ├── test_agent.py
│       └── test_evals.py
├── frontend/
│   ├── package.json
│   ├── app/
│   │   ├── page.tsx             ← Ask page
│   │   ├── runs/[id]/page.tsx   ← Run detail
│   │   ├── metrics/page.tsx
│   │   ├── evals/page.tsx
│   │   ├── cost/page.tsx
│   │   └── governance/page.tsx
│   ├── components/
│   │   ├── SqlDisplay.tsx       ← Monaco editor wrapper
│   │   ├── ResultTable.tsx      ← TanStack Table wrapper
│   │   ├── AgentChart.tsx       ← Recharts dynamic chart
│   │   ├── StepTrace.tsx        ← Run detail step list
│   │   └── StreamingAnswer.tsx  ← SSE consumer + state
│   └── lib/
│       ├── api.ts               ← typed API client
│       └── stream.ts            ← SSE stream handler
└── data/
    ├── demo.db                  ← generated, gitignored
    └── agent.db                 ← generated, gitignored
```
