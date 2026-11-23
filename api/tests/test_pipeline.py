"""End-to-end tests of the P1 pipeline in simulator mode (no network, no WhatsApp credit used)."""

import hashlib
import hmac

import config
import db
from db_memory import DbMemory
from whatsapp import build_meta_payload, parse_meta_payload, signature_is_valid

BISTROT = "+33611111111"  # C001 "Le Petit Bistrot" in data/fixtures/customers.json

# A real status webhook copied from the Meta dashboard (failed send): must be ignored, not stored.
META_STATUS_ONLY = {
    "object": "whatsapp_business_account",
    "entry": [{"id": "1", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15551572220", "phone_number_id": "1479559591905627"},
        "statuses": [{"id": "wamid.X", "status": "failed", "recipient_id": "33600000000"}],
    }}]}],
}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "whatsapp_mode": "simulator"}


def test_database_is_seeded(client):
    assert len(client.get("/api/products").json()) == 35
    assert any(c["phone"] == BISTROT for c in client.get("/api/customers").json())
    assert len(client.get("/api/orders", params={"customer_id": "C001"}).json()) >= 1


def test_webhook_verification(client):
    ok = client.get("/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "test-verify", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert bad.status_code == 403


def test_meta_text_webhook_is_stored_and_linked_to_customer(client):
    payload = build_meta_payload(BISTROT, "Chef", text="5 kg de tomates pour demain", message_id="wamid.T1")
    assert client.post("/whatsapp", json=payload).status_code == 200
    msgs = [m for m in client.get("/api/messages", params={"phone": BISTROT}).json() if m["direction"] == "in"]
    assert len(msgs) == 1
    m = msgs[0]
    assert (m["id"], m["direction"], m["type"], m["customer_id"]) == ("wamid.T1", "in", "text", "C001")
    assert m["text"] == "5 kg de tomates pour demain"


def test_same_webhook_twice_is_stored_once(client):
    payload = build_meta_payload(BISTROT, "Chef", text="hello", message_id="wamid.DUP")
    client.post("/whatsapp", json=payload)
    client.post("/whatsapp", json=payload)  # Meta retries
    incoming = [m for m in client.get("/api/messages", params={"phone": BISTROT}).json() if m["direction"] == "in"]
    assert len(incoming) == 1


def test_status_webhook_is_ignored(client):
    assert client.post("/whatsapp", json=META_STATUS_ONLY).status_code == 200
    assert client.get("/api/messages").json() == []


def test_unknown_phone_is_kept_without_customer(client):
    client.post("/whatsapp", json=build_meta_payload("+33699999999", "New", text="bonjour"))
    m = client.get("/api/messages", params={"phone": "+33699999999"}).json()[0]
    assert m["customer_id"] is None


def test_simulator_voice_note_is_downloaded_and_playable(client):
    audio = b"OggS fake opus data"
    r = client.post(
        "/simulator/send",
        data={"phone": BISTROT, "profile_name": "Chef"},
        files={"file": ("voice.ogg", audio, "audio/ogg")},
    )
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["type"] == "audio" and m["media_url"]
    media = client.get(m["media_url"])
    assert media.status_code == 200 and media.content == audio
    assert media.headers["content-type"].startswith("audio/ogg")


def test_reply_appears_in_simulator_conversation(client):
    client.post("/simulator/send", data={"phone": BISTROT, "text": "bonjour, vous livrez demain ?"})
    r = client.post("/messages/send", json={"to": BISTROT, "text": "Quote: 12 kg tomatoes, 30.00 EUR. Reply OUI to confirm."})
    assert r.status_code == 200
    conv = client.get("/simulator/conversation", params={"phone": BISTROT}).json()
    assert [m["direction"] for m in conv] == ["in", "out"]
    assert conv[1]["text"].startswith("Quote:")


def test_empty_simulator_message_is_refused(client):
    assert client.post("/simulator/send", data={"phone": BISTROT, "text": "  "}).status_code == 400


def test_db_memory_follows_the_contract(client):
    with db.get_session() as s:
        m = DbMemory(s)
        c = m.customer_by_phone(BISTROT)
        assert c is not None and c.id == "C001"
        history = m.order_history("C001", limit=2)
        assert len(history) == 2 and all(o.status in ("confirmed", "exported") for o in history)
        assert history[0].delivery_date >= history[1].delivery_date
        assert m.stock("SAU-FIL") == 60.0 and m.stock("NOPE") is None
        assert len(m.catalog()) == 35
        assert m.open_quotes("C001") == []


def test_parse_meta_audio_and_button():
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "33611111111", "profile": {"name": "Chef"}}],
        "messages": [
            {"from": "33611111111", "id": "wamid.A", "timestamp": "1795418980", "type": "audio",
             "audio": {"id": "MEDIA1", "mime_type": "audio/ogg; codecs=opus", "voice": True}},
            {"from": "33611111111", "id": "wamid.B", "timestamp": "1795418981", "type": "button",
             "button": {"text": "Confirm", "payload": "CONFIRM"}},
        ],
    }}]}]}
    a, b = parse_meta_payload(payload)
    assert (a.type, a.media_id, a.from_phone, a.profile_name) == ("audio", "MEDIA1", "+33611111111", "Chef")
    assert (b.type, b.text) == ("text", "Confirm")


def test_signature_check():
    body = b'{"object":"whatsapp_business_account"}'
    good = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    assert signature_is_valid(body, good, "secret")
    assert not signature_is_valid(body, "sha256=bad", "secret")
    assert not signature_is_valid(body, None, "secret")


def test_signed_webhooks_are_enforced_when_secret_is_set(client, monkeypatch):
    monkeypatch.setattr(config, "META_APP_SECRET", "secret")
    payload = build_meta_payload(BISTROT, "Chef", text="hi")
    assert client.post("/whatsapp", json=payload).status_code == 403
