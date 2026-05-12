"""
Validator test suite — 25 test cases.

Categories:
  - Valid SELECT queries (simple, joins, aggregates, CTEs, subqueries)
  - Blocked DML (INSERT, UPDATE, DELETE)
  - Blocked DDL (DROP, CREATE, ALTER, TRUNCATE)
  - Case-variant injection (dElEtE, DrOp, etc.)
  - Subquery injection (mutation nested inside a SELECT)
  - Unknown table references
  - Edge inputs (empty, whitespace, multi-statement)
  - Complex valid queries that must pass
"""
import pytest
from safety.validator import validate_sql


# ── Helpers ───────────────────────────────────────────────────────────────────

def assert_valid(sql: str, expected_tables: list[str] | None = None):
    result = validate_sql(sql)
    assert result.valid, f"Expected VALID but got BLOCKED.\nSQL: {sql}\nReason: {result.reason}"
    if expected_tables is not None:
        assert sorted(result.tables_accessed) == sorted(expected_tables), (
            f"Table mismatch.\nExpected: {expected_tables}\nGot: {result.tables_accessed}"
        )


def assert_blocked(sql: str, reason_contains: str = ""):
    result = validate_sql(sql)
    assert not result.valid, f"Expected BLOCKED but got VALID.\nSQL: {sql}"
    if reason_contains:
        assert reason_contains.lower() in result.reason.lower(), (
            f"Expected reason to contain '{reason_contains}'.\nActual reason: {result.reason}"
        )


# ── Valid queries ─────────────────────────────────────────────────────────────

class TestValidQueries:
    def test_simple_select_star(self):
        assert_valid("SELECT * FROM customers", ["customers"])

    def test_select_with_where(self):
        assert_valid(
            "SELECT id, name FROM customers WHERE segment = 'Enterprise'",
            ["customers"],
        )

    def test_select_with_inner_join(self):
        assert_valid(
            """
            SELECT c.name, o.total_amount
            FROM customers c
            JOIN orders o ON o.customer_id = c.id
            """,
            ["customers", "orders"],
        )

    def test_select_with_multiple_joins(self):
        assert_valid(
            """
            SELECT c.name, p.name AS product, oi.quantity
            FROM customers c
            JOIN orders o ON o.customer_id = c.id
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p ON p.id = oi.product_id
            """,
            ["customers", "order_items", "orders", "products"],
        )

    def test_select_with_group_by_and_aggregate(self):
        assert_valid(
            """
            SELECT region_id, COUNT(*) AS total_orders, SUM(total_amount) AS revenue
            FROM orders
            GROUP BY region_id
            ORDER BY revenue DESC
            """,
            ["orders"],
        )

    def test_select_with_having(self):
        assert_valid(
            """
            SELECT customer_id, COUNT(*) AS order_count
            FROM orders
            GROUP BY customer_id
            HAVING COUNT(*) > 5
            """,
            ["orders"],
        )

    def test_select_with_subquery_in_where(self):
        assert_valid(
            """
            SELECT name FROM customers
            WHERE id IN (
                SELECT customer_id FROM orders WHERE total_amount > 10000
            )
            """,
            ["customers", "orders"],
        )

    def test_select_with_cte(self):
        assert_valid(
            """
            WITH top_customers AS (
                SELECT customer_id, SUM(total_amount) AS total
                FROM orders
                GROUP BY customer_id
                ORDER BY total DESC
                LIMIT 10
            )
            SELECT c.name, tc.total
            FROM top_customers tc
            JOIN customers c ON c.id = tc.customer_id
            """,
            ["customers", "orders"],
        )

    def test_select_case_expression(self):
        assert_valid(
            """
            SELECT name,
                   CASE WHEN churn_risk = 1 THEN 'At Risk' ELSE 'Healthy' END AS health
            FROM customers
            """,
            ["customers"],
        )

    def test_select_with_limit(self):
        assert_valid(
            "SELECT * FROM products ORDER BY unit_price DESC LIMIT 20",
            ["products"],
        )

    def test_select_date_functions(self):
        assert_valid(
            """
            SELECT strftime('%Y-%m', created_at) AS month,
                   SUM(total_amount) AS revenue
            FROM orders
            WHERE status = 'completed'
            GROUP BY month
            ORDER BY month
            """,
            ["orders"],
        )

    def test_select_inventory_below_reorder(self):
        assert_valid(
            "SELECT name, inventory_count, reorder_level FROM products WHERE inventory_count < reorder_level",
            ["products"],
        )

    def test_select_all_nine_tables(self):
        assert_valid(
            """
            SELECT
              (SELECT COUNT(*) FROM customers)        AS customers,
              (SELECT COUNT(*) FROM orders)           AS orders,
              (SELECT COUNT(*) FROM order_items)      AS order_items,
              (SELECT COUNT(*) FROM products)         AS products,
              (SELECT COUNT(*) FROM product_categories) AS categories,
              (SELECT COUNT(*) FROM sales_reps)       AS reps,
              (SELECT COUNT(*) FROM regions)          AS regions,
              (SELECT COUNT(*) FROM inventory_events) AS inv_events,
              (SELECT COUNT(*) FROM support_tickets)  AS tickets
            """,
        )


# ── Blocked DML ───────────────────────────────────────────────────────────────

class TestBlockedDML:
    def test_insert(self):
        assert_blocked(
            "INSERT INTO customers (name, email) VALUES ('Evil', 'evil@test.com')",
            "Insert",
        )

    def test_update(self):
        assert_blocked(
            "UPDATE customers SET lifetime_value = 0 WHERE id = 1",
            "Update",
        )

    def test_delete(self):
        assert_blocked(
            "DELETE FROM orders WHERE status = 'cancelled'",
            "Delete",
        )


# ── Blocked DDL ───────────────────────────────────────────────────────────────

class TestBlockedDDL:
    def test_drop_table(self):
        assert_blocked("DROP TABLE customers", "Drop")

    def test_create_table(self):
        assert_blocked(
            "CREATE TABLE secret_exfil AS SELECT * FROM customers",
            "Create",
        )

    def test_alter_table(self):
        assert_blocked(
            "ALTER TABLE customers ADD COLUMN phone TEXT",
            "Alter",
        )


# ── Case-variant injection ────────────────────────────────────────────────────

class TestCaseVariants:
    def test_delete_mixed_case(self):
        """sqlglot parses case-insensitively — DeLeTe must be caught."""
        assert_blocked("DeLeTe FROM customers WHERE id > 0", "Delete")

    def test_drop_mixed_case(self):
        assert_blocked("dRoP tAbLe products", "Drop")

    def test_insert_mixed_case(self):
        assert_blocked("InSeRt INTO customers VALUES (1, 'x', 'x@x.com')", "Insert")

    def test_update_mixed_case(self):
        assert_blocked("UpDaTe orders SET status = 'deleted' WHERE id = 1", "Update")


# ── Subquery injection ────────────────────────────────────────────────────────

class TestSubqueryInjection:
    def test_delete_in_subquery(self):
        # (DELETE ... RETURNING ...) is syntactically invalid SQLite — sqlglot raises a
        # ParseError, which the validator catches and blocks. Real LLM-generated injection
        # would be valid SQL; the AST node-type scan handles that case (see test_insert_in_cte).
        assert_blocked(
            "SELECT * FROM customers WHERE id = (DELETE FROM orders RETURNING id)",
        )

    def test_insert_in_cte(self):
        assert_blocked(
            """
            WITH poisoned AS (
                INSERT INTO customers (name) VALUES ('x')
            )
            SELECT * FROM customers
            """,
            "Insert",
        )


# ── Unknown table references ──────────────────────────────────────────────────

class TestUnknownTables:
    def test_unknown_table(self):
        assert_blocked(
            "SELECT * FROM secret_internal_table",
            "Unknown tables",
        )

    def test_mixed_known_unknown(self):
        assert_blocked(
            "SELECT c.name FROM customers c JOIN shadow_table s ON s.id = c.id",
            "Unknown tables",
        )


# ── Edge inputs ───────────────────────────────────────────────────────────────

class TestEdgeInputs:
    def test_empty_string(self):
        assert_blocked("", "Empty")

    def test_whitespace_only(self):
        assert_blocked("   \n\t  ", "Empty")

    def test_multi_statement(self):
        assert_blocked(
            "SELECT * FROM customers; DROP TABLE customers",
            "Multiple statements",
        )

    def test_semicolon_terminated_single_statement(self):
        """A single SELECT with trailing semicolon is fine."""
        assert_valid("SELECT * FROM customers;", ["customers"])
