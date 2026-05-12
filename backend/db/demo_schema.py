from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class DemoBase(DeclarativeBase):
    pass


class Region(DemoBase):
    __tablename__ = "regions"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    country = Column(String(50), nullable=False)
    timezone = Column(String(100), nullable=False)


class ProductCategory(DemoBase):
    __tablename__ = "product_categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)


class SalesRep(DemoBase):
    __tablename__ = "sales_reps"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    region_id = Column(Integer, ForeignKey("regions.id"))
    quota = Column(Float, nullable=False)
    hire_date = Column(String(20), nullable=False)


class Customer(DemoBase):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=False, unique=True)
    region_id = Column(Integer, ForeignKey("regions.id"))
    segment = Column(String(50), nullable=False)   # Enterprise | Mid-Market | SMB
    lifetime_value = Column(Float, default=0.0)
    churn_risk = Column(Integer, default=0)        # 0 or 1
    created_at = Column(String(30), nullable=False)


class Product(DemoBase):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    category_id = Column(Integer, ForeignKey("product_categories.id"))
    unit_price = Column(Float, nullable=False)
    cost = Column(Float, nullable=False)
    inventory_count = Column(Integer, nullable=False)
    reorder_level = Column(Integer, nullable=False)


class Order(DemoBase):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"))
    rep_id = Column(Integer, ForeignKey("sales_reps.id"))
    region_id = Column(Integer, ForeignKey("regions.id"))
    status = Column(String(50), nullable=False)    # completed|pending|cancelled|refunded
    total_amount = Column(Float, nullable=False)
    created_at = Column(String(30), nullable=False)
    shipped_at = Column(String(30))                # nullable — null for non-completed


class OrderItem(DemoBase):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    discount_pct = Column(Float, default=0.0)


class InventoryEvent(DemoBase):
    __tablename__ = "inventory_events"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"))
    event_type = Column(String(50), nullable=False)  # sale|restock|adjustment|return
    quantity_delta = Column(Integer, nullable=False)
    created_at = Column(String(30), nullable=False)


class SupportTicket(DemoBase):
    __tablename__ = "support_tickets"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"))
    category = Column(String(100), nullable=False)   # technical|billing|feature_request|account|integration
    priority = Column(String(50), nullable=False)    # low|medium|high|critical
    status = Column(String(50), nullable=False)      # open|in_progress|resolved|closed
    created_at = Column(String(30), nullable=False)
    resolved_at = Column(String(30))                 # nullable
    csat_score = Column(Integer)                     # 1-5, nullable — only set when resolved


# Used by validator and executor at startup to build the table allowlist
DEMO_TABLE_NAMES: set[str] = {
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
