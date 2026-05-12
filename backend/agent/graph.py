"""LangGraph state machine — Enterprise Data Analyst Agent.

Flow:
  inspect_schema → select_tables → generate_sql → validate_sql
    ├─ valid  → execute_query
    │              ├─ success → generate_summary → recommend_chart → log_and_finalize
    │              └─ failed, retry_count < 1 → generate_sql (with DB error context)
    │              └─ failed, retry_count ≥ 1 → log_and_finalize (status: failed)
    ├─ invalid, retry_count < 2 → generate_sql (with validation error context)
    └─ invalid, retry_count ≥ 2 → log_and_finalize (status: blocked)
"""
from __future__ import annotations

from langgraph.graph import END, StateGraph

from agent.nodes import (
    execute_query,
    generate_sql,
    generate_summary,
    inspect_schema,
    log_and_finalize,
    recommend_chart,
    select_tables,
    validate_sql_node,
)
from agent.state import AgentState


# ── Routing functions ──────────────────────────────────────────────────────────

def _route_after_validate(state: AgentState) -> str:
    validation = state.get("sql_validation")
    if validation and validation["valid"]:
        return "execute_query"
    # retry_count was already incremented by generate_sql on the previous retry;
    # the current value reflects how many generate_sql calls have occurred beyond
    # the initial one. Allow up to 2 total retries (3 generate_sql calls).
    if state["retry_count"] < 2:
        return "generate_sql"
    return "log_and_finalize"


def _route_after_execute(state: AgentState) -> str:
    result = state.get("query_result")
    if result and result["success"]:
        return "generate_summary"
    # Allow one execution retry only when no SQL retries have been spent yet.
    if state["retry_count"] < 1:
        return "generate_sql"
    return "log_and_finalize"


# ── Build graph ────────────────────────────────────────────────────────────────

_builder = StateGraph(AgentState)

_builder.add_node("inspect_schema",   inspect_schema)
_builder.add_node("select_tables",    select_tables)
_builder.add_node("generate_sql",     generate_sql)
_builder.add_node("validate_sql",     validate_sql_node)
_builder.add_node("execute_query",    execute_query)
_builder.add_node("generate_summary", generate_summary)
_builder.add_node("recommend_chart",  recommend_chart)
_builder.add_node("log_and_finalize", log_and_finalize)

_builder.set_entry_point("inspect_schema")
_builder.add_edge("inspect_schema",   "select_tables")
_builder.add_edge("select_tables",    "generate_sql")
_builder.add_edge("generate_sql",     "validate_sql")

_builder.add_conditional_edges(
    "validate_sql",
    _route_after_validate,
    {
        "execute_query":    "execute_query",
        "generate_sql":     "generate_sql",
        "log_and_finalize": "log_and_finalize",
    },
)
_builder.add_conditional_edges(
    "execute_query",
    _route_after_execute,
    {
        "generate_summary": "generate_summary",
        "generate_sql":     "generate_sql",
        "log_and_finalize": "log_and_finalize",
    },
)

_builder.add_edge("generate_summary", "recommend_chart")
_builder.add_edge("recommend_chart",  "log_and_finalize")
_builder.add_edge("log_and_finalize", END)

agent_graph = _builder.compile()
