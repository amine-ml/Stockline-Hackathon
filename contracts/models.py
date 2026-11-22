"""Shared contract between the Core pair and the Platform pair.

Source of truth for the data exchanged by `process()`. Change only through a dedicated pull request
approved by one person from each pair (see AGENTS.md section 3).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel, Field

Unit = Literal["kg", "g", "piece", "colis", "cagette", "carton", "botte", "douzaine", "litre"]
Flag = Literal[
    "low_confidence",
    "unknown_product",
    "quantity_anomaly",
    "ambiguous_unit",
    "out_of_stock",
]

# Order lifecycle, see AGENTS.md section 3 "Order lifecycle (quote flow)"
OrderStatus = Literal[
    "draft",  # just built by process()
    "needs_review",  # has a flag: the wholesaler checks it before the quote is sent
    "quote_sent",  # quote sent to the customer, waiting for their reply
    "confirmed",  # customer confirmed: the order is placed
    "rejected",  # customer cancelled (or the wholesaler refused)
    "no_reply",  # quote unanswered after the set delay
    "exported",  # sent to an ERP
]


# ---------- Input: what the Platform gives to the Core ----------


class InboundMessage(BaseModel):
    id: str
    channel: Literal["whatsapp", "upload", "email", "call"] = "whatsapp"
    sender_phone: str
    customer_id: str | None = None  # filled by the Platform when the phone is known
    received_at: datetime
    type: Literal["audio", "text", "image"]
    text: str | None = None  # for text messages, or an existing transcript
    media_path: str | None = None  # local path to the downloaded audio / image file


# ---------- Memory: what the Core can ask about the business ----------


class Product(BaseModel):
    sku: str
    name_fr: str
    name_en: str
    aliases: list[str] = []
    unit: Unit  # the selling unit: price, stock and forecasts are in this unit
    pack_size: float | None = None
    # How many selling units one packaging holds, e.g. tomatoes sold per kg: {"cagette": 6, "carton": 10}
    # (2 cagettes = 12 kg). Empty = no known packaging. Used to price quotes, check stock and compare
    # quantities when the customer orders in another unit. Prefer this over pack_size, which doesn't say
    # which packaging it describes.
    conversions: dict[Unit, float] = {}
    variable_weight: bool = False
    price: float | None = None
    supplier_id: str | None = None
    shelf_life_days: int | None = None


class Customer(BaseModel):
    id: str
    name: str
    phone: str
    outlets: list[str] = []
    language: Literal["fr", "en"] = "fr"
    delivery_days: list[str] = []  # e.g. ["mon", "thu"]


class PastOrderLine(BaseModel):
    sku: str
    quantity: float
    unit: Unit


class PastOrder(BaseModel):
    id: str
    customer_id: str
    outlet: str | None = None
    delivery_date: date | None = None
    status: OrderStatus = "confirmed"
    quote_version: int = 1  # increases each time the customer corrects the quote
    lines: list[PastOrderLine]


class Memory(Protocol):
    """Implemented by the Platform on the real DB, and by the Core on local JSON files for tests."""

    def catalog(self) -> list[Product]: ...

    def customer_by_phone(self, phone: str) -> Customer | None: ...

    def order_history(self, customer_id: str, limit: int = 20) -> list[PastOrder]: ...

    def stock(self, sku: str) -> float | None: ...

    def open_quotes(self, customer_id: str) -> list[PastOrder]:
        """Quotes in status `quote_sent` for this customer, newest first. Used to understand replies."""
        ...


# ---------- Output: what the Core gives back to the Platform ----------


class OrderLine(BaseModel):
    raw_text: str
    sku: str | None  # None when no catalog match
    quantity: float | None
    unit: Unit | None
    notes: str | None = None  # e.g. "scaled and gutted"
    confidence: float = Field(ge=0, le=1)
    flags: list[Flag] = []


class Order(BaseModel):
    outlet: str | None = None
    delivery_date: date | None = None
    lines: list[OrderLine]


class Reference(BaseModel):
    type: Literal["last_week", "order_id", "usual", "open_quote"]
    value: str | None = None  # e.g. the order / quote id


class ExtractionResult(BaseModel):
    language: Literal["fr", "en", "mixed"]
    transcript: str  # full text used for extraction, shown in the UI
    intent: Literal[
        "new_order",
        "modify_order",  # correction, incl. a correction to an open quote -> new quote version
        "repeat_order",
        "confirm_quote",  # "oui", "ok parfait", Confirm button
        "reject_quote",  # "annule", "laisse tomber"
        "question",
    ]
    reference: Reference | None = None  # for quote replies: type "open_quote", value = quote id
    # Full updated order(s). For confirm_quote / reject_quote: the open quote unchanged, or [].
    orders: list[Order]  # one message can produce several orders (several outlets)
    clarifications_needed: list[str] = []
    source_message_ids: list[str]


class ProcessFn(Protocol):
    def __call__(self, messages: list[InboundMessage], memory: Memory) -> ExtractionResult: ...
