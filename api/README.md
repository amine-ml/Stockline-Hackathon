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

- Health check: http://localhost:8000/health
- WhatsApp webhook: `POST /whatsapp` (called by Twilio)

## Test without WhatsApp (free, no Twilio credit used)

Send a fake message in the same format as Twilio:

```powershell
curl.exe -X POST http://localhost:8000/whatsapp --data-urlencode "From=whatsapp:+33600000000" --data-urlencode "Body=Salut, 5 kg de tomates pour demain" --data-urlencode "ProfileName=Le Bistrot"
```

## Real WhatsApp test

1. `ngrok http 8000` → copy the `https://….ngrok-free.app` address.
2. Twilio console → WhatsApp sandbox settings → "When a message comes in": `https://….ngrok-free.app/whatsapp`, method POST.
3. Send a message to the Twilio number from the registered phone. It is printed in the server terminal.
