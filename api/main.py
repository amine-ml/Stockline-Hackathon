"""P1 – Stockline API: WhatsApp intake, database, and endpoints for the web UI.

Run:  .\\.venv\\Scripts\\python -m uvicorn main:app --reload --port 8000   (from api/)
Mode: WHATSAPP_MODE=simulator (default, fake phone at /simulator) or meta (real WhatsApp Cloud API).
"""

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel
from sqlmodel import select

import config
import db
import pipeline
import seed
import service
from whatsapp import MetaClient, SimulatorClient, WhatsAppClient, build_meta_payload, signature_is_valid

STATIC_DIR = Path(__file__).resolve().parent / "static"


def make_client() -> WhatsAppClient:
    if config.WHATSAPP_MODE == "meta":
        return MetaClient(config.META_WA_TOKEN, config.META_WA_PHONE_NUMBER_ID, config.META_GRAPH_VERSION)
    return SimulatorClient(config.MEDIA_DIR)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_engine(config.DATABASE_URL)
    with db.get_session() as session:
        if seed.seed_if_empty(session, config.SEED_DIR):
            print(f"Database seeded from {config.SEED_DIR}", flush=True)
    app.state.client = make_client()
    print(f"WhatsApp mode: {config.WHATSAPP_MODE}", flush=True)
    yield


app = FastAPI(title="Stockline API (P1)", lifespan=lifespan)
app.add_middleware(  # lets P2's web app (Next.js dev server) call this API from the browser
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def client() -> WhatsAppClient:
    return app.state.client


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "whatsapp_mode": config.WHATSAPP_MODE}


# ---------- WhatsApp webhook (Meta format) ----------


@app.get("/whatsapp", response_class=PlainTextResponse)
def whatsapp_verify(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
) -> str:
    """Meta checks the webhook address once: we must echo the challenge if the verify token matches."""
    if mode == "subscribe" and config.META_WA_VERIFY_TOKEN and token == config.META_WA_VERIFY_TOKEN:
        return challenge
    raise HTTPException(status_code=403, detail="verification failed")


def _ingest_in_background(payload: dict) -> None:
    with db.get_session() as session:
        saved = service.ingest_webhook(payload, session, client(), config.MEDIA_DIR)
        _handle(session, saved)


def _handle_ids_in_background(message_ids: list[str]) -> None:
    with db.get_session() as session:
        rows = [r for r in (session.get(db.MessageRow, i) for i in message_ids) if r is not None]
        _handle(session, rows)


def _handle(session, rows: list[db.MessageRow]) -> None:
    """Core understands the messages, then orders / quotes are created. Never crashes the server."""
    try:
        pipeline.handle_messages(session, client(), rows)
    except Exception as e:
        print(f"  ! could not build an order: {type(e).__name__}: {e}", flush=True)


@app.post("/whatsapp")
async def whatsapp_webhook(request: Request, background: BackgroundTasks) -> dict:
    """Meta calls this for every customer message. Answer fast (Meta retries if slow), work afterwards."""
    body = await request.body()
    if config.META_APP_SECRET and not signature_is_valid(
        body, request.headers.get("X-Hub-Signature-256"), config.META_APP_SECRET
    ):
        raise HTTPException(status_code=403, detail="bad signature")
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid JSON")
    background.add_task(_ingest_in_background, payload)
    return {"status": "received"}


# ---------- Sending (test of the future quote sending) ----------


class SendRequest(BaseModel):
    to: str  # E.164, e.g. "+33611111111"
    text: str


@app.post("/messages/send")
def send_message(req: SendRequest) -> dict:
    with db.get_session() as session:
        row = service.send_text(session, client(), req.to, req.text)
        return _message_out(row)


# ---------- Read endpoints for the web UI (P2) ----------


@app.get("/api/customers")
def list_customers() -> list[dict]:
    with db.get_session() as session:
        return [r.model_dump() for r in session.exec(select(db.CustomerRow))]


@app.get("/api/products")
def list_products() -> list[dict]:
    with db.get_session() as session:
        return [r.model_dump() for r in session.exec(select(db.ProductRow))]


@app.get("/api/messages")
def list_messages(phone: str | None = None, limit: int = 200) -> list[dict]:
    with db.get_session() as session:
        q = select(db.MessageRow)
        if phone:
            q = q.where(db.MessageRow.phone == phone)
        rows = session.exec(q.order_by(db.MessageRow.received_at.desc()).limit(limit)).all()
        return [_message_out(r) for r in rows]


@app.get("/api/alerts")
def list_alerts() -> dict:
    """What needs the wholesaler now: messages the AI could not read, and orders to review."""
    with db.get_session() as session:
        failed = session.exec(
            select(db.MessageRow).where(db.MessageRow.processing_status == "failed").order_by(db.MessageRow.received_at.desc())
        ).all()
        retrying = session.exec(select(db.MessageRow).where(db.MessageRow.processing_status == "retrying")).all()
        review = session.exec(select(db.OrderRow).where(db.OrderRow.status == "needs_review")).all()
        return {
            "unprocessed_messages": [_message_out(m) for m in failed],
            "messages_being_retried": [_message_out(m) for m in retrying],
            "orders_to_review": [_order_out(session, o) for o in review],
        }


@app.get("/api/orders")
def list_orders(status: str | None = None, customer_id: str | None = None) -> list[dict]:
    with db.get_session() as session:
        q = select(db.OrderRow)
        if status:
            q = q.where(db.OrderRow.status == status)
        if customer_id:
            q = q.where(db.OrderRow.customer_id == customer_id)
        orders = session.exec(q.order_by(db.OrderRow.created_at.desc())).all()
        result = []
        for o in orders:
            lines = session.exec(select(db.OrderLineRow).where(db.OrderLineRow.order_id == o.id)).all()
            result.append({**o.model_dump(), "lines": [l.model_dump() for l in lines]})
        return result


def _order_out(session, o: db.OrderRow) -> dict:
    session.refresh(o)  # values are reloaded after a commit
    return {**o.model_dump(), "lines": [l.model_dump() for l in pipeline.order_lines(session, o.id)]}


@app.get("/api/orders/{order_id}")
def get_order(order_id: str) -> dict:
    with db.get_session() as session:
        o = session.get(db.OrderRow, order_id)
        if not o:
            raise HTTPException(status_code=404, detail="order not found")
        return _order_out(session, o)


class LineIn(BaseModel):
    sku: str | None
    quantity: float | None
    unit: str | None
    raw_text: str = ""
    notes: str | None = None


@app.put("/api/orders/{order_id}/lines")
def edit_order_lines(order_id: str, lines: list[LineIn]) -> dict:
    """The wholesaler corrects the lines of an order under review (flags are cleared: a human checked)."""
    from contracts.models import OrderLine

    with db.get_session() as session:
        o = session.get(db.OrderRow, order_id)
        if not o:
            raise HTTPException(status_code=404, detail="order not found")
        if o.status not in ("needs_review", "draft"):
            raise HTTPException(status_code=409, detail=f"order is {o.status}, only orders under review can be edited")
        pipeline._replace_lines(
            session, o,
            [OrderLine(raw_text=l.raw_text or (l.sku or ""), sku=l.sku, quantity=l.quantity, unit=l.unit,
                       notes=l.notes, confidence=1.0, flags=[]) for l in lines],
        )
        customer = session.get(db.CustomerRow, o.customer_id)
        o.review_reasons = pipeline.review_reasons(session, o, customer)
        session.add(o)
        session.commit()
        return _order_out(session, o)


@app.post("/api/orders/{order_id}/approve")
def approve_order(order_id: str) -> dict:
    """The wholesaler approves an order under review: the quote is sent to the customer."""
    with db.get_session() as session:
        o = session.get(db.OrderRow, order_id)
        if not o:
            raise HTTPException(status_code=404, detail="order not found")
        if o.status not in ("needs_review", "draft"):
            raise HTTPException(status_code=409, detail=f"order is {o.status}")
        customer = session.get(db.CustomerRow, o.customer_id)
        # Flags are a warning the wholesaler has now seen; what still blocks is a quote we can't write.
        blocking = [r for r in pipeline.review_reasons(session, o, customer)
                    if "can't be priced" in r or "no product lines" in r]
        if blocking or pipeline.order_phone(session, o) is None:
            raise HTTPException(status_code=409, detail={"cannot_send_quote": blocking or ["no phone number"]})
        pipeline.send_quote(session, client(), o, customer)
        return _order_out(session, o)


@app.post("/api/orders/{order_id}/reject")
def reject_order(order_id: str) -> dict:
    """The wholesaler refuses an order. Nothing is sent to the customer."""
    with db.get_session() as session:
        o = session.get(db.OrderRow, order_id)
        if not o:
            raise HTTPException(status_code=404, detail="order not found")
        pipeline._set_status(session, o, "rejected")
        return _order_out(session, o)


@app.get("/media/{message_id}")
def get_media(message_id: str) -> FileResponse:
    """The voice note or photo of a message, for playback in the UI."""
    with db.get_session() as session:
        row = session.get(db.MessageRow, message_id)
    if not row or not row.media_path or not Path(row.media_path).exists():
        raise HTTPException(status_code=404, detail="no media")
    return FileResponse(row.media_path, media_type=row.media_mime or "application/octet-stream")


def _message_out(r: db.MessageRow) -> dict:
    data = r.model_dump()
    data["media_url"] = f"/media/{r.id}" if r.media_path else None
    data.pop("media_path", None)  # don't expose local file paths
    return data


# ---------- Simulator: fake phone, only in simulator mode ----------


def _require_simulator() -> SimulatorClient:
    c = client()
    if not isinstance(c, SimulatorClient):
        raise HTTPException(status_code=404, detail="simulator is off (WHATSAPP_MODE=meta)")
    return c


@app.get("/simulator")
def simulator_page() -> FileResponse:
    _require_simulator()
    return FileResponse(STATIC_DIR / "simulator.html", media_type="text/html", headers={"Cache-Control": "no-store"})


@app.post("/simulator/send")
async def simulator_send(
    background: BackgroundTasks,
    phone: str = Form(...),
    profile_name: str = Form(""),
    text: str = Form(""),
    file: UploadFile | None = File(None),
) -> dict:
    """The fake phone sends a message: we build Meta's webhook and run the same code as the real one."""
    sim = _require_simulator()
    media_id, media_mime = None, None
    if file is not None and file.filename:
        data = await file.read()
        media_mime = file.content_type or "application/octet-stream"
        media_id = sim.store_upload(data, media_mime)
    if not media_id and not text.strip():
        raise HTTPException(status_code=400, detail="empty message")
    payload = build_meta_payload(phone, profile_name, text=text or None, media_id=media_id, media_mime=media_mime)
    with db.get_session() as session:
        saved = service.ingest_webhook(payload, session, sim, config.MEDIA_DIR)
        out = _message_out(saved[0])
    background.add_task(_handle_ids_in_background, [m["id"] for m in [out]])  # Core + quote, after replying
    return out


@app.get("/simulator/conversation")
def simulator_conversation(phone: str) -> list[dict]:
    _require_simulator()
    with db.get_session() as session:
        rows = session.exec(
            select(db.MessageRow).where(db.MessageRow.phone == phone).order_by(db.MessageRow.received_at)
        ).all()
        return [_message_out(r) for r in rows]
