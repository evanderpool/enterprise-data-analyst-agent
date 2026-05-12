from __future__ import annotations

import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

# Enable LangSmith tracing automatically when an API key is present
if os.environ.get("LANGSMITH_API_KEY"):
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    os.environ.setdefault(
        "LANGCHAIN_PROJECT",
        os.environ.get("LANGSMITH_PROJECT", "enterprise-data-analyst-agent"),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.connection import init_databases
    from db.demo_schema import DEMO_TABLE_NAMES
    from evals.runner import seed_eval_cases
    from safety.validator import set_allowed_tables

    init_databases()
    set_allowed_tables(DEMO_TABLE_NAMES)
    seed_eval_cases()   # idempotent — no-op if cases already loaded
    yield


app = FastAPI(
    title="Enterprise Data Analyst Agent",
    version="1.0.0",
    description="Natural-language to validated SQL with full observability",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten to Vercel domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "enterprise-data-analyst-agent", "version": "1.0.0"}


# ── Routers ─────────────────────────────────────────────────────────────────────
from api.ask import router as ask_router          # noqa: E402
from api.evals import router as evals_router      # noqa: E402
from api.runs import router as runs_router        # noqa: E402
from api.metrics import router as metrics_router  # noqa: E402
from api.cost import router as cost_router        # noqa: E402
from api.governance import router as governance_router  # noqa: E402

app.include_router(ask_router)
app.include_router(evals_router)
app.include_router(runs_router)
app.include_router(metrics_router)
app.include_router(cost_router)
app.include_router(governance_router)
