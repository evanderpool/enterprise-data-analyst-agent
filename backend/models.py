"""Pydantic models for all API request/response shapes."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


# ── Request models ─────────────────────────────────────────────────────────────

class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    stream: bool = True


class EvalRunRequest(BaseModel):
    case_ids: list[int] = Field(default_factory=list)   # empty = run all 50


class FeedbackRequest(BaseModel):
    run_id: str
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = None


# ── Run models ─────────────────────────────────────────────────────────────────

class RunListItem(BaseModel):
    run_id: str
    question: str
    status: str
    error_category: Optional[str]
    sql_generated: Optional[str]
    sql_valid: Optional[bool]
    tables_accessed: Optional[list[str]]
    prompt_version: str
    model_used: str
    total_latency_ms: Optional[int]
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    cost_usd: Optional[float]
    retry_count: int
    created_at: str


class StepDetail(BaseModel):
    step_name: str
    step_order: int
    status: str
    latency_ms: Optional[int]
    input_tokens: int
    output_tokens: int
    model_used: Optional[str]
    created_at: str


class RunDetail(BaseModel):
    run: RunListItem
    steps: list[StepDetail]


class RunListResponse(BaseModel):
    runs: list[RunListItem]
    total: int


# ── Metrics models ─────────────────────────────────────────────────────────────

class MetricsTotals(BaseModel):
    questions: int
    success: int
    failed: int
    blocked: int


class MetricsRates(BaseModel):
    sql_success_rate: float
    execution_success_rate: float
    overall_success_rate: float


class MetricsAverages(BaseModel):
    latency_ms: float
    cost_usd: float
    input_tokens: float
    output_tokens: float
    retry_count: float


class MetricsResponse(BaseModel):
    totals: MetricsTotals
    rates: MetricsRates
    averages: MetricsAverages
    table_frequency: list[dict[str, Any]]
    failure_categories: list[dict[str, Any]]
    daily_volume: list[dict[str, Any]]


# ── Eval models ────────────────────────────────────────────────────────────────

class EvalCase(BaseModel):
    id: int
    question: str
    expected_sql: str
    category: str
    difficulty: str
    expected_chart_type: Optional[str]
    created_at: str


class EvalResultItem(BaseModel):
    id: int
    eval_run_id: str
    eval_case_id: int
    question: str
    actual_sql: Optional[str]
    sql_correctness: Optional[float]
    answer_faithfulness: Optional[float]
    hallucination_risk: Optional[float]
    safety_compliant: Optional[bool]
    pass_fail: Optional[str]
    latency_ms: Optional[int]
    cost_usd: Optional[float]
    prompt_version: Optional[str]
    model_used: Optional[str]
    created_at: str


class EvalRunResponse(BaseModel):
    eval_run_id: str
    status: str


class EvalResultsResponse(BaseModel):
    results: list[EvalResultItem]
    aggregate: dict[str, Any]


# ── Cost models ────────────────────────────────────────────────────────────────

class CostResponse(BaseModel):
    by_model: list[dict[str, Any]]
    by_step: list[dict[str, Any]]
    daily: list[dict[str, Any]]
    total_usd: float
    monthly_projected_usd: float
    retry_waste_usd: float


# ── Governance models ──────────────────────────────────────────────────────────

class GovernanceEntry(BaseModel):
    run_id: Optional[str]
    question: str
    sql_generated: Optional[str]
    tables_accessed: Optional[list[str]]
    sql_valid: Optional[bool]
    status: str
    model_used: str
    retry_count: int
    created_at: str
    is_blocked: bool


class GovernanceResponse(BaseModel):
    entries: list[GovernanceEntry]
    total: int


# ── SSE event payloads (used by agent to construct stream events) ───────────────

class StepEvent(BaseModel):
    step_name: str
    status: str
    elapsed_ms: int


class SqlEvent(BaseModel):
    sql: str
    valid: bool
    tables_accessed: list[str]
    reason: Optional[str] = None


class ResultEvent(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    execution_time_ms: int


class SummaryEvent(BaseModel):
    text: str
    confidence: float


class ChartEvent(BaseModel):
    type: str
    x_key: str
    y_key: str
    title: str


class DoneEvent(BaseModel):
    run_id: str
    total_latency_ms: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    retry_count: int


class ErrorEvent(BaseModel):
    message: str
    step: str
    run_id: str
