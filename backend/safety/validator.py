from __future__ import annotations

from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp


@dataclass
class ValidationResult:
    valid: bool
    reason: str
    tables_accessed: list[str] = field(default_factory=list)


# Node types that must never appear anywhere in the AST — including inside subqueries.
# Covers all mutating and DDL operations. sqlglot parses case-insensitively so
# "DeLeTe" and "DELETE" both produce exp.Delete — string matching can't do this.
_BLOCKED_NODE_TYPES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.TruncateTable,
    exp.Grant,
    exp.Revoke,
    exp.Command,         # catches raw commands like PRAGMA writes, VACUUM, etc.
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
)

# Set by init_databases() at startup from the live schema.
# If empty, table allowlist check is skipped (useful in tests).
_ALLOWED_TABLES: set[str] = set()


def set_allowed_tables(tables: set[str]) -> None:
    global _ALLOWED_TABLES
    _ALLOWED_TABLES = {t.lower() for t in tables}


def get_allowed_tables() -> set[str]:
    return _ALLOWED_TABLES


def validate_sql(sql: str) -> ValidationResult:
    if not sql or not sql.strip():
        return ValidationResult(valid=False, reason="Empty SQL")

    # Use WARN so invalid SQL doesn't raise here — parse errors are caught below.
    statements = sqlglot.parse(sql, dialect="sqlite", error_level=sqlglot.ErrorLevel.WARN)
    if len(statements) != 1:
        return ValidationResult(
            valid=False,
            reason=f"Multiple statements not allowed (got {len(statements)})",
        )

    try:
        parsed = sqlglot.parse_one(sql, dialect="sqlite")
    except sqlglot.errors.ParseError as exc:
        return ValidationResult(valid=False, reason=f"SQL parse error: {exc}")

    # 1. Top-level statement must be SELECT
    if not isinstance(parsed, exp.Select):
        stmt_type = type(parsed).__name__
        return ValidationResult(
            valid=False,
            reason=f"Only SELECT statements allowed (got {stmt_type})",
        )

    # 2. Scan the entire AST for blocked node types (catches subquery injection)
    for blocked_type in _BLOCKED_NODE_TYPES:
        node = parsed.find(blocked_type)
        if node:
            return ValidationResult(
                valid=False,
                reason=f"Blocked operation in query: {type(node).__name__}",
            )

    # 3. Table allowlist — only if the allowlist has been populated.
    #    Exclude CTE names: they are virtual tables defined within the query
    #    itself and will appear in find_all(exp.Table) even though they aren't
    #    real schema tables.
    cte_names = {cte.alias.lower() for cte in parsed.find_all(exp.CTE)}
    tables_in_query = {t.name.lower() for t in parsed.find_all(exp.Table)}
    real_tables = tables_in_query - cte_names

    if _ALLOWED_TABLES:
        unknown = real_tables - _ALLOWED_TABLES
        if unknown:
            return ValidationResult(
                valid=False,
                reason=f"Unknown tables referenced: {', '.join(sorted(unknown))}",
            )

    return ValidationResult(
        valid=True,
        reason="OK",
        tables_accessed=sorted(real_tables),
    )
