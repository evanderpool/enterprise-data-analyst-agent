"""Prompt registry with explicit version IDs.

Bump CURRENT_PROMPT_VERSION whenever any prompt changes.
Every agent_run and eval_result stores the version — this is what makes
the eval regression dashboard meaningful across prompt changes.
"""
from __future__ import annotations

CURRENT_PROMPT_VERSION = "v1.0.0"

PROMPT_REGISTRY: dict[str, dict[str, str]] = {
    "v1.0.0": {
        "table_selection": (
            "You are a database analyst. Given the following database schema, "
            "identify which tables are needed to answer the user's question.\n\n"
            "Schema:\n{schema}\n\n"
            "Question: {question}\n\n"
            "Return a JSON array of table names only. Example: [\"orders\", \"customers\"]\n"
            "Return only the JSON array, no explanation."
        ),
        "sql_generation": (
            "You are a SQL expert working with a SQLite database.\n\n"
            "Database schema for the relevant tables:\n{schema}\n\n"
            "User question: {question}\n"
            "{retry_context}"
            "Write a valid SQLite SELECT query to answer this question.\n"
            "Rules:\n"
            "- Only use SELECT statements\n"
            "- Only reference tables: {tables}\n"
            "- Use table aliases for readability\n"
            "- Include appropriate JOINs, GROUP BY, ORDER BY as needed\n"
            "- Do not add LIMIT (it will be enforced automatically)\n\n"
            "Return only the SQL query, no explanation or markdown."
        ),
        "summary_generation": (
            "You are a business analyst writing an executive summary.\n\n"
            "The user asked: {question}\n\n"
            "SQL query result (first {sample_rows} rows shown):\n{result_sample}\n\n"
            "Write a 2-3 sentence executive summary of the findings.\n"
            "Rules:\n"
            "- Be specific: include actual numbers, percentages, or dates from the data\n"
            "- Do not speculate or include information not present in the data\n"
            "- Write in present tense, professional tone\n"
            "- Do not mention SQL or the query itself\n\n"
            "Return only the summary text."
        ),
        "chart_recommendation": (
            "Given a SQL query result with the following columns: {columns}\n"
            "Row count: {row_count}\n"
            "Sample data: {sample_data}\n\n"
            "Choose the best chart type to visualize this data.\n"
            "Options: bar, line, pie, scatter, table_only\n\n"
            "Guidelines:\n"
            "- line: time series data (dates/months as x-axis)\n"
            "- bar: categorical comparisons (top N, by category/region)\n"
            "- pie: proportion/share data (≤8 categories)\n"
            "- scatter: two numeric dimensions with correlation\n"
            "- table_only: complex multi-column results with no clear chart\n\n"
            "Return JSON only:\n"
            "{{\"type\": \"bar\", \"x_key\": \"column_name\", \"y_key\": \"column_name\", "
            "\"title\": \"Chart title\"}}"
        ),
    }
}


def get_prompt(version: str, name: str) -> str:
    if version not in PROMPT_REGISTRY:
        raise ValueError(f"Unknown prompt version: {version}")
    if name not in PROMPT_REGISTRY[version]:
        raise ValueError(f"Unknown prompt name '{name}' in version {version}")
    return PROMPT_REGISTRY[version][name]


def get_current_prompts() -> dict[str, str]:
    return PROMPT_REGISTRY[CURRENT_PROMPT_VERSION]
