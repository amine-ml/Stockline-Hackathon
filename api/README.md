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
| `GET /api/customers`, `/api/products`, `/api/orders`, `/api/messages` | Read endpoints for the web UI (P2) |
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
| `db.py` | Database tables (follow `contracts/models.py`) |
| `db_memory.py` | `Memory` from the contract, on the database (what the Core's `process()` reads) |
| `seed.py` | Starting data |
| `static/simulator.html` | Fake phone page |
