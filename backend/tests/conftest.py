import sys
import os

# Make sure backend/ is on the path regardless of how pytest is invoked
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from safety.validator import set_allowed_tables


DEMO_TABLES = {
    "regions",
    "product_categories",
    "sales_reps",
    "customers",
    "products",
    "orders",
    "order_items",
    "inventory_events",
    "support_tickets",
}


@pytest.fixture(autouse=True)
def configure_validator():
    """Load the demo table allowlist before each test."""
    set_allowed_tables(DEMO_TABLES)
    yield
    set_allowed_tables(set())   # reset after each test
