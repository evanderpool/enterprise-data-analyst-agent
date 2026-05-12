"""GET /api/cost — per-model, per-step, daily cost breakdowns."""
from __future__ import annotations

import os
from collections import defaultdict

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from db.agent_schema import AgentRun, AgentStep, CostEvent
from db.connection import get_agent_session
from models import CostResponse

router = APIRouter()


def _check_api_key(x_api_key: str | None = Header(None, alias="X-API-Key")) -> None:
    expected = os.environ.get("API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@router.get("/api/cost", response_model=CostResponse)
def get_cost(
    db: Session = Depends(get_agent_session),
    _: None = Depends(_check_api_key),
):
    events: list[CostEvent] = db.query(CostEvent).all()

    total_usd = round(sum(e.cost_usd for e in events), 6)

    # Cost by model
    model_cost: defaultdict = defaultdict(lambda: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0, "calls": 0})
    for e in events:
        m = model_cost[e.model_used]
        m["cost_usd"] = round(m["cost_usd"] + e.cost_usd, 6)
        m["input_tokens"] += e.input_tokens
        m["output_tokens"] += e.output_tokens
        m["calls"] += 1

    by_model = [
        {"model": model, **stats}
        for model, stats in sorted(model_cost.items(), key=lambda x: -x[1]["cost_usd"])
    ]

    # Cost by step
    step_cost: defaultdict = defaultdict(lambda: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0, "calls": 0})
    for e in events:
        s = step_cost[e.step_name]
        s["cost_usd"] = round(s["cost_usd"] + e.cost_usd, 6)
        s["input_tokens"] += e.input_tokens
        s["output_tokens"] += e.output_tokens
        s["calls"] += 1

    by_step = [
        {"step": step, **stats}
        for step, stats in sorted(step_cost.items(), key=lambda x: -x[1]["cost_usd"])
    ]

    # Daily cost (last 30 days)
    daily: defaultdict = defaultdict(lambda: {"cost_usd": 0.0, "calls": 0})
    for e in events:
        if e.created_at:
            day = e.created_at[:10]
            daily[day]["cost_usd"] = round(daily[day]["cost_usd"] + e.cost_usd, 6)
            daily[day]["calls"] += 1

    daily_sorted = sorted(daily.items())[-30:]
    daily_list = [{"date": d, **stats} for d, stats in daily_sorted]

    # Monthly projection based on daily average
    if daily_sorted:
        avg_daily = sum(v["cost_usd"] for _, v in daily_sorted) / len(daily_sorted)
        monthly_projected_usd = round(avg_daily * 30, 6)
    else:
        monthly_projected_usd = 0.0

    # Retry waste: cost from runs where retry_count > 0
    # Sum cost of all cost_events whose run had retries
    retry_run_ids = {
        r.run_id
        for r in db.query(AgentRun).filter(AgentRun.retry_count > 0).all()
    }
    retry_waste_usd = round(
        sum(e.cost_usd for e in events if e.run_id in retry_run_ids), 6
    )

    return CostResponse(
        by_model=by_model,
        by_step=by_step,
        daily=daily_list,
        total_usd=total_usd,
        monthly_projected_usd=monthly_projected_usd,
        retry_waste_usd=retry_waste_usd,
    )
