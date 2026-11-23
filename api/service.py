"""P1 pipeline steps, shared by the real webhook and the simulator."""

from pathlib import Path

from sqlmodel import Session, select

from contracts.models import InboundMessage
from db import CustomerRow, MessageRow
from whatsapp import WhatsAppClient, base_mime, ext_for, parse_meta_payload, safe_name


def ingest_webhook(payload: dict, session: Session, client: WhatsAppClient, media_dir: Path) -> list[MessageRow]:
    """Store every customer message of a Meta-format webhook. Download voice notes and photos.

    Safe to call twice with the same webhook (Meta retries): already stored messages are skipped.
    """
    saved: list[MessageRow] = []
    for msg in parse_meta_payload(payload):
        if session.get(MessageRow, msg.id) is not None:
            continue
        customer = session.exec(select(CustomerRow).where(CustomerRow.phone == msg.from_phone)).first()

        media_path, media_mime = None, msg.media_mime
        if msg.media_id:
            try:
                data, mime = client.download_media(msg.media_id)
                media_mime = base_mime(mime or msg.media_mime) or None
                path = media_dir / "in" / f"{safe_name(msg.id)}{ext_for(media_mime)}"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                media_path = str(path)
            except Exception as e:  # keep the message even if the file could not be fetched
                print(f"  ! could not download media {msg.media_id}: {e}", flush=True)

        row = MessageRow(
            id=msg.id,
            direction="in",
            source=client.source,
            phone=msg.from_phone,
            customer_id=customer.id if customer else None,
            profile_name=msg.profile_name,
            received_at=msg.received_at,
            type=msg.type,
            text=msg.text,
            media_path=media_path,
            media_mime=media_mime,
            processing_status="pending",
            attempts=0,
        )
        session.add(row)
        saved.append(row)
        who = customer.name if customer else "unknown customer"
        print(f"<- {msg.type:5} from {msg.from_phone} ({who}): {msg.text or media_path or ''}", flush=True)
    session.commit()
    for row in saved:
        session.refresh(row)
    return saved


def send_text(session: Session, client: WhatsAppClient, to_phone: str, text: str) -> MessageRow:
    """Send a message to a customer and keep a copy. Callers must respect the approve rules (AGENTS.md)."""
    message_id = client.send_text(to_phone, text)
    customer = session.exec(select(CustomerRow).where(CustomerRow.phone == to_phone)).first()
    row = MessageRow(
        id=message_id,
        direction="out",
        source=client.source,
        phone=to_phone,
        customer_id=customer.id if customer else None,
        type="text",
        text=text,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    print(f"-> text  to   {to_phone}: {text.splitlines()[0] if text else ''}", flush=True)
    return row


def to_inbound_message(row: MessageRow) -> InboundMessage:
    """Convert a stored message to the contract format expected by the Core's process()."""
    return InboundMessage(
        id=row.id,
        channel="whatsapp",
        sender_phone=row.phone,
        customer_id=row.customer_id,
        received_at=row.received_at,
        type=row.type if row.type in ("audio", "text", "image") else "text",
        text=row.text,
        media_path=row.media_path,
    )
