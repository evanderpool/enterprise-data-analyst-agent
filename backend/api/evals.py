"""Eval API — three endpoints.

  POST /api/evals/run     Trigger an eval run (returns immediately, runs in background)
  GET  /api/evals/cases   List all 50 benchmark cases with latest pass/fail status
  GET  /api/evals/results Paginated results with aggregate scores
"""
from __future__ import annotations

import os
import uuid
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from db.agent_schema import EvalCase, EvalResult
from db.connection import get_agent_engine
from evals.runner import execute_eval_run, seed_eval_cases
from models import EvalRunRequest, EvalRunResponse

router = APIRouter()


def _check_api_key(key: Optional[str]) -> None:
    expected = os.environ.get("API_KEY")
    if expected and key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


# ── POST /api/evals/run ────────────────────────────────────────────────────────

@router.post("/api/evals/run", response_model=EvalRunResponse)
async def run_evals(
    request: EvalRunRequest,
    background_tasks: BackgroundTasks,
    x_api_key: str = Header(None, alias="X-API-Key"),
):
    """Trigger an evaluation run.

    Returns immediately with an eval_run_id. The actual run executes in a
    background thread — poll GET /api/evals/results?eval_run_id=<id> for results.

    Body:
      case_ids: [] → run all 50 cases
      case_ids: [1, 5, 12] → run only those cases
    """
    _check_api_key(x_api_key)
    eval_run_id = str(uuid.uuid4())
    case_ids = request.case_ids if request.case_ids else None
    background_tasks.add_task(execute_eval_run, eval_run_id=eval_run_id, case_ids=case_ids)
    return EvalRunResponse(eval_run_id=eval_run_id, status="started")


# ── GET /api/evals/cases ───────────────────────────────────────────────────────

@router.get("/api/evals/cases")
async def list_eval_cases(
    category: Optional[str] = Query(None, description="Filter by category"),
    difficulty: Optional[str] = Query(None, description="Filter by difficulty"),
    x_api_key: str = Header(None, alias="X-API-Key"),
) -> dict[str, Any]:
    """Return all benchmark cases, each annotated with its latest pass/fail result."""
    _check_api_key(x_api_key)
    engine = get_agent_engine()

    with Session(engine) as session:
        # Ensure cases are seeded (idempotent)
        seed_eval_cases()

        q = session.query(EvalCase)
        if category:
            q = q.filter(EvalCase.category == category)
        if difficulty:
            q = q.filter(EvalCase.difficulty == difficulty)
        cases = q.order_by(EvalCase.category, EvalCase.id).all()

        # Latest pass/fail per case (subquery: max id per case_id)
        latest_result_ids = (
            session.query(func.max(EvalResult.id))
            .group_by(EvalResult.eval_case_id)
            .subquery()
        )
        latest_results = (
            session.query(EvalResult)
            .filter(EvalResult.id.in_(latest_result_ids))
            .all()
        )
        latest_map: dict[int, EvalResult] = {r.eval_case_id: r for r in latest_results}

    items = []
    for c in cases:
        lr = latest_map.get(c.id)
        items.append({
            "id": c.id,
            "question": c.question,
            "category": c.category,
            "difficulty": c.difficulty,
            "expected_chart_type": c.expected_chart_type,
            "latest_pass_fail": lr.pass_fail if lr else None,
            "latest_sql_correctness": lr.sql_correctness if lr else None,
            "latest_eval_run_id": lr.eval_run_id if lr else None,
        })

    return {"cases": items, "total": len(items)}


# ── GET /api/evals/results ─────────────────────────────────────────────────────

@router.get("/api/evals/results")
async def get_eval_results(
    eval_run_id: Optional[str] = Query(None, description="Filter to a specific eval run"),
    category: Optional[str] = Query(None),
    pass_fail: Optional[str] = Query(None, description="pass | fail"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    x_api_key: str = Header(None, alias="X-API-Key"),
) -> dict[str, Any]:
    """Return eval results with per-result detail and aggregate scores."""
    _check_api_key(x_api_key)
    engine = get_agent_engine()

    with Session(engine) as session:
        q = (
            session.query(EvalResult, EvalCase)
            .join(EvalCase, EvalResult.eval_case_id == EvalCase.id)
        )
        if eval_run_id:
            q = q.filter(EvalResult.eval_run_id == eval_run_id)
        if category:
            q = q.filter(EvalCase.category == category)
        if pass_fail:
            q = q.filter(EvalResult.pass_fail == pass_fail)

        total = q.count()
        rows = q.order_by(EvalResult.id.desc()).offset(offset).limit(limit).all()

        # Aggregate over the filtered set (re-query without limit)
        agg_q = (
            session.query(EvalResult, EvalCase)
            .join(EvalCase, EvalResult.eval_case_id == EvalCase.id)
        )
        if eval_run_id:
            agg_q = agg_q.filter(EvalResult.eval_run_id == eval_run_id)
        if category:
            agg_q = agg_q.filter(EvalCase.category == category)

        all_results = [r for r, _ in agg_q.all()]

        def _avg(vals: list) -> Optional[float]:
            valid = [v for v in vals if v is not None]
            return round(sum(valid) / len(valid), 3) if valid else None

        sql_scores = [r.sql_correctness for r in all_results]
        faith_scores = [r.answer_faithfulness for r in all_results]
        hall_scores = [r.hallucination_risk for r in all_results]
        passed = sum(1 for r in all_results if r.pass_fail == "pass")
        failed = sum(1 for r in all_results if r.pass_fail == "fail")

        aggregate = {
            "total": len(all_results),
            "passed": passed,
            "failed": failed,
            "pass_rate": round(passed / len(all_results), 3) if all_results else None,
            "avg_sql_correctness": _avg(sql_scores),
            "avg_faithfulness": _avg(faith_scores),
            "avg_hallucination_risk": _avg(hall_scores),
        }

    results_out = []
    for result, case in rows:
        results_out.append({
            "id": result.id,
            "eval_run_id": result.eval_run_id,
            "eval_case_id": result.eval_case_id,
            "question": case.question,
            "category": case.category,
            "difficulty": case.difficulty,
            "run_id": result.run_id,
            "actual_sql": result.actual_sql,
            "sql_correctness": result.sql_correctness,
            "answer_faithfulness": result.answer_faithfulness,
            "hallucination_risk": result.hallucination_risk,
            "safety_compliant": bool(result.safety_compliant),
            "latency_ms": result.latency_ms,
            "cost_usd": result.cost_usd,
            "pass_fail": result.pass_fail,
            "prompt_version": result.prompt_version,
            "created_at": result.created_at,
        })

    return {
        "results": results_out,
        "aggregate": aggregate,
        "total": total,
    }


# ── GET /api/evals/runs ────────────────────────────────────────────────────────

@router.get("/api/evals/runs")
async def list_eval_runs(
    limit: int = Query(20, ge=1, le=100),
    x_api_key: str = Header(None, alias="X-API-Key"),
) -> dict[str, Any]:
    """List distinct eval runs with aggregate scores — for the regression history chart."""
    _check_api_key(x_api_key)
    engine = get_agent_engine()

    with Session(engine) as session:
        # Group by eval_run_id, aggregate scores
        run_ids_q = (
            session.query(EvalResult.eval_run_id, EvalResult.created_at)
            .distinct(EvalResult.eval_run_id)
            .order_by(EvalResult.eval_run_id, EvalResult.created_at)
            .subquery()
        )
        # Get distinct runs
        runs_raw = session.execute(
            text("""
                SELECT eval_run_id,
                       MIN(created_at) AS started_at,
                       COUNT(*) AS cases_run,
                       SUM(CASE WHEN pass_fail = 'pass' THEN 1 ELSE 0 END) AS passed,
                       AVG(sql_correctness) AS avg_sql_correctness,
                       AVG(answer_faithfulness) AS avg_faithfulness,
                       AVG(hallucination_risk) AS avg_hallucination_risk,
                       prompt_version
                FROM eval_results
                GROUP BY eval_run_id
                ORDER BY started_at DESC
                LIMIT :limit
            """),
            {"limit": limit},
        ).fetchall()

    runs_out = []
    for row in runs_raw:
        runs_out.append({
            "eval_run_id": row[0],
            "started_at": row[1],
            "cases_run": row[2],
            "passed": row[3],
            "pass_rate": round(row[3] / row[2], 3) if row[2] else None,
            "avg_sql_correctness": round(row[4], 3) if row[4] is not None else None,
            "avg_faithfulness": round(row[5], 3) if row[5] is not None else None,
            "avg_hallucination_risk": round(row[6], 3) if row[6] is not None else None,
            "prompt_version": row[7],
        })

    return {"runs": runs_out, "total": len(runs_out)}
