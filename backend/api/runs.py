"""GET /api/runs  and  GET /api/runs/{run_id}"""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from db.agent_schema import AgentRun, AgentStep
from db.connection import get_agent_session
from models import RunDetail, RunListItem, RunListResponse, StepDetail
import os

router = APIRouter()


def _check_api_key(x_api_key: str | None = Header(None, alias="X-API-Key")) -> None:
    expected = os.environ.get("API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def _row_to_run_item(row: AgentRun) -> RunListItem:
    tables_raw = row.tables_accessed
    try:
        tables = json.loads(tables_raw) if tables_raw else None
    except (ValueError, TypeError):
        tables = None

    return RunListItem(
        run_id=row.run_id,
        question=row.question,
        status=row.status,
        error_category=row.error_category,
        sql_generated=row.sql_generated,
        sql_valid=bool(row.sql_valid) if row.sql_valid is not None else None,
        tables_accessed=tables,
        prompt_version=row.prompt_version,
        model_used=row.model_used,
        total_latency_ms=row.total_latency_ms,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        cost_usd=row.cost_usd,
        retry_count=row.retry_count or 0,
        created_at=row.created_at,
    )


@router.get("/api/runs", response_model=RunListResponse)
def list_runs(
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None, description="success | failed | blocked"),
    db: Session = Depends(get_agent_session),
    _: None = Depends(_check_api_key),
):
    q = db.query(AgentRun)
    if status:
        q = q.filter(AgentRun.status == status)

    total = q.count()
    rows = q.order_by(AgentRun.id.desc()).offset(offset).limit(limit).all()

    return RunListResponse(runs=[_row_to_run_item(r) for r in rows], total=total)


@router.get("/api/runs/{run_id}", response_model=RunDetail)
def get_run(
    run_id: str,
    db: Session = Depends(get_agent_session),
    _: None = Depends(_check_api_key),
):
    row = db.query(AgentRun).filter(AgentRun.run_id == run_id).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")

    steps = (
        db.query(AgentStep)
        .filter(AgentStep.run_id == run_id)
        .order_by(AgentStep.step_order)
        .all()
    )

    step_details = [
        StepDetail(
            step_name=s.step_name,
            step_order=s.step_order,
            status=s.status,
            latency_ms=s.latency_ms,
            input_tokens=s.input_tokens or 0,
            output_tokens=s.output_tokens or 0,
            model_used=s.model_used,
            created_at=s.created_at,
        )
        for s in steps
    ]

    return RunDetail(run=_row_to_run_item(row), steps=step_details)
