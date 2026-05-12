"""Eval scoring — two independent methods.

1. score_sql_correctness  — result-set comparison against demo.db (not string matching).
   This catches semantic equivalence: different SQL, same data = high score.
   Scoring: Jaccard column overlap (30%) + sorted-row match fraction (70%).

2. score_answer_quality   — LLM-as-judge for faithfulness and hallucination risk.
   Uses claude-haiku for cost efficiency. Returns (faithfulness, hallucination_risk).
"""
from __future__ import annotations

import json
import os
import sqlite3
from typing import Optional

import anthropic
import pandas as pd


# ── Result-set correctness ─────────────────────────────────────────────────────

def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Lowercase column names; round floats to 2dp; convert all to string."""
    out = df.rename(columns=str.lower).copy()
    for col in out.columns:
        if pd.api.types.is_float_dtype(out[col]):
            out[col] = out[col].round(2)
        out[col] = out[col].astype(str)
    return out


def score_sql_correctness(expected_sql: str, actual_sql: str, db_path: str) -> float:
    """Compare result sets of expected and actual SQL against demo.db.

    Returns 0.0–1.0. Uses result-set comparison so semantically equivalent
    SQL (different aliases, different JOIN order) can still score high.

    Algorithm:
      col_score  = |expected_cols ∩ actual_cols| / |expected_cols ∪ actual_cols|  (Jaccard)
      row_score  = fraction of rows that match after sorting (on common columns)
      final      = col_score * 0.3 + row_score * 0.7
    """
    if not actual_sql or not actual_sql.strip():
        return 0.0

    abs_path = os.path.abspath(db_path)
    conn = sqlite3.connect(f"file:{abs_path}?mode=ro", uri=True)
    try:
        try:
            expected_df = pd.read_sql_query(expected_sql, conn)
        except Exception:
            return 0.0  # bad expected SQL — misconfigured eval case

        try:
            actual_df = pd.read_sql_query(actual_sql, conn)
        except Exception:
            return 0.0  # agent SQL failed to execute
    finally:
        conn.close()

    # Both empty → perfect
    if expected_df.empty and actual_df.empty:
        return 1.0

    # One empty, one not
    if expected_df.empty or actual_df.empty:
        return 0.0

    # Column comparison (Jaccard, case-insensitive)
    exp_cols = {c.lower() for c in expected_df.columns}
    act_cols = {c.lower() for c in actual_df.columns}
    union = exp_cols | act_cols
    col_score = len(exp_cols & act_cols) / len(union) if union else 0.0

    if col_score == 0.0:
        return 0.0

    # Row comparison — only on shared columns, normalized, sorted
    common = sorted(exp_cols & act_cols)
    try:
        exp_norm = _normalize(expected_df)[common].sort_values(by=common).reset_index(drop=True)
        act_norm = _normalize(actual_df)[common].sort_values(by=common).reset_index(drop=True)

        if exp_norm.shape[0] != act_norm.shape[0]:
            # Different row counts — partial credit based on size overlap
            n_min = min(len(exp_norm), len(act_norm))
            n_max = max(len(exp_norm), len(act_norm))
            row_score = 0.5 * n_min / n_max
        else:
            row_score = float((exp_norm == act_norm).all(axis=1).mean())
    except Exception:
        row_score = 0.0

    return round(col_score * 0.3 + row_score * 0.7, 3)


# ── LLM-as-judge ──────────────────────────────────────────────────────────────

_JUDGE_PROMPT = """\
You are evaluating an AI-generated business insight for accuracy and hallucination risk.

The user asked: {question}

SQL query result (first {sample_rows} rows shown):
{result_sample}

AI-generated summary:
{summary}

Score the following on a scale of 0.0 to 1.0:
- faithfulness: Does the summary accurately reflect what the data shows? (1.0 = fully accurate)
- hallucination_risk: Does the summary make claims not supported by the data? (0.0 = no risk, 1.0 = high risk)

Return JSON only, no explanation:
{{"faithfulness": <float>, "hallucination_risk": <float>, "reasoning": "<one sentence>"}}"""

_JUDGE_MODEL = "claude-haiku-4-5-20251001"
_client: Optional[anthropic.Anthropic] = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


def score_answer_quality(
    question: str,
    result_columns: list[str],
    result_rows: list[list],
    summary: str,
    model: str = _JUDGE_MODEL,
) -> tuple[Optional[float], Optional[float]]:
    """LLM-as-judge. Returns (faithfulness, hallucination_risk) or (None, None) on failure.

    Skips evaluation if no summary is provided (agent blocked or failed).
    """
    if not summary or not summary.strip():
        return None, None
    if not result_rows:
        return None, None

    sample_rows = min(20, len(result_rows))
    header = ", ".join(result_columns)
    lines = [", ".join(str(v) for v in row) for row in result_rows[:sample_rows]]
    result_sample = header + "\n" + "\n".join(lines)

    prompt = _JUDGE_PROMPT.format(
        question=question,
        sample_rows=sample_rows,
        result_sample=result_sample,
        summary=summary,
    )

    try:
        msg = _get_client().messages.create(
            model=model,
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = msg.content[0].text.strip()
        parsed = json.loads(raw)
        faithfulness = max(0.0, min(1.0, float(parsed["faithfulness"])))
        hallucination_risk = max(0.0, min(1.0, float(parsed["hallucination_risk"])))
        return round(faithfulness, 3), round(hallucination_risk, 3)
    except Exception:
        return None, None
