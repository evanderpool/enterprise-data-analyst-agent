import os
import sqlite3
import time
from typing import Any

import sqlglot
from sqlglot import exp


class QueryTimeoutError(Exception):
    pass


class QueryExecutionError(Exception):
    pass


class ReadOnlyExecutor:
    def __init__(self, db_path: str, timeout_seconds: int = 10, max_rows: int = 500):
        self.db_path = db_path
        self.timeout_seconds = timeout_seconds
        self.max_rows = max_rows

    def execute(self, sql: str) -> dict[str, Any]:
        sql_limited = self._inject_limit(sql)
        abs_path = os.path.abspath(self.db_path)
        start = time.time()

        conn = sqlite3.connect(
            f"file:{abs_path}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row

        deadline = start + self.timeout_seconds

        def _progress():
            # Called every ~100 SQLite VM instructions — interrupt if past deadline
            return 1 if time.time() > deadline else 0

        conn.set_progress_handler(_progress, 100)

        try:
            cursor = conn.cursor()
            cursor.execute(sql_limited)
            raw_rows = cursor.fetchall()
        except sqlite3.OperationalError as e:
            conn.close()
            msg = str(e)
            if "interrupted" in msg:
                raise QueryTimeoutError(
                    f"Query timed out after {self.timeout_seconds}s"
                )
            raise QueryExecutionError(msg)
        finally:
            conn.close()

        elapsed_ms = int((time.time() - start) * 1000)

        if not raw_rows:
            return {
                "columns": [],
                "rows": [],
                "row_count": 0,
                "execution_time_ms": elapsed_ms,
            }

        columns = list(raw_rows[0].keys())
        rows = [list(r) for r in raw_rows]

        return {
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "execution_time_ms": elapsed_ms,
        }

    def _inject_limit(self, sql: str) -> str:
        """Add or cap LIMIT clause using sqlglot AST so it handles edge cases correctly."""
        try:
            parsed = sqlglot.parse_one(sql, dialect="sqlite")
            if not isinstance(parsed, exp.Select):
                return sql

            existing = parsed.find(exp.Limit)
            if existing:
                literal = existing.find(exp.Literal)
                if literal and int(literal.name) > self.max_rows:
                    existing.set("expression", exp.Literal.number(self.max_rows))
            else:
                parsed = parsed.limit(self.max_rows)

            return parsed.sql(dialect="sqlite")
        except Exception:
            # Fallback: append LIMIT via string (validator already approved this SQL)
            stripped = sql.rstrip().rstrip(";")
            return f"{stripped} LIMIT {self.max_rows}"
