"""Load starting data (catalog, customers, order history, stock) into an empty database.

Default source: data/fixtures/ (C2's test data, already in the shared contract format). Later we can point
API_SEED_DIR to P2's data/seed/ without changing anything else.
"""

import json
from pathlib import Path

from sqlmodel import Session, select

from contracts.models import Customer, PastOrder, Product
from db import CustomerRow, OrderLineRow, OrderRow, ProductRow, StockRow


def _load(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def seed_if_empty(session: Session, seed_dir: Path) -> bool:
    """Returns True if data was loaded, False if the database already had products."""
    if session.exec(select(ProductRow)).first() is not None:
        return False

    for raw in _load(seed_dir / "catalog.json"):
        session.add(ProductRow(**Product.model_validate(raw).model_dump()))
    for raw in _load(seed_dir / "customers.json"):
        session.add(CustomerRow(**Customer.model_validate(raw).model_dump()))
    for sku, qty in _load(seed_dir / "stock.json").items():
        session.add(StockRow(sku=sku, quantity_on_hand=float(qty)))
    for raw in _load(seed_dir / "history.json"):
        order = PastOrder.model_validate(raw)
        session.add(
            OrderRow(
                id=order.id,
                customer_id=order.customer_id,
                outlet=order.outlet,
                delivery_date=order.delivery_date,
                status=order.status,
                quote_version=order.quote_version,
                confidence=1.0,
            )
        )
        for line in order.lines:
            session.add(
                OrderLineRow(order_id=order.id, sku=line.sku, quantity=line.quantity, unit=line.unit)
            )
    session.commit()
    return True
