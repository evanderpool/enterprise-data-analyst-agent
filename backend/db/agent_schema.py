from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey
from sqlalchemy.orm import DeclarativeBase


class AgentBase(DeclarativeBase):
    pass


class AgentRun(AgentBase):
    __tablename__ = "agent_runs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), unique=True, nullable=False)
    question = Column(Text, nullable=False)
    status = Column(String(50), nullable=False)       # success|failed|blocked
    error_category = Column(String(100))              # sql_parse_error|execution_error|max_retries|blocked_query
    sql_generated = Column(Text)
    sql_valid = Column(Integer)                       # 0 or 1
    tables_accessed = Column(Text)                    # JSON array string
    prompt_version = Column(String(50), nullable=False)
    model_used = Column(String(100), nullable=False)
    total_latency_ms = Column(Integer)
    input_tokens = Column(Integer)
    output_tokens = Column(Integer)
    cost_usd = Column(Float)
    retry_count = Column(Integer, default=0)
    created_at = Column(String(30), nullable=False)


class AgentStep(AgentBase):
    __tablename__ = "agent_steps"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), ForeignKey("agent_runs.run_id"), nullable=False)
    step_name = Column(String(100), nullable=False)
    step_order = Column(Integer, nullable=False)
    status = Column(String(50), nullable=False)       # running|completed|failed
    latency_ms = Column(Integer)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    model_used = Column(String(100))
    input_payload = Column(Text)                      # JSON
    output_payload = Column(Text)                     # JSON
    created_at = Column(String(30), nullable=False)


class BlockedQuery(AgentBase):
    __tablename__ = "blocked_queries"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36))
    question = Column(Text, nullable=False)
    attempted_sql = Column(Text, nullable=False)
    block_reason = Column(String(500), nullable=False)
    created_at = Column(String(30), nullable=False)


class CostEvent(AgentBase):
    __tablename__ = "cost_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), nullable=False)
    step_name = Column(String(100), nullable=False)
    model_used = Column(String(100), nullable=False)
    input_tokens = Column(Integer, nullable=False)
    output_tokens = Column(Integer, nullable=False)
    cost_usd = Column(Float, nullable=False)
    created_at = Column(String(30), nullable=False)


class EvalCase(AgentBase):
    __tablename__ = "eval_cases"
    id = Column(Integer, primary_key=True, autoincrement=True)
    question = Column(Text, nullable=False)
    expected_sql = Column(Text, nullable=False)
    category = Column(String(50), nullable=False)     # sales|customers|products|operations|finance
    difficulty = Column(String(50), nullable=False)   # easy|medium|hard
    expected_chart_type = Column(String(50))
    created_at = Column(String(30), nullable=False)


class EvalResult(AgentBase):
    __tablename__ = "eval_results"
    id = Column(Integer, primary_key=True, autoincrement=True)
    eval_run_id = Column(String(36), nullable=False)
    eval_case_id = Column(Integer, ForeignKey("eval_cases.id"), nullable=False)
    run_id = Column(String(36))
    actual_sql = Column(Text)
    sql_correctness = Column(Float)
    answer_faithfulness = Column(Float)
    hallucination_risk = Column(Float)
    safety_compliant = Column(Integer)
    latency_ms = Column(Integer)
    cost_usd = Column(Float)
    prompt_version = Column(String(50))
    model_used = Column(String(100))
    pass_fail = Column(String(10))
    created_at = Column(String(30), nullable=False)


class Feedback(AgentBase):
    __tablename__ = "feedback"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), nullable=False)
    rating = Column(Integer)
    comment = Column(Text)
    created_at = Column(String(30), nullable=False)
