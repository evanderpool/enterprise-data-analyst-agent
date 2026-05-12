"""LangGraph agent state — all fields use JSON-serializable Python primitives
so LangGraph's checkpointing and LangSmith tracing work without custom serializers."""
from __future__ import annotations

from typing import Optional, TypedDict


class ValidationResult(TypedDict):
    valid: bool
    reason: str
    tables_accessed: list[str]


class QueryResult(TypedDict):
    success: bool
    columns: list[str]
    rows: list[list]
    row_count: int
    error: Optional[str]
    execution_time_ms: int


class StepLog(TypedDict):
    step_name: str
    step_order: int
    status: str          # running|completed|failed
    latency_ms: int
    input_tokens: int
    output_tokens: int
    model_used: Optional[str]


class ChartConfig(TypedDict):
    type: str            # bar|line|pie|scatter|table_only
    x_key: str
    y_key: str
    title: str


class AgentState(TypedDict):
    run_id: str
    question: str
    prompt_version: str

    # Schema phase
    schema: dict                          # {table_name: [{col, type}, ...]}
    selected_tables: list[str]

    # SQL phase
    generated_sql: str
    sql_validation: Optional[ValidationResult]
    retry_count: int
    last_error: Optional[str]

    # Execution phase
    query_result: Optional[QueryResult]

    # Response phase
    summary: str
    chart_config: Optional[ChartConfig]
    confidence: float

    # Telemetry — accumulated across all nodes
    steps: list[StepLog]
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
