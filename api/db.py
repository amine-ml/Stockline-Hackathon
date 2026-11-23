"""Database tables (SQLite through SQLModel).

Columns follow the shared contract (contracts/models.py, AGENTS.md section 3). Lists and dicts are stored
as JSON columns.
"""

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Column
from sqlmodel import Field, Session, SQLModel, create_engine


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CustomerRow(SQLModel, table=True):
    __tablename__ = "customers"
    id: str = Field(primary_key=True)
    name: str
    phone: str = Field(index=True, unique=True)  # E.164, e.g. "+33611111111"
    outlets: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    language: str = "fr"
    delivery_days: list[str] = Field(default_factory=list, sa_column=Column(JSON))


class ProductRow(SQLModel, table=True):
    __tablename__ = "products"
    sku: str = Field(primary_key=True)
    name_fr: str
    name_en: str
    aliases: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    unit: str
    pack_size: float | None = None
    conversions: dict[str, float] = Field(default_factory=dict, sa_column=Column(JSON))
    variable_weight: bool = False
    price: float | None = None
    supplier_id: str | None = None
    shelf_life_days: int | None = None


class StockRow(SQLModel, table=True):
    __tablename__ = "stock"
    sku: str = Field(primary_key=True)
    quantity_on_hand: float = 0
    incoming: float = 0
    updated_at: datetime = Field(default_factory=utcnow)


class MessageRow(SQLModel, table=True):
    """Every WhatsApp message, received from a customer ("in") or sent to them ("out")."""

    __tablename__ = "messages"
    id: str = Field(primary_key=True)  # Meta's "wamid…" id, or "sim-…" in the simulator
    direction: str  # "in" | "out"
    source: str  # "meta" | "simulator"
    channel: str = "whatsapp"
    phone: str = Field(index=True)  # the customer's phone, for both directions
    customer_id: str | None = Field(default=None, index=True)
    profile_name: str = ""
    received_at: datetime = Field(default_factory=utcnow, index=True)
    type: str  # "text" | "audio" | "image" | "other"
    text: str | None = None
    media_path: str | None = None  # local file once downloaded
    media_mime: str | None = None
    transcript: str | None = None  # filled once the Core has transcribed the audio
    language: str | None = None
    # Incoming messages only: pending | done | retrying | failed | waiting_stt
    processing_status: str | None = Field(default=None, index=True)
    processing_error: str | None = None  # why the Core could not read it (shown to the wholesaler)
    attempts: int | None = None


class OrderRow(SQLModel, table=True):
    __tablename__ = "orders"
    id: str = Field(primary_key=True)
    customer_id: str = Field(index=True)
    outlet: str | None = None
    delivery_date: date | None = None
    status: str = Field(default="draft", index=True)  # OrderStatus in contracts/models.py
    quote_version: int = 1
    confidence: float | None = None
    source_message_ids: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    review_reasons: list[str] = Field(default_factory=list, sa_column=Column(JSON))  # why it needs a human
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class OrderLineRow(SQLModel, table=True):
    __tablename__ = "order_lines"
    id: int | None = Field(default=None, primary_key=True)
    order_id: str = Field(index=True, foreign_key="orders.id")
    sku: str | None = None
    raw_text: str = ""
    quantity: float | None = None
    unit: str | None = None
    notes: str | None = None
    confidence: float = 1.0
    flags: list[str] = Field(default_factory=list, sa_column=Column(JSON))


_engine = None


def init_engine(url: str):
    """Create the engine and the tables if they don't exist yet."""
    global _engine
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _engine = create_engine(url, connect_args=connect_args)
    SQLModel.metadata.create_all(_engine)
    _add_missing_columns(_engine)
    return _engine


def _add_missing_columns(engine) -> None:
    """Tiny migration: a database created by an older version gets the new (nullable) columns."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    col_type = column.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'))


def get_session() -> Session:
    if _engine is None:
        raise RuntimeError("init_engine() was not called")
    return Session(_engine)
