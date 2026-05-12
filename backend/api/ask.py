"""POST /api/ask — SSE streaming endpoint.

Bridges AskRequest → LangGraph agent → Server-Sent Events.

Streaming approach: LangGraph's graph.stream() is synchronous, so it runs in a
daemon thread. Node completion events are pushed into an asyncio.Queue via
loop.call_soon_threadsafe, then consumed by the async SSE generator.
"""
from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter, Header, HTTPException
from sse_starlette.sse import EventSourceResponse

from agent.graph import agent_graph
from agent.prompts import CURRENT_PROMPT_VERSION
from agent.state import AgentState
from models import AskRequest

router = APIRouter()


# ── Auth ───────────────────────────────────────────────────────────────────────

def _check_api_key(key: str | None) -> None:
    expected = os.environ.get("API_KEY")
    if expected and key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


# ── Initial state factory ──────────────────────────────────────────────────────

def _initial_state(question: str, run_id: str) -> AgentState:
    return AgentState(
        run_id=run_id,
        question=question,
        prompt_version=CURRENT_PROMPT_VERSION,
        schema={},
        selected_tables=[],
        generated_sql="",
        sql_validation=None,
        retry_count=0,
        last_error=None,
        query_result=None,
        summary="",
        chart_config=None,
        confidence=0.0,
        steps=[],
        total_input_tokens=0,
        total_output_tokens=0,
        total_cost_usd=0.0,
    )


# ── SSE event builder ──────────────────────────────────────────────────────────

def _build_events(
    node_name: str,
    accumulated: dict,
    run_start: float,
    run_id: str,
) -> list[dict]:
    """Map a completed node to one or more SSE event dicts."""
    elapsed = int((time.time() - run_start) * 1000)
    events: list[dict] = []

    if node_name == "log_and_finalize":
        # Final event — no step event, just the done summary
        events.append({
            "event": "done",
            "data": json.dumps({
                "run_id": run_id,
                "total_latency_ms": elapsed,
                "input_tokens": accumulated.get("total_input_tokens", 0),
                "output_tokens": accumulated.get("total_output_tokens", 0),
                "cost_usd": accumulated.get("total_cost_usd", 0.0),
                "retry_count": accumulated.get("retry_count", 0),
            }),
        })
        return events

    # Step progress event for every non-finalize node
    events.append({
        "event": "step",
        "data": json.dumps({
            "step_name": node_name,
            "status": "completed",
            "elapsed_ms": elapsed,
        }),
    })

    if node_name == "validate_sql":
        validation = accumulated.get("sql_validation")
        if validation:
            events.append({
                "event": "sql",
                "data": json.dumps({
                    "sql": accumulated.get("generated_sql", ""),
                    "valid": validation["valid"],
                    "tables_accessed": validation.get("tables_accessed", []),
                    "reason": validation.get("reason") if not validation["valid"] else None,
                }),
            })

    elif node_name == "execute_query":
        result = accumulated.get("query_result")
        if result and result["success"]:
            events.append({
                "event": "result",
                "data": json.dumps({
                    "columns": result["columns"],
                    "rows": result["rows"],
                    "row_count": result["row_count"],
                    "execution_time_ms": result["execution_time_ms"],
                }),
            })

    elif node_name == "generate_summary":
        if accumulated.get("summary"):
            events.append({
                "event": "summary",
                "data": json.dumps({
                    "text": accumulated["summary"],
                    "confidence": accumulated.get("confidence", 0.0),
                }),
            })

    elif node_name == "recommend_chart":
        chart = accumulated.get("chart_config")
        if chart:
            events.append({
                "event": "chart",
                "data": json.dumps(chart),
            })

    return events


# ── Endpoint ───────────────────────────────────────────────────────────────────

@router.post("/api/ask")
async def ask(
    request: AskRequest,
    x_api_key: str = Header(None, alias="X-API-Key"),
):
    _check_api_key(x_api_key)
    run_id = str(uuid.uuid4())
    initial = _initial_state(request.question, run_id)
    run_start = time.time()

    async def event_generator() -> AsyncGenerator[dict, None]:
        queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_event_loop()

        # accumulated tracks merged state across all node deltas
        accumulated: dict = dict(initial)

        def _run() -> None:
            try:
                for chunk in agent_graph.stream(dict(initial)):
                    for node_name, state_delta in chunk.items():
                        if node_name.startswith("__"):
                            continue
                        accumulated.update(state_delta)
                        for evt in _build_events(node_name, accumulated, run_start, run_id):
                            loop.call_soon_threadsafe(queue.put_nowait, evt)
            except Exception as exc:
                err = {
                    "event": "error",
                    "data": json.dumps({
                        "message": str(exc),
                        "step": "unknown",
                        "run_id": run_id,
                    }),
                }
                loop.call_soon_threadsafe(queue.put_nowait, err)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)  # sentinel

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()

        while True:
            item = await queue.get()
            if item is None:
                break
            yield item

    return EventSourceResponse(event_generator())
