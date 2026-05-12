"""GET /api/governance — full audit log with optional blocked-only filter."""
from __future__ import annotations

import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from db.agent_schema import AgentRun, BlockedQuery
from db.connection import get_agent_session
from models import GovernanceEntry, GovernanceResponse

router = APIRouter()


def _check_api_key(x_api_key: str | None = Header(None, alias="X-API-Key")) -> None:
    expected = os.environ.get("API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def _parse_tables(raw: Optional[str]) -> Optional[list[str]]:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


@router.get("/api/governance", response_model=GovernanceResponse)
def get_governance(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    blocked_only: bool = Query(False),
    db: Session = Depends(get_agent_session),
    _: None = Depends(_check_api_key),
):
    if blocked_only:
        # Return only rows from blocked_queries (attempted but rejected)
        q = db.query(BlockedQuery).order_by(BlockedQuery.id.desc())
        total = q.count()
        rows = q.offset(offset).limit(limit).all()

        entries = [
            GovernanceEntry(
                run_id=r.run_id,
                question=r.question,
                sql_generated=r.attempted_sql,
                tables_accessed=None,
                sql_valid=False,
                status="blocked",
                model_used="",
                retry_count=0,
                created_at=r.created_at,
                is_blocked=True,
            )
            for r in rows
        ]
    else:
        # Return all agent_runs ordered most-recent first
        q = db.query(AgentRun).order_by(AgentRun.id.desc())
        total = q.count()
        run_rows = q.offset(offset).limit(limit).all()

        # Also pull blocked_queries to mark them
        blocked_run_ids = {
            bq.run_id
            for bq in db.query(BlockedQuery.run_id).all()
            if bq.run_id
        }

        entries = [
            GovernanceEntry(
                run_id=r.run_id,
                question=r.question,
                sql_generated=r.sql_generated,
                tables_accessed=_parse_tables(r.tables_accessed),
                sql_valid=bool(r.sql_valid) if r.sql_valid is not None else None,
                status=r.status,
                model_used=r.model_used,
                retry_count=r.retry_count or 0,
                created_at=r.created_at,
                is_blocked=(r.run_id in blocked_run_ids or r.status == "blocked"),
            )
            for r in run_rows
        ]

    return GovernanceResponse(entries=entries, total=total)
