"""P1 – WhatsApp intake (first version).

Twilio calls POST /whatsapp each time a customer sends a WhatsApp message to our Twilio number
(webhook). For now we only print the message; storing it and calling the Core come next.
"""

from datetime import datetime

from fastapi import FastAPI, Form
from fastapi.responses import Response

app = FastAPI(title="Stockline API (P1)")

# Empty TwiML answer: tells Twilio "received, don't send anything back to the customer".
# Saves trial messages; the real answer will be the quote, later.
EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


@app.get("/health")
def health() -> dict:
    """Quick check that the server is running."""
    return {"status": "ok"}


@app.post("/whatsapp")
def whatsapp_webhook(
    From: str = Form(...),  # customer, e.g. "whatsapp:+33612345678"
    To: str = Form(""),  # our Twilio number
    Body: str = Form(""),  # text of the message (empty for a voice note)
    MessageSid: str = Form(""),  # Twilio's unique id for this message
    ProfileName: str = Form(""),  # customer's WhatsApp display name
    NumMedia: int = Form(0),  # number of attached files (voice note, photo)
    MediaUrl0: str | None = Form(None),  # link to the first file
    MediaContentType0: str | None = Form(None),  # e.g. "audio/ogg"
) -> Response:
    kind = "text"
    if NumMedia and MediaContentType0:
        kind = "audio" if MediaContentType0.startswith("audio") else "image"

    print(
        "\n=== New WhatsApp message ===\n"
        f"  received_at : {datetime.now().isoformat(timespec='seconds')}\n"
        f"  from        : {From} ({ProfileName})\n"
        f"  to          : {To}\n"
        f"  id          : {MessageSid}\n"
        f"  type        : {kind}\n"
        f"  text        : {Body!r}\n"
        f"  media       : {MediaUrl0 or '-'} ({MediaContentType0 or '-'})\n",
        flush=True,
    )
    return Response(content=EMPTY_TWIML, media_type="application/xml")
