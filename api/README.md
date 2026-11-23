# api/ – P1 (Youssef): WhatsApp intake, database, API

## Setup (once)

```powershell
cd api
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

## Run

```powershell
cd api
.\.venv\Scripts\python -m uvicorn main:app --reload --port 8000
```

On first start the SQLite database `api/app.db` is created and filled from `data/fixtures/`
(catalog, customers, order history, stock). Delete `app.db` to start again from scratch.

| Address | What |
| --- | --- |
| http://localhost:8000/simulator | **Fake WhatsApp phone**: play a customer, send text or voice notes, see replies |
| http://localhost:8000/docs | Every endpoint, testable in the browser |
| `GET /api/customers`, `/api/products`, `/api/orders`, `/api/orders/{id}`, `/api/messages` | Read endpoints for the web UI (P2) |
| `GET /api/alerts` | What needs the wholesaler: unprocessed messages (with reason), messages being retried, orders to review |
| `PUT /api/orders/{id}/lines` | Wholesaler corrects the lines of an order under review |
| `POST /api/orders/{id}/approve` | Wholesaler approves an order under review → quote sent to the customer |
| `POST /api/orders/{id}/reject` | Wholesaler refuses an order (nothing sent) |
| `GET /media/{message_id}` | Voice note / photo of a message |
| `POST /messages/send` | Send a text to a customer (test of the future quote sending) |
| `GET/POST /whatsapp` | Webhook in **Meta's format** (verification + incoming messages) |

## Two modes, one setting (`.env`)

- `WHATSAPP_MODE=simulator` (default): the fake phone builds exactly the webhooks Meta would send, and
  replies are stored instead of being sent. Nothing leaves the PC.
- `WHATSAPP_MODE=meta`: real WhatsApp Cloud API. Needs `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`,
  `META_WA_VERIFY_TOKEN` (and `META_APP_SECRET` to check signatures). Point the Meta webhook to
  `https://<ngrok-or-host>/whatsapp`. No code change between the two modes.

Real life: the wholesaler's verified WhatsApp Business number is connected to our Meta app; customers
write to that number; Meta forwards each message to `/whatsapp`.

## What happens to a customer message

1. Stored in `messages` (voice notes saved in `api/media/in/`).
2. The Core's `process()` reads it (needs `GEMINI_API_KEY` in `.env`; voice notes wait for C1's
   speech-to-text).
3. Order lifecycle (AGENTS.md section 3), in `pipeline.py`:
   - clean new order → quote sent (`quote_sent`); any flag / unknown customer / unpriceable line →
     `needs_review` with `review_reasons`, nothing sent;
   - "oui" → `confirmed` + acknowledgement; correction → quote v2; "annule" → `rejected`;
   - question or not understood → no order, the message waits for the wholesaler.
4. If the AI can't answer (Gemini overloaded, quota, network): the customer gets "Bien reçu, petit souci
   technique…" at once; 3 retries 30 s apart (the last one on Groq if `GROQ_API_KEY` is set); then the
   message is `failed`, listed in `GET /api/alerts` with the reason, and the customer is told a person
   will handle it. Models tried in order: `LLM_MODEL` in `.env`.

Try any message through the whole chain with the real Core (fresh temporary database each run):

```powershell
.\.venv\Scripts\python try_message.py "5 kg de saumon pour jeudi" "oui"
.\.venv\Scripts\python try_message.py --phone +33622222222 "pour Bastille 3 kg de moules"
```

## Tests

```powershell
cd api
.\.venv\Scripts\python -m pytest -q tests
```

## Files

| File | Role |
| --- | --- |
| `main.py` | Endpoints |
| `whatsapp.py` | Meta webhook format, `MetaClient` (real) and `SimulatorClient` (fake) |
| `service.py` | Pipeline steps: store incoming messages + download media, send replies |
| `pipeline.py` | Calls the Core, creates / updates orders, decides quote vs review |
| `quote.py` | Prices lines (with unit conversions) and writes the quote text (P2 can restyle it) |
| `db.py` | Database tables (follow `contracts/models.py`) |
| `db_memory.py` | `Memory` from the contract, on the database (what the Core's `process()` reads) |
| `seed.py` | Starting data |
| `static/simulator.html` | Fake phone page |
