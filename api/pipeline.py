"""After a customer message is stored: ask the Core what it means, then create / update orders and reply.

Follows the order lifecycle of AGENTS.md section 3:
- clean new order            -> quote sent automatically          (status quote_sent)
- any doubt (flag, unknown)  -> nothing sent, wholesaler reviews   (status needs_review)
- "oui" to an open quote     -> confirmed + short acknowledgement  (status confirmed)
- correction to open quote   -> new quote version, same rules as a new order
- "annule"                   -> rejected + short acknowledgement   (status rejected)
- question / not understood  -> no order, the message waits for a human
"""

import uuid
from datetime import datetime, timezone

from sqlmodel import Session, select

import quote as q
import service
from contracts.models import ExtractionResult, OrderLine
from db import CustomerRow, MessageRow, OrderLineRow, OrderRow, ProductRow
from db_memory import DbMemory
from whatsapp import WhatsAppClient


def _core_process(messages, memory):
    from core.extraction.process import process  # imported late: needs the Core's dependencies

    return process(messages, memory)


PROCESS = _core_process  # tests replace this with a fake


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_order_id() -> str:
    return "Q-" + uuid.uuid4().hex[:6].upper()


def order_phone(session: Session, order: OrderRow) -> str | None:
    if order.customer_id.startswith("unknown:"):
        return order.customer_id.removeprefix("unknown:")
    customer = session.get(CustomerRow, order.customer_id)
    return customer.phone if customer else None


def order_lines(session: Session, order_id: str) -> list[OrderLineRow]:
    return list(session.exec(select(OrderLineRow).where(OrderLineRow.order_id == order_id)).all())


# ---------- entry point ----------


def handle_messages(session: Session, client: WhatsAppClient, rows: list[MessageRow]) -> list[OrderRow]:
    touched: list[OrderRow] = []
    for row in rows:
        text = row.transcript or row.text
        if not text:
            if row.type == "audio":
                print("  … voice note stored; waiting for speech-to-text (C1) before building an order", flush=True)
            continue
        message = service.to_inbound_message(row)
        message.text = text
        result = PROCESS([message], DbMemory(session))
        row.language = row.language or result.language
        session.add(row)
        session.commit()
        touched += apply_result(session, client, row, result)
    return touched


def apply_result(session: Session, client: WhatsAppClient, row: MessageRow, result: ExtractionResult) -> list[OrderRow]:
    customer = session.get(CustomerRow, row.customer_id) if row.customer_id else None
    print(f"  Core: intent={result.intent}, {sum(len(o.lines) for o in result.orders)} line(s)", flush=True)

    open_quote = None
    if result.reference and result.reference.type == "open_quote" and result.reference.value:
        open_quote = session.get(OrderRow, result.reference.value)
        if open_quote is not None and open_quote.status != "quote_sent":
            open_quote = None

    if result.intent == "confirm_quote" and open_quote:
        _set_status(session, open_quote, "confirmed", row.id)
        service.send_text(session, client, order_phone(session, open_quote), q.confirmation_text(open_quote, customer))
        return [open_quote]

    if result.intent == "reject_quote" and open_quote:
        _set_status(session, open_quote, "rejected", row.id)
        service.send_text(session, client, order_phone(session, open_quote), q.cancellation_text(open_quote, customer))
        return [open_quote]

    if result.intent == "modify_order" and open_quote and result.orders:
        new = result.orders[0]
        open_quote.quote_version += 1
        open_quote.outlet = new.outlet or open_quote.outlet
        open_quote.delivery_date = new.delivery_date or open_quote.delivery_date
        open_quote.source_message_ids = [*open_quote.source_message_ids, row.id]
        _replace_lines(session, open_quote, new.lines)
        decide_and_send(session, client, open_quote, customer, result.clarifications_needed)
        return [open_quote]

    if result.intent in ("new_order", "repeat_order", "modify_order") and result.orders:
        created = []
        for o in result.orders:  # one message can hold several orders (several outlets)
            order = OrderRow(
                id=new_order_id(),
                customer_id=customer.id if customer else f"unknown:{row.phone}",
                outlet=o.outlet,
                delivery_date=o.delivery_date,
                status="draft",
                source_message_ids=list(result.source_message_ids),
            )
            session.add(order)
            session.commit()
            _replace_lines(session, order, o.lines)
            decide_and_send(session, client, order, customer, result.clarifications_needed)
            created.append(order)
        return created

    print(f"  … no order built (intent={result.intent}); the message waits for the wholesaler", flush=True)
    return []


# ---------- decisions ----------


def review_reasons(session: Session, order: OrderRow, customer: CustomerRow | None,
                   clarifications: list[str] | None = None) -> list[str]:
    """Empty list = clean order, the quote can go out automatically."""
    lines = order_lines(session, order.id)
    reasons = []
    if customer is None:
        reasons.append("unknown customer (phone not in the customer list)")
    if not lines:
        reasons.append("no product lines")
    for l in lines:
        if l.flags:
            reasons.append(f"'{l.raw_text}': {', '.join(l.flags)}")
        if q.price_line(l, session.get(ProductRow, l.sku) if l.sku else None) is None:
            reasons.append(f"'{l.raw_text}': can't be priced (unknown product, unit or price missing)")
    reasons += [f"question: {c}" for c in (clarifications or [])]
    return reasons


def decide_and_send(session: Session, client: WhatsAppClient, order: OrderRow, customer: CustomerRow | None,
                    clarifications: list[str] | None = None) -> None:
    lines = order_lines(session, order.id)
    order.confidence = min((l.confidence for l in lines), default=0.0)
    order.review_reasons = review_reasons(session, order, customer, clarifications)
    if order.review_reasons:
        order.status = "needs_review"
        order.updated_at = now()
        session.add(order)
        session.commit()
        print(f"  ! order {order.id} needs review: {'; '.join(order.review_reasons)}", flush=True)
        return
    send_quote(session, client, order, customer)


def send_quote(session: Session, client: WhatsAppClient, order: OrderRow, customer: CustomerRow | None) -> MessageRow:
    lines = order_lines(session, order.id)
    priced = [q.price_line(l, session.get(ProductRow, l.sku) if l.sku else None) for l in lines]
    text = q.format_quote(order, customer, [p for p in priced if p is not None])
    order.status = "quote_sent"
    order.review_reasons = []
    order.updated_at = now()
    session.add(order)
    session.commit()
    return service.send_text(session, client, order_phone(session, order), text)


def _set_status(session: Session, order: OrderRow, status: str, message_id: str | None = None) -> None:
    order.status = status
    order.updated_at = now()
    if message_id:
        order.source_message_ids = [*order.source_message_ids, message_id]
    session.add(order)
    session.commit()
    print(f"  order {order.id} -> {status}", flush=True)


def _replace_lines(session: Session, order: OrderRow, lines: list[OrderLine]) -> None:
    for old in order_lines(session, order.id):
        session.delete(old)
    for l in lines:
        session.add(
            OrderLineRow(
                order_id=order.id,
                sku=l.sku,
                raw_text=l.raw_text,
                quantity=l.quantity,
                unit=l.unit,
                notes=l.notes,
                confidence=l.confidence,
                flags=list(l.flags),
            )
        )
    session.commit()
