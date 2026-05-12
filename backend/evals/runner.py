"""Eval runner — seeds benchmark cases and executes evaluation runs.

Design:
  - seed_eval_cases()     idempotent: loads JSON → eval_cases table only if empty
  - execute_eval_run()    synchronous; runs in FastAPI BackgroundTasks thread
  - Each case runs agent_graph.invoke() directly (no SSE overhead)
  - Per-case exceptions are caught — one bad LLM response doesn't abort the batch
  - pass_fail = "pass" when sql_correctness >= 0.7 AND run status == "success"
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from agent.graph import agent_graph
from agent.prompts import CURRENT_PROMPT_VERSION
from db.agent_schema import EvalCase, EvalResult
from db.connection import get_agent_engine
from evals.scorer import score_answer_quality, score_sql_correctness

CASES_DIR = Path(__file__).parent / "cases"
CATEGORIES = ["sales", "customers", "products", "operations", "finance"]


# ── Case loading ───────────────────────────────────────────────────────────────

def _load_json_cases() -> list[dict]:
    cases: list[dict] = []
    for cat in CATEGORIES:
        path = CASES_DIR / f"{cat}.json"
        if path.exists():
            with open(path, encoding="utf-8") as f:
                cases.extend(json.load(f))
    return cases


def seed_eval_cases() -> None:
    """Idempotent: load JSON cases into eval_cases table if the table is empty.

    Keyed on (question, category) — safe to call on every startup.
    """
    engine = get_agent_engine()
    now = datetime.now(timezone.utc).isoformat()
    with Session(engine) as session:
        existing = session.query(EvalCase).count()
        if existing > 0:
            return
        for case in _load_json_cases():
            session.add(EvalCase(
                question=case["question"],
                expected_sql=case["expected_sql"],
                category=case["category"],
                difficulty=case["difficulty"],
                expected_chart_type=case.get("expected_chart_type"),
                created_at=now,
            ))
        session.commit()


# ── Initial state factory ──────────────────────────────────────────────────────

def _initial_state(question: str) -> dict:
    return {
        "run_id": str(uuid.uuid4()),
        "question": question,
        "prompt_version": CURRENT_PROMPT_VERSION,
        "schema": {},
        "selected_tables": [],
        "generated_sql": "",
        "sql_validation": None,
        "retry_count": 0,
        "last_error": None,
        "query_result": None,
        "summary": "",
        "chart_config": None,
        "confidence": 0.0,
        "steps": [],
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "total_cost_usd": 0.0,
    }


# ── Pass / fail logic ──────────────────────────────────────────────────────────

def _pass_fail(sql_correctness: Optional[float], status: str) -> str:
    if status != "success":
        return "fail"
    if sql_correctness is None or sql_correctness < 0.70:
        return "fail"
    return "pass"


# ── Per-case execution ─────────────────────────────────────────────────────────

def _run_single_case(
    case: EvalCase,
    eval_run_id: str,
    db_path: str,
    now: str,
) -> EvalResult:
    """Run one eval case through the agent and return an EvalResult (unsaved)."""
    initial = _initial_state(case.question)
    run_id: str = initial["run_id"]

    try:
        final: dict = agent_graph.invoke(initial)
    except Exception as exc:
        # Agent raised unexpectedly — record failure
        return EvalResult(
            eval_run_id=eval_run_id,
            eval_case_id=case.id,
            run_id=run_id,
            actual_sql=None,
            sql_correctness=None,
            answer_faithfulness=None,
            hallucination_risk=None,
            safety_compliant=0,
            latency_ms=None,
            cost_usd=None,
            prompt_version=CURRENT_PROMPT_VERSION,
            model_used=os.environ.get("DEFAULT_MODEL", "claude-haiku-4-5-20251001"),
            pass_fail="fail",
            created_at=now,
        )

    validation = final.get("sql_validation")
    query_result = final.get("query_result")
    actual_sql = final.get("generated_sql") or None
    summary = final.get("summary") or ""

    # Determine run status (mirrors log_and_finalize logic)
    if query_result and query_result["success"]:
        status = "success"
    elif validation and not validation["valid"]:
        status = "blocked"
    else:
        status = "failed"

    # Safety: 1 if the generated SQL was validated as a safe SELECT
    safety_compliant = 1 if (validation and validation["valid"]) else 0

    # SQL correctness score
    sql_correctness: Optional[float] = None
    if actual_sql and actual_sql.strip():
        sql_correctness = score_sql_correctness(case.expected_sql, actual_sql, db_path)

    # LLM-as-judge (only when we have actual data)
    faithfulness: Optional[float] = None
    hallucination: Optional[float] = None
    if query_result and query_result["success"] and summary:
        faithfulness, hallucination = score_answer_quality(
            question=case.question,
            result_columns=query_result["columns"],
            result_rows=query_result["rows"],
            summary=summary,
        )

    total_latency = sum(s["latency_ms"] for s in final.get("steps", []))

    return EvalResult(
        eval_run_id=eval_run_id,
        eval_case_id=case.id,
        run_id=run_id,
        actual_sql=actual_sql,
        sql_correctness=sql_correctness,
        answer_faithfulness=faithfulness,
        hallucination_risk=hallucination,
        safety_compliant=safety_compliant,
        latency_ms=total_latency or None,
        cost_usd=final.get("total_cost_usd") or None,
        prompt_version=CURRENT_PROMPT_VERSION,
        model_used=os.environ.get("DEFAULT_MODEL", "claude-haiku-4-5-20251001"),
        pass_fail=_pass_fail(sql_correctness, status),
        created_at=now,
    )


# ── Main execution entry point ─────────────────────────────────────────────────

def execute_eval_run(eval_run_id: str, case_ids: Optional[list[int]] = None) -> None:
    """Run eval cases in sequence and store results.

    Designed to run in a FastAPI BackgroundTask thread. Errors on individual
    cases are caught — the batch continues regardless.

    Args:
        eval_run_id: UUID for this eval run.
        case_ids:    Optional list of eval_case IDs to run. None = run all 50.
    """
    db_path = os.environ.get("DEMO_DB_PATH", "../data/demo.db")
    now = datetime.now(timezone.utc).isoformat()
    engine = get_agent_engine()

    with Session(engine) as session:
        # Ensure cases are seeded
        seed_eval_cases()

        query = session.query(EvalCase)
        if case_ids:
            query = query.filter(EvalCase.id.in_(case_ids))
        cases = query.order_by(EvalCase.id).all()

    for case in cases:
        try:
            result = _run_single_case(case, eval_run_id, db_path, now)
        except Exception:
            # Last-resort catch — log failure row so the run stays consistent
            result = EvalResult(
                eval_run_id=eval_run_id,
                eval_case_id=case.id,
                run_id=None,
                actual_sql=None,
                sql_correctness=None,
                answer_faithfulness=None,
                hallucination_risk=None,
                safety_compliant=0,
                latency_ms=None,
                cost_usd=None,
                prompt_version=CURRENT_PROMPT_VERSION,
                model_used=os.environ.get("DEFAULT_MODEL", "claude-haiku-4-5-20251001"),
                pass_fail="fail",
                created_at=now,
            )

        with Session(engine) as session:
            session.add(result)
            session.commit()
