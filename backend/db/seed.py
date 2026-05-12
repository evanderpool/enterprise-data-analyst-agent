"""
Seed script — generates demo.db with synthetic enterprise data.

Run from the backend/ directory:
    python -m db.seed
    python -m db.seed --output ../data/demo.db
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import datetime, timedelta

import pandas as pd
from faker import Faker
from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from db.demo_schema import DemoBase

SEED = 42
fake = Faker("en_US")
Faker.seed(SEED)
random.seed(SEED)

START_DATE = datetime(2024, 1, 1)
END_DATE = datetime(2026, 4, 30)
CHURN_CUTOFF = datetime(2026, 2, 1)   # no orders after this = churn risk


# ── Static reference data ─────────────────────────────────────────────────────

REGIONS = [
    (1, "Northeast",      "US", "America/New_York"),
    (2, "Southeast",      "US", "America/New_York"),
    (3, "Midwest",        "US", "America/Chicago"),
    (4, "Southwest",      "US", "America/Denver"),
    (5, "West Coast",     "US", "America/Los_Angeles"),
    (6, "Canada",         "CA", "America/Toronto"),
    (7, "UK & Ireland",   "GB", "Europe/London"),
    (8, "Western Europe", "DE", "Europe/Berlin"),
    (9, "Asia Pacific",   "SG", "Asia/Singapore"),
    (10, "Latin America", "BR", "America/Sao_Paulo"),
]

CATEGORIES = [
    (1,  "Software",           "Enterprise software licenses and subscriptions"),
    (2,  "Hardware",           "Computing and networking hardware"),
    (3,  "Cloud Services",     "Cloud infrastructure and SaaS products"),
    (4,  "Professional Svcs",  "Consulting, implementation, and support"),
    (5,  "Security",           "Cybersecurity products and services"),
    (6,  "Analytics",          "Data analytics and BI tools"),
    (7,  "Networking",         "Network equipment and management"),
    (8,  "Storage",            "Data storage solutions"),
    (9,  "Collaboration",      "Communication and collaboration tools"),
    (10, "DevOps",             "Development and operations tooling"),
    (11, "AI/ML Platform",     "Artificial intelligence and machine learning platforms"),
    (12, "Database",           "Database management systems"),
    (13, "Integration",        "API management and integration tools"),
    (14, "Monitoring",         "System and application monitoring"),
    (15, "Backup & Recovery",  "Backup and disaster recovery solutions"),
    (16, "Identity & Access",  "Identity and access management"),
    (17, "Compliance",         "Regulatory compliance and audit tools"),
    (18, "Training",           "Technical training and certification"),
    (19, "Productivity",       "Business productivity software"),
    (20, "Support Contracts",  "Extended support and maintenance contracts"),
]

SEGMENTS = ["Enterprise", "Mid-Market", "SMB"]
SEGMENT_WEIGHTS = [0.10, 0.30, 0.60]   # 10% Enterprise, 30% Mid-Market, 60% SMB

ORDER_STATUSES = ["completed", "pending", "cancelled", "refunded"]
ORDER_STATUS_WEIGHTS = [0.70, 0.15, 0.10, 0.05]

TICKET_CATEGORIES = ["technical", "billing", "feature_request", "account", "integration"]
TICKET_PRIORITIES = ["low", "medium", "high", "critical"]
TICKET_PRIORITY_WEIGHTS = [0.30, 0.40, 0.20, 0.10]
TICKET_STATUSES_OPEN = ["open", "in_progress"]
TICKET_STATUSES_RESOLVED = ["resolved", "closed"]

INVENTORY_EVENT_TYPES = ["sale", "restock", "adjustment", "return"]

# Monthly volume multiplier (index 0 = Jan, 11 = Dec)
MONTHLY_WEIGHTS = [0.65, 0.65, 0.75, 0.85, 0.90, 0.95,
                   0.95, 1.00, 1.10, 1.20, 1.30, 1.55]


# ── Helpers ───────────────────────────────────────────────────────────────────

def rand_date(start: datetime, end: datetime) -> datetime:
    delta = end - start
    return start + timedelta(seconds=random.randint(0, int(delta.total_seconds())))


def weighted_date(start: datetime, end: datetime) -> datetime:
    """Pick a date biased toward Q4 months using MONTHLY_WEIGHTS."""
    # Build a pool of candidate dates weighted by month
    current = start
    month_buckets: list[datetime] = []
    while current <= end:
        weight = MONTHLY_WEIGHTS[current.month - 1]
        count = max(1, int(weight * 10))
        month_buckets.extend([current] * count)
        current += timedelta(days=random.randint(0, 2))
    chosen = random.choice(month_buckets)
    # Add random hours/minutes
    return chosen.replace(
        hour=random.randint(0, 23),
        minute=random.randint(0, 59),
        second=random.randint(0, 59),
    )


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# ── Generators ────────────────────────────────────────────────────────────────

def gen_regions() -> pd.DataFrame:
    return pd.DataFrame(REGIONS, columns=["id", "name", "country", "timezone"])


def gen_product_categories() -> pd.DataFrame:
    return pd.DataFrame(CATEGORIES, columns=["id", "name", "description"])


def gen_sales_reps(n: int = 50) -> pd.DataFrame:
    region_ids = [r[0] for r in REGIONS]
    rows = []
    for i in range(1, n + 1):
        region = random.choice(region_ids)
        hire = rand_date(datetime(2018, 1, 1), datetime(2023, 12, 31))
        # Annual quota: $800k–$2.5M depending on region
        quota = round(random.uniform(800_000, 2_500_000), 2)
        rows.append({
            "id": i,
            "name": fake.name(),
            "region_id": region,
            "quota": quota,
            "hire_date": hire.strftime("%Y-%m-%d"),
        })
    return pd.DataFrame(rows)


def gen_customers(n: int = 500) -> pd.DataFrame:
    region_ids = [r[0] for r in REGIONS]
    emails_seen: set[str] = set()
    rows = []
    for i in range(1, n + 1):
        segment = random.choices(SEGMENTS, weights=SEGMENT_WEIGHTS)[0]
        email = fake.unique.email()
        emails_seen.add(email)
        created = rand_date(datetime(2020, 1, 1), datetime(2024, 6, 30))
        rows.append({
            "id": i,
            "name": fake.company() if segment == "Enterprise" else fake.name(),
            "email": email,
            "region_id": random.choice(region_ids),
            "segment": segment,
            "lifetime_value": 0.0,    # updated after orders
            "churn_risk": 0,          # updated after orders
            "created_at": fmt(created),
        })
    return pd.DataFrame(rows)


def gen_products(n: int = 200) -> pd.DataFrame:
    cat_ids = [c[0] for c in CATEGORIES]
    product_name_templates = [
        "{adj} {noun} Suite",
        "{noun} Pro",
        "{noun} Enterprise Edition",
        "{adj} {noun} Platform",
        "{noun} Manager",
        "{noun} Analytics",
        "{adj} {noun} Cloud",
        "{noun} Gateway",
        "{noun} Hub",
        "{adj} {noun} Sentinel",
    ]
    adjs = ["Apex", "Nova", "Nexus", "Pulse", "Vertex", "Core", "Prime",
            "Fusion", "Atlas", "Orbit", "Quantum", "Titan", "Vantage", "Pinnacle"]
    nouns = ["Data", "Network", "Security", "Identity", "Deploy", "Monitor",
             "Backup", "Sync", "Cloud", "API", "Pipeline", "Workflow",
             "Insight", "Audit", "Access", "Shield", "Vault", "Signal"]
    seen_names: set[str] = set()
    rows = []
    for i in range(1, n + 1):
        while True:
            tmpl = random.choice(product_name_templates)
            name = tmpl.format(adj=random.choice(adjs), noun=random.choice(nouns))
            suffix = f" {random.randint(2, 9)}.{random.randint(0, 9)}" if name in seen_names else ""
            name = name + suffix
            if name not in seen_names:
                seen_names.add(name)
                break

        unit_price = round(random.choice([
            random.uniform(49, 299),       # low tier
            random.uniform(299, 1499),     # mid tier
            random.uniform(1499, 9999),    # high tier
        ]), 2)
        cost = round(unit_price * random.uniform(0.20, 0.55), 2)
        reorder = random.randint(10, 100)
        # ~20% of products start below reorder level
        if random.random() < 0.20:
            inventory = random.randint(0, reorder - 1)
        else:
            inventory = random.randint(reorder, reorder * 5)

        rows.append({
            "id": i,
            "name": name,
            "category_id": random.choice(cat_ids),
            "unit_price": unit_price,
            "cost": cost,
            "inventory_count": inventory,
            "reorder_level": reorder,
        })
    return pd.DataFrame(rows)


def gen_orders(
    n: int,
    customers: pd.DataFrame,
    reps: pd.DataFrame,
) -> pd.DataFrame:
    rep_ids = reps["id"].tolist()
    rows = []
    for i in range(1, n + 1):
        cust = customers.sample(1).iloc[0]
        rep_id = random.choice(rep_ids)
        status = random.choices(ORDER_STATUSES, weights=ORDER_STATUS_WEIGHTS)[0]

        created = weighted_date(START_DATE, END_DATE)

        if status == "completed":
            ship_delta = timedelta(days=random.randint(1, 5))
            shipped_at = fmt(created + ship_delta)
        elif status == "refunded":
            ship_delta = timedelta(days=random.randint(1, 3))
            shipped_at = fmt(created + ship_delta)
        else:
            shipped_at = None

        # Order total varies by segment
        if cust["segment"] == "Enterprise":
            total = round(random.uniform(5_000, 50_000), 2)
        elif cust["segment"] == "Mid-Market":
            total = round(random.uniform(1_000, 15_000), 2)
        else:
            total = round(random.uniform(200, 5_000), 2)

        rows.append({
            "id": i,
            "customer_id": int(cust["id"]),
            "rep_id": rep_id,
            "region_id": int(cust["region_id"]),
            "status": status,
            "total_amount": total,
            "created_at": fmt(created),
            "shipped_at": shipped_at,
        })
    return pd.DataFrame(rows)


def gen_order_items(
    orders: pd.DataFrame,
    products: pd.DataFrame,
    target_total: int = 20_000,
) -> pd.DataFrame:
    product_ids = products["id"].tolist()
    product_prices = dict(zip(products["id"], products["unit_price"]))

    rows = []
    item_id = 1
    # Distribute items across orders; avg 4 items per order
    for _, order in orders.iterrows():
        n_items = random.choices([1, 2, 3, 4, 5, 6], weights=[5, 15, 25, 30, 15, 10])[0]
        used_products: set[int] = set()
        for _ in range(n_items):
            pid = random.choice(product_ids)
            while pid in used_products:
                pid = random.choice(product_ids)
            used_products.add(pid)
            qty = random.randint(1, 10)
            price = product_prices[pid]
            discount = random.choice([0.0, 0.0, 0.0, 0.05, 0.10, 0.15, 0.20])
            rows.append({
                "id": item_id,
                "order_id": int(order["id"]),
                "product_id": pid,
                "quantity": qty,
                "unit_price": price,
                "discount_pct": discount,
            })
            item_id += 1
    return pd.DataFrame(rows)


def gen_inventory_events(
    products: pd.DataFrame,
    n: int = 3_000,
) -> pd.DataFrame:
    product_ids = products["id"].tolist()
    event_weights = [0.50, 0.30, 0.10, 0.10]   # sale|restock|adjustment|return
    rows = []
    for i in range(1, n + 1):
        pid = random.choice(product_ids)
        event_type = random.choices(INVENTORY_EVENT_TYPES, weights=event_weights)[0]
        if event_type == "sale":
            delta = -random.randint(1, 20)
        elif event_type == "restock":
            delta = random.randint(50, 500)
        elif event_type == "return":
            delta = random.randint(1, 5)
        else:
            delta = random.choice([-5, -3, -1, 1, 3, 5])

        created = rand_date(START_DATE, END_DATE)
        rows.append({
            "id": i,
            "product_id": pid,
            "event_type": event_type,
            "quantity_delta": delta,
            "created_at": fmt(created),
        })
    return pd.DataFrame(rows)


def gen_support_tickets(customers: pd.DataFrame, n: int = 2_000) -> pd.DataFrame:
    rows = []
    resolved_ratio = 0.60   # 60% resolved, 40% open
    for i in range(1, n + 1):
        cust_id = int(customers.sample(1).iloc[0]["id"])
        category = random.choice(TICKET_CATEGORIES)
        priority = random.choices(TICKET_PRIORITIES, weights=TICKET_PRIORITY_WEIGHTS)[0]
        created = rand_date(START_DATE, END_DATE)
        is_resolved = random.random() < resolved_ratio

        if is_resolved:
            status = random.choice(TICKET_STATUSES_RESOLVED)
            resolve_hours = {
                "low": random.randint(24, 120),
                "medium": random.randint(8, 48),
                "high": random.randint(2, 24),
                "critical": random.randint(1, 8),
            }[priority]
            resolved_at = fmt(created + timedelta(hours=resolve_hours))
            csat = random.choices([1, 2, 3, 4, 5], weights=[5, 10, 20, 35, 30])[0]
        else:
            status = random.choice(TICKET_STATUSES_OPEN)
            resolved_at = None
            csat = None

        rows.append({
            "id": i,
            "customer_id": cust_id,
            "category": category,
            "priority": priority,
            "status": status,
            "created_at": fmt(created),
            "resolved_at": resolved_at,
            "csat_score": csat,
        })
    return pd.DataFrame(rows)


# ── Derived field updates ──────────────────────────────────────────────────────

def update_customer_lifetime_values(
    customers: pd.DataFrame,
    orders: pd.DataFrame,
) -> pd.DataFrame:
    completed = orders[orders["status"].isin(["completed", "refunded"])]
    ltv = completed.groupby("customer_id")["total_amount"].sum().reset_index()
    ltv.columns = ["id", "lifetime_value"]
    customers = customers.merge(ltv, on="id", how="left", suffixes=("_old", ""))
    customers["lifetime_value"] = customers["lifetime_value"].fillna(0.0).round(2)
    customers = customers.drop(columns=["lifetime_value_old"], errors="ignore")
    return customers


def update_churn_risk(customers: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    cutoff_str = CHURN_CUTOFF.strftime("%Y-%m-%d %H:%M:%S")
    recent = orders[orders["created_at"] >= cutoff_str]
    active_ids = set(recent["customer_id"].unique())
    customers["churn_risk"] = customers["id"].apply(
        lambda cid: 0 if cid in active_ids else 1
    )
    return customers


# ── Main ──────────────────────────────────────────────────────────────────────

def seed(output_path: str) -> None:
    print(f"Seeding demo.db -> {output_path}")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    if os.path.exists(output_path):
        os.remove(output_path)

    engine = create_engine(f"sqlite:///{output_path}")
    DemoBase.metadata.create_all(engine)

    print("  Generating reference data...")
    regions_df = gen_regions()
    cats_df = gen_product_categories()

    print("  Generating sales reps (50)...")
    reps_df = gen_sales_reps(50)

    print("  Generating customers (500)...")
    customers_df = gen_customers(500)

    print("  Generating products (200)...")
    products_df = gen_products(200)

    print("  Generating orders (5 000)...")
    orders_df = gen_orders(5_000, customers_df, reps_df)

    print("  Generating order items (~20 000)...")
    items_df = gen_order_items(orders_df, products_df)

    print("  Generating inventory events (3 000)...")
    inv_df = gen_inventory_events(products_df, 3_000)

    print("  Generating support tickets (2 000)...")
    tickets_df = gen_support_tickets(customers_df, 2_000)

    print("  Computing derived fields...")
    customers_df = update_customer_lifetime_values(customers_df, orders_df)
    customers_df = update_churn_risk(customers_df, orders_df)

    print("  Writing to SQLite...")
    with engine.begin() as conn:
        regions_df.to_sql("regions",           conn, if_exists="append", index=False)
        cats_df.to_sql("product_categories",   conn, if_exists="append", index=False)
        reps_df.to_sql("sales_reps",           conn, if_exists="append", index=False)
        customers_df.to_sql("customers",       conn, if_exists="append", index=False)
        products_df.to_sql("products",         conn, if_exists="append", index=False)
        orders_df.to_sql("orders",             conn, if_exists="append", index=False)
        items_df.to_sql("order_items",         conn, if_exists="append", index=False)
        inv_df.to_sql("inventory_events",      conn, if_exists="append", index=False)
        tickets_df.to_sql("support_tickets",   conn, if_exists="append", index=False)

    # Quick sanity check
    with engine.connect() as conn:
        for table in ["regions", "product_categories", "sales_reps", "customers",
                       "products", "orders", "order_items", "inventory_events",
                       "support_tickets"]:
            count = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            print(f"    {table}: {count:,} rows")
        below_reorder = conn.execute(
            text("SELECT COUNT(*) FROM products WHERE inventory_count < reorder_level")
        ).scalar()
        churn_count = conn.execute(
            text("SELECT COUNT(*) FROM customers WHERE churn_risk = 1")
        ).scalar()

    print(f"\n  Products below reorder level: {below_reorder}")
    print(f"  Customers at churn risk:       {churn_count}")
    print(f"\nDone. demo.db written to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the demo enterprise database")
    parser.add_argument(
        "--output",
        default="../data/demo.db",
        help="Output path for demo.db (default: ../data/demo.db)",
    )
    args = parser.parse_args()
    seed(args.output)
