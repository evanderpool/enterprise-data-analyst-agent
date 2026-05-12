"""GET /api/metrics — aggregate observability metrics."""
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from db.agent_schema import AgentRun
from db.connection import get_agent_session
from models import MetricsAverages, MetricsRates, MetricsTotals, MetricsResponse

router = APIRouter()


def _check_api_key(x_api_key: str | None = Header(None, alias="X-API-Key")) -> None:
    expected = os.environ.get("API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@router.get("/api/metrics", response_model=MetricsResponse)
def get_metrics(
    db: Session = Depends(get_agent_session),
    _: None = Depends(_check_api_key),
):
    rows: list[AgentRun] = db.query(AgentRun).all()

    total = len(rows)
    success = sum(1 for r in rows if r.status == "success")
    failed = sum(1 for r in rows if r.status == "failed")
    blocked = sum(1 for r in rows if r.status == "blocked")

    # Rates
    sql_attempts = sum(1 for r in rows if r.sql_generated)
    sql_valid = sum(1 for r in rows if r.sql_valid == 1)
    sql_success_rate = round(sql_valid / sql_attempts, 4) if sql_attempts else 0.0
    execution_success_rate = round(success / max(sql_valid, 1), 4) if sql_valid else 0.0
    overall_success_rate = round(success / total, 4) if total else 0.0

    # Averages (only over runs that have values)
    latencies = [r.total_latency_ms for r in rows if r.total_latency_ms is not None]
    costs = [r.cost_usd for r in rows if r.cost_usd is not None]
    input_toks = [r.input_tokens for r in rows if r.input_tokens is not None]
    output_toks = [r.output_tokens for r in rows if r.output_tokens is not None]
    retries = [r.retry_count or 0 for r in rows]

    def _avg(lst: list) -> float:
        return round(sum(lst) / len(lst), 4) if lst else 0.0

    # Table frequency
    table_counter: Counter = Counter()
    for r in rows:
        if r.tables_accessed:
            try:
                tables = json.loads(r.tables_accessed)
                table_counter.update(tables)
            except (ValueError, TypeError):
                pass

    table_frequency = [
        {"table": t, "count": c}
        for t, c in table_counter.most_common(20)
    ]

    # Failure categories
    cat_counter: Counter = Counter()
    for r in rows:
        if r.status != "success" and r.error_category:
            cat_counter[r.error_category] += 1

    failure_categories = [
        {"category": cat, "count": cnt}
        for cat, cnt in cat_counter.most_common()
    ]

    # Daily volume (last 30 days by date prefix of created_at ISO string)
    daily: defaultdict = defaultdict(int)
    for r in rows:
        if r.created_at:
            day = r.created_at[:10]  # "YYYY-MM-DD"
            daily[day] += 1

    daily_volume = [
        {"date": d, "count": c}
        for d, c in sorted(daily.items())[-30:]
    ]

    return MetricsResponse(
        totals=MetricsTotals(questions=total, success=success, failed=failed, blocked=blocked),
        rates=MetricsRates(
            sql_success_rate=sql_success_rate,
            execution_success_rate=execution_success_rate,
            overall_success_rate=overall_success_rate,
        ),
        averages=MetricsAverages(
            latency_ms=_avg(latencies),
            cost_usd=_avg(costs),
            input_tokens=_avg(input_toks),
            output_tokens=_avg(output_toks),
            retry_count=_avg(retries),
        ),
        table_frequency=table_frequency,
        failure_categories=failure_categories,
        daily_volume=daily_volume,
    )
