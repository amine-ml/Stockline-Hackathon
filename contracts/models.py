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
    unit: Unit
    pack_size: float | None = None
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
    delivery_date: date
    lines: list[PastOrderLine]


class Memory(Protocol):
    """Implemented by the Platform on the real DB, and by the Core on local JSON files for tests."""

    def catalog(self) -> list[Product]: ...

    def customer_by_phone(self, phone: str) -> Customer | None: ...

    def order_history(self, customer_id: str, limit: int = 20) -> list[PastOrder]: ...

    def stock(self, sku: str) -> float | None: ...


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
    type: Literal["last_week", "order_id", "usual"]
    value: str | None = None


class ExtractionResult(BaseModel):
    language: Literal["fr", "en", "mixed"]
    transcript: str  # full text used for extraction, shown in the UI
    intent: Literal["new_order", "modify_order", "repeat_order", "question"]
    reference: Reference | None = None
    orders: list[Order]  # one message can produce several orders (several outlets)
    clarifications_needed: list[str] = []
    source_message_ids: list[str]


class ProcessFn(Protocol):
    def __call__(self, messages: list[InboundMessage], memory: Memory) -> ExtractionResult: ...
