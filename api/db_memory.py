"""`Memory` from the shared contract, implemented on the database (Platform side of AGENTS.md section 3).

The Core calls these methods inside process(); it never touches the database directly.
"""

from sqlmodel import Session, select

from contracts.models import Customer, PastOrder, PastOrderLine, Product
from db import CustomerRow, OrderLineRow, OrderRow, ProductRow, StockRow

HISTORY_STATUSES = ("confirmed", "exported")


class DbMemory:
    def __init__(self, session: Session):
        self.session = session

    def catalog(self) -> list[Product]:
        return [Product.model_validate(r.model_dump()) for r in self.session.exec(select(ProductRow))]

    def customer_by_phone(self, phone: str) -> Customer | None:
        row = self.session.exec(select(CustomerRow).where(CustomerRow.phone == phone)).first()
        return Customer.model_validate(row.model_dump()) if row else None

    def order_history(self, customer_id: str, limit: int = 20) -> list[PastOrder]:
        return self._orders(customer_id, HISTORY_STATUSES, limit)

    def stock(self, sku: str) -> float | None:
        row = self.session.get(StockRow, sku)
        return row.quantity_on_hand if row else None

    def open_quotes(self, customer_id: str) -> list[PastOrder]:
        return self._orders(customer_id, ("quote_sent",), 20)

    def _orders(self, customer_id: str, statuses: tuple[str, ...], limit: int) -> list[PastOrder]:
        rows = self.session.exec(
            select(OrderRow)
            .where(OrderRow.customer_id == customer_id, OrderRow.status.in_(statuses))
            .order_by(OrderRow.delivery_date.desc(), OrderRow.created_at.desc())
            .limit(limit)
        ).all()
        result = []
        for o in rows:
            lines = self.session.exec(select(OrderLineRow).where(OrderLineRow.order_id == o.id)).all()
            result.append(
                PastOrder(
                    id=o.id,
                    customer_id=o.customer_id,
                    outlet=o.outlet,
                    delivery_date=o.delivery_date,
                    status=o.status,
                    quote_version=o.quote_version,
                    lines=[
                        PastOrderLine(sku=l.sku, quantity=l.quantity, unit=l.unit)
                        for l in lines
                        if l.sku and l.quantity is not None and l.unit
                    ],
                )
            )
        return result
