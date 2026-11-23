"""WhatsApp: read Meta's webhook format, and send / download through Meta or the simulator.

Real life: Meta POSTs a JSON "webhook" to /whatsapp for each customer message; we send replies and
download voice notes through Meta's Graph API.
Simulator: the fake phone page builds the *same* JSON and the SimulatorClient stands in for the Graph API.
Switching is one setting: WHATSAPP_MODE=simulator | meta.
"""

import hashlib
import hmac
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import httpx

EXT_BY_MIME = {
    "audio/ogg": ".ogg",
    "audio/webm": ".webm",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/aac": ".aac",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MIME_BY_EXT = {v: k for k, v in EXT_BY_MIME.items()}


def base_mime(mime: str | None) -> str:
    """'audio/ogg; codecs=opus' -> 'audio/ogg'."""
    return (mime or "").split(";")[0].strip().lower()


def ext_for(mime: str | None) -> str:
    return EXT_BY_MIME.get(base_mime(mime), ".bin")


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)


# ---------- Reading Meta's webhook ----------


@dataclass
class IncomingWhatsApp:
    id: str
    from_phone: str  # E.164 with "+"
    profile_name: str
    received_at: datetime
    type: str  # "text" | "audio" | "image" | "other"
    text: str | None = None
    media_id: str | None = None
    media_mime: str | None = None


def parse_meta_payload(payload: dict) -> list[IncomingWhatsApp]:
    """Extract customer messages from a Meta webhook. Status updates (sent/delivered/failed) are ignored."""
    found: list[IncomingWhatsApp] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                kind, text, media_id, mime = "other", None, None, None
                t = m.get("type")
                if t == "text":
                    kind, text = "text", m.get("text", {}).get("body")
                elif t in ("audio", "image"):
                    part = m.get(t, {})
                    kind, media_id, mime, text = t, part.get("id"), part.get("mime_type"), part.get("caption")
                elif t == "button":  # customer tapped a template button, e.g. "Confirm"
                    kind, text = "text", m.get("button", {}).get("text")
                elif t == "interactive":
                    reply = m.get("interactive", {})
                    reply = reply.get("button_reply") or reply.get("list_reply") or {}
                    kind, text = "text", reply.get("title")
                found.append(
                    IncomingWhatsApp(
                        id=m["id"],
                        from_phone="+" + m["from"].lstrip("+"),
                        profile_name=names.get(m["from"], ""),
                        received_at=datetime.fromtimestamp(int(m.get("timestamp", time.time())), tz=timezone.utc),
                        type=kind,
                        text=text,
                        media_id=media_id,
                        media_mime=mime,
                    )
                )
    return found


def build_meta_payload(
    phone: str,
    profile_name: str,
    *,
    text: str | None = None,
    media_id: str | None = None,
    media_mime: str | None = None,
    message_id: str | None = None,
) -> dict:
    """Build a webhook exactly like Meta's (used by the simulator)."""
    wa_id = phone.lstrip("+")
    message: dict = {
        "from": wa_id,
        "id": message_id or f"sim-in-{uuid.uuid4().hex[:16]}",
        "timestamp": str(int(time.time())),
    }
    if media_id:
        kind = "audio" if base_mime(media_mime).startswith("audio") else "image"
        message["type"] = kind
        message[kind] = {"id": media_id, "mime_type": media_mime}
        if kind == "audio":
            message[kind]["voice"] = True
        elif text:
            message[kind]["caption"] = text
    else:
        message["type"] = "text"
        message["text"] = {"body": text or ""}
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "SIMULATOR",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"display_phone_number": "SIMULATOR", "phone_number_id": "SIMULATOR"},
                            "contacts": [{"wa_id": wa_id, "profile": {"name": profile_name}}],
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }


def signature_is_valid(body: bytes, header: str | None, app_secret: str) -> bool:
    """Meta signs each webhook with the app secret: X-Hub-Signature-256: sha256=<hex>."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


# ---------- Sending and downloading: the "postman" with two versions ----------


class WhatsAppClient(Protocol):
    source: str

    def send_text(self, to_phone: str, text: str) -> str:
        """Send a text message, return its message id."""
        ...

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        """Return (file bytes, mime type) of a voice note or photo."""
        ...


class MetaClient:
    """Real WhatsApp through Meta's Cloud API (Graph API)."""

    source = "meta"

    def __init__(self, token: str, phone_number_id: str, version: str = "v25.0"):
        self.base = f"https://graph.facebook.com/{version}"
        self.phone_number_id = phone_number_id
        self.headers = {"Authorization": f"Bearer {token}"}

    def send_text(self, to_phone: str, text: str) -> str:
        r = httpx.post(
            f"{self.base}/{self.phone_number_id}/messages",
            headers=self.headers,
            json={
                "messaging_product": "whatsapp",
                "to": to_phone.lstrip("+"),
                "type": "text",
                "text": {"body": text},
            },
            timeout=20,
        )
        r.raise_for_status()
        return r.json()["messages"][0]["id"]

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        info = httpx.get(f"{self.base}/{media_id}", headers=self.headers, timeout=20)
        info.raise_for_status()
        meta = info.json()
        file = httpx.get(meta["url"], headers=self.headers, timeout=60)
        file.raise_for_status()
        return file.content, meta.get("mime_type") or file.headers.get("content-type", "")


class SimulatorClient:
    """Stands in for Meta: sent messages stay in our database, media files come from the fake phone."""

    source = "simulator"

    def __init__(self, media_dir: Path):
        self.dir = media_dir / "sim"
        self.dir.mkdir(parents=True, exist_ok=True)

    def send_text(self, to_phone: str, text: str) -> str:
        return f"sim-out-{uuid.uuid4().hex[:16]}"

    def store_upload(self, data: bytes, mime: str) -> str:
        """Keep a file "uploaded" by the fake phone; returns a media id, like Meta does."""
        media_id = f"sim-media-{uuid.uuid4().hex[:16]}"
        (self.dir / f"{media_id}{ext_for(mime)}").write_bytes(data)
        return media_id

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        matches = list(self.dir.glob(f"{safe_name(media_id)}.*"))
        if not matches:
            raise FileNotFoundError(media_id)
        path = matches[0]
        return path.read_bytes(), MIME_BY_EXT.get(path.suffix, "application/octet-stream")
