"""LangGraph node implementations — 8 nodes for the Enterprise Data Analyst Agent.

Each node is a pure function: AgentState → dict (partial state update).
LangGraph merges the returned dict into the running state before calling the next node.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Optional

import anthropic
from sqlalchemy.orm import Session

from agent.prompts import get_prompt
from agent.state import AgentState, ChartConfig, QueryResult, StepLog, ValidationResult
from db.agent_schema import (
    AgentRun as AgentRunRow,
    AgentStep as AgentStepRow,
    BlockedQuery,
    CostEvent,
)
from db.connection import get_agent_engine
from db.executor import QueryExecutionError, QueryTimeoutError, ReadOnlyExecutor
from safety.validator import validate_sql as _validate_sql

# ── Anthropic client (lazy init so env vars load before first call) ─────────────

_client: Optional[anthropic.Anthropic] = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


DEFAULT_MODEL = os.environ.get("DEFAULT_MODEL", "claude-haiku-4-5-20251001")
QUALITY_MODEL = os.environ.get("QUALITY_MODEL", "claude-sonnet-4-6")

PRICING: dict[str, dict[str, float]] = {
    "claude-haiku-4-5-20251001": {"input": 0.80 / 1_000_000, "output": 4.00 / 1_000_000},
    "claude-sonnet-4-6":         {"input": 3.00 / 1_000_000, "output": 15.00 / 1_000_000},
}


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    p = PRICING.get(model, PRICING["claude-haiku-4-5-20251001"])
    return round(input_tokens * p["input"] + output_tokens * p["output"], 6)


def _llm(prompt: str, model: str, max_tokens: int = 1024) -> tuple[str, int, int]:
    msg = _get_client().messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text, msg.usage.input_tokens, msg.usage.output_tokens


def _step(
    name: str,
    order: int,
    status: str,
    latency_ms: int,
    input_tokens: int = 0,
    output_tokens: int = 0,
    model_used: Optional[str] = None,
) -> StepLog:
    return StepLog(
        step_name=name,
        step_order=order,
        status=status,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        model_used=model_used,
    )


def _strip_markdown_fence(text: str) -> str:
    """Remove ```sql ... ``` or ``` ... ``` wrappers the LLM sometimes adds."""
    s = text.strip()
    if not s.startswith("```"):
        return s
    lines = s.split("\n")
    inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
    return "\n".join(inner).strip()


# ── 1. inspect_schema ──────────────────────────────────────────────────────────

def inspect_schema(state: AgentState) -> dict:
    """Pull full schema from demo.db via sqlite_master — no LLM call."""
    t0 = time.time()
    db_path = os.path.abspath(os.environ.get("DEMO_DB_PATH", "../data/demo.db"))
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    schema: dict[str, list[dict]] = {}
    try:
        tables = [
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        ]
        for tbl in tables:
            cols = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
            schema[tbl] = [{"name": c[1], "type": c[2]} for c in cols]
    finally:
        conn.close()

    latency = int((time.time() - t0) * 1000)
    return {
        "schema": schema,
        "steps": [*state["steps"], _step("inspect_schema", len(state["steps"]), "completed", latency)],
    }


# ── 2. select_tables ───────────────────────────────────────────────────────────

def select_tables(state: AgentState) -> dict:
    """LLM decides which tables are relevant to the question."""
    t0 = time.time()
    model = DEFAULT_MODEL
    prompt = get_prompt(state["prompt_version"], "table_selection").format(
        schema=json.dumps(state["schema"], indent=2),
        question=state["question"],
    )
    text, in_tok, out_tok = _llm(prompt, model, max_tokens=256)
    latency = int((time.time() - t0) * 1000)

    try:
        tables = json.loads(text.strip())
        if not isinstance(tables, list):
            tables = list(state["schema"].keys())
    except json.JSONDecodeError:
        tables = list(state["schema"].keys())

    cost = calculate_cost(model, in_tok, out_tok)
    return {
        "selected_tables": tables,
        "steps": [*state["steps"], _step("select_tables", len(state["steps"]), "completed", latency, in_tok, out_tok, model)],
        "total_input_tokens": state["total_input_tokens"] + in_tok,
        "total_output_tokens": state["total_output_tokens"] + out_tok,
        "total_cost_usd": round(state["total_cost_usd"] + cost, 6),
    }


# ── 3. generate_sql ────────────────────────────────────────────────────────────

def generate_sql(state: AgentState) -> dict:
    """LLM writes a SQLite SELECT query. Increments retry_count when retrying."""
    t0 = time.time()
    model = DEFAULT_MODEL
    is_retry = bool(state.get("last_error"))
    new_retry_count = state["retry_count"] + 1 if is_retry else state["retry_count"]

    selected = state.get("selected_tables") or list(state["schema"].keys())
    selected_schema = {t: state["schema"][t] for t in selected if t in state["schema"]}
    retry_context = (
        f"\nPrevious attempt failed: {state['last_error']}\nFix this error in your new query.\n"
        if is_retry else ""
    )

    prompt = get_prompt(state["prompt_version"], "sql_generation").format(
        schema=json.dumps(selected_schema, indent=2),
        question=state["question"],
        tables=", ".join(selected),
        retry_context=retry_context,
    )
    text, in_tok, out_tok = _llm(prompt, model, max_tokens=512)
    latency = int((time.time() - t0) * 1000)

    sql = _strip_markdown_fence(text)
    cost = calculate_cost(model, in_tok, out_tok)
    return {
        "generated_sql": sql,
        "retry_count": new_retry_count,
        "steps": [*state["steps"], _step("generate_sql", len(state["steps"]), "completed", latency, in_tok, out_tok, model)],
        "total_input_tokens": state["total_input_tokens"] + in_tok,
        "total_output_tokens": state["total_output_tokens"] + out_tok,
        "total_cost_usd": round(state["total_cost_usd"] + cost, 6),
    }


# ── 4. validate_sql_node ───────────────────────────────────────────────────────

def validate_sql_node(state: AgentState) -> dict:
    """AST-based SQL validation via sqlglot — no LLM call."""
    t0 = time.time()
    result = _validate_sql(state["generated_sql"])
    latency = int((time.time() - t0) * 1000)

    status = "completed" if result.valid else "failed"
    validation: ValidationResult = {
        "valid": result.valid,
        "reason": result.reason,
        "tables_accessed": result.tables_accessed,
    }
    return {
        "sql_validation": validation,
        "last_error": None if result.valid else result.reason,
        "steps": [*state["steps"], _step("validate_sql", len(state["steps"]), status, latency)],
    }


# ── 5. execute_query ───────────────────────────────────────────────────────────

def execute_query(state: AgentState) -> dict:
    """Run the validated SQL against demo.db with timeout + row cap."""
    t0 = time.time()
    db_path = os.environ.get("DEMO_DB_PATH", "../data/demo.db")
    timeout = int(os.environ.get("SQL_EXECUTION_TIMEOUT", "10"))
    max_rows = int(os.environ.get("MAX_QUERY_ROWS", "500"))
    executor = ReadOnlyExecutor(db_path, timeout_seconds=timeout, max_rows=max_rows)

    try:
        raw = executor.execute(state["generated_sql"])
        latency = int((time.time() - t0) * 1000)
        qr: QueryResult = {
            "success": True,
            "columns": raw["columns"],
            "rows": raw["rows"],
            "row_count": raw["row_count"],
            "error": None,
            "execution_time_ms": raw["execution_time_ms"],
        }
        return {
            "query_result": qr,
            "last_error": None,
            "steps": [*state["steps"], _step("execute_query", len(state["steps"]), "completed", latency)],
        }
    except (QueryTimeoutError, QueryExecutionError) as exc:
        latency = int((time.time() - t0) * 1000)
        qr = {
            "success": False,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "error": str(exc),
            "execution_time_ms": latency,
        }
        return {
            "query_result": qr,
            "last_error": str(exc),
            "steps": [*state["steps"], _step("execute_query", len(state["steps"]), "failed", latency)],
        }


# ── 6. generate_summary ────────────────────────────────────────────────────────

def generate_summary(state: AgentState) -> dict:
    """LLM writes a 2-3 sentence executive summary from the query results."""
    t0 = time.time()
    model = QUALITY_MODEL
    result = state["query_result"]
    columns = result["columns"]
    rows = result["rows"]

    sample_count = min(20, len(rows))
    header = ", ".join(columns)
    lines = [", ".join(str(v) for v in row) for row in rows[:sample_count]]
    result_sample = header + "\n" + "\n".join(lines)

    prompt = get_prompt(state["prompt_version"], "summary_generation").format(
        question=state["question"],
        result_sample=result_sample,
        sample_rows=sample_count,
    )
    text, in_tok, out_tok = _llm(prompt, model, max_tokens=512)
    latency = int((time.time() - t0) * 1000)

    # Confidence heuristic: more rows = more data = higher confidence, capped at 0.95
    confidence = round(min(0.95, 0.70 + min(result["row_count"], 100) / 100 * 0.25), 2)
    cost = calculate_cost(model, in_tok, out_tok)
    return {
        "summary": text.strip(),
        "confidence": confidence,
        "steps": [*state["steps"], _step("generate_summary", len(state["steps"]), "completed", latency, in_tok, out_tok, model)],
        "total_input_tokens": state["total_input_tokens"] + in_tok,
        "total_output_tokens": state["total_output_tokens"] + out_tok,
        "total_cost_usd": round(state["total_cost_usd"] + cost, 6),
    }


# ── 7. recommend_chart ─────────────────────────────────────────────────────────

def recommend_chart(state: AgentState) -> dict:
    """LLM picks the best chart type and axis keys for the result shape."""
    t0 = time.time()
    model = DEFAULT_MODEL
    result = state["query_result"]
    columns = result["columns"]

    prompt = get_prompt(state["prompt_version"], "chart_recommendation").format(
        columns=", ".join(columns),
        row_count=result["row_count"],
        sample_data=json.dumps(result["rows"][:5]),
    )
    text, in_tok, out_tok = _llm(prompt, model, max_tokens=128)
    latency = int((time.time() - t0) * 1000)

    try:
        raw = json.loads(text.strip())
        chart: ChartConfig = {
            "type": raw.get("type", "table_only"),
            "x_key": raw.get("x_key", columns[0] if columns else ""),
            "y_key": raw.get("y_key", columns[1] if len(columns) > 1 else ""),
            "title": raw.get("title", state["question"][:60]),
        }
    except (json.JSONDecodeError, IndexError):
        chart = {
            "type": "table_only",
            "x_key": columns[0] if columns else "",
            "y_key": columns[1] if len(columns) > 1 else "",
            "title": state["question"][:60],
        }

    cost = calculate_cost(model, in_tok, out_tok)
    return {
        "chart_config": chart,
        "steps": [*state["steps"], _step("recommend_chart", len(state["steps"]), "completed", latency, in_tok, out_tok, model)],
        "total_input_tokens": state["total_input_tokens"] + in_tok,
        "total_output_tokens": state["total_output_tokens"] + out_tok,
        "total_cost_usd": round(state["total_cost_usd"] + cost, 6),
    }


# ── 8. log_and_finalize ────────────────────────────────────────────────────────

def log_and_finalize(state: AgentState) -> dict:
    """Write AgentRun, AgentSteps, CostEvents, and BlockedQuery rows to agent.db."""
    now = datetime.now(timezone.utc).isoformat()
    validation = state.get("sql_validation")
    query_result = state.get("query_result")

    if query_result and query_result["success"]:
        status = "success"
        error_category = None
    elif validation and not validation["valid"]:
        status = "blocked"
        error_category = "blocked_query"
    else:
        status = "failed"
        error_category = "execution_error"

    tables_json = json.dumps(
        validation["tables_accessed"] if validation and validation["valid"] else []
    )
    total_latency = sum(s["latency_ms"] for s in state["steps"])

    engine = get_agent_engine()
    with Session(engine) as session:
        session.add(AgentRunRow(
            run_id=state["run_id"],
            question=state["question"],
            status=status,
            error_category=error_category,
            sql_generated=state.get("generated_sql"),
            sql_valid=1 if (validation and validation["valid"]) else 0,
            tables_accessed=tables_json,
            prompt_version=state["prompt_version"],
            model_used=os.environ.get("DEFAULT_MODEL", "claude-haiku-4-5-20251001"),
            total_latency_ms=total_latency,
            input_tokens=state["total_input_tokens"],
            output_tokens=state["total_output_tokens"],
            cost_usd=state["total_cost_usd"],
            retry_count=state["retry_count"],
            created_at=now,
        ))

        for s in state["steps"]:
            session.add(AgentStepRow(
                run_id=state["run_id"],
                step_name=s["step_name"],
                step_order=s["step_order"],
                status=s["status"],
                latency_ms=s["latency_ms"],
                input_tokens=s["input_tokens"],
                output_tokens=s["output_tokens"],
                model_used=s["model_used"],
                created_at=now,
            ))
            if s["input_tokens"] > 0 and s["model_used"]:
                session.add(CostEvent(
                    run_id=state["run_id"],
                    step_name=s["step_name"],
                    model_used=s["model_used"],
                    input_tokens=s["input_tokens"],
                    output_tokens=s["output_tokens"],
                    cost_usd=calculate_cost(s["model_used"], s["input_tokens"], s["output_tokens"]),
                    created_at=now,
                ))

        if status == "blocked" and state.get("generated_sql"):
            session.add(BlockedQuery(
                run_id=state["run_id"],
                question=state["question"],
                attempted_sql=state["generated_sql"],
                block_reason=validation["reason"] if validation else "Unknown",
                created_at=now,
            ))

        session.commit()

    return {}
