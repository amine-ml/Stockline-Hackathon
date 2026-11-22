"""LocalMemory: the `Memory` interface from contracts/models.py, backed by JSON files.

Used by the Core pair for tests and the offline demo. The Platform pair implements the same interface on
the real database, so `process()` works the same with both.
"""

from __future__ import annotations

import json
from pathlib import Path

from contracts.models import Customer, PastOrder, Product

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"


def _digits(phone: str) -> str:
    """Compare phone numbers on their last 9 digits, so +33 6…, 06… and whatsapp:+33 6… all match."""
    return "".join(c for c in phone if c.isdigit())[-9:]


class LocalMemory:
    def __init__(self, folder: Path | str = FIXTURES):
        folder = Path(folder)
        self._catalog = [Product(**p) for p in json.loads((folder / "catalog.json").read_text(encoding="utf-8"))]
        self._customers = [Customer(**c) for c in json.loads((folder / "customers.json").read_text(encoding="utf-8"))]
        self._history = [PastOrder(**o) for o in json.loads((folder / "history.json").read_text(encoding="utf-8"))]
        self._stock: dict[str, float] = json.loads((folder / "stock.json").read_text(encoding="utf-8"))

    # ----- Memory interface -----

    def catalog(self) -> list[Product]:
        return list(self._catalog)

    def customer_by_phone(self, phone: str) -> Customer | None:
        key = _digits(phone)
        return next((c for c in self._customers if _digits(c.phone) == key), None)

    def order_history(self, customer_id: str, limit: int = 20) -> list[PastOrder]:
        """Past orders of this customer (not open quotes), newest first."""
        orders = [o for o in self._history if o.customer_id == customer_id and o.status != "quote_sent"]
        orders.sort(key=lambda o: (o.delivery_date is not None, o.delivery_date), reverse=True)
        return orders[:limit]

    def stock(self, sku: str) -> float | None:
        return self._stock.get(sku)

    def open_quotes(self, customer_id: str) -> list[PastOrder]:
        quotes = [o for o in self._history if o.customer_id == customer_id and o.status == "quote_sent"]
        quotes.sort(key=lambda o: (o.delivery_date is not None, o.delivery_date), reverse=True)
        return quotes

    # ----- helpers (not part of the contract) -----

    def customer_by_id(self, customer_id: str) -> Customer | None:
        return next((c for c in self._customers if c.id == customer_id), None)
