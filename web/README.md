# web/ – P2 (Daycem): the wholesaler's order desk

React + Vite + TypeScript (strict). Talks to P1's API (`api/`, port 8000) through the Vite dev proxy,
so no CORS setup is needed.

## What it shows

- **Needs you** (exception queue, `GET /api/alerts`): orders to review with their reasons, messages the AI
  could not process (with the reason and the voice note), messages being retried.
- **Orders** (Inbox, `GET /api/orders`): every order with its status, filterable.
- **Order detail**: lines with flags, the customer's conversation, and for orders under review:
  edit lines (`PUT /api/orders/{id}/lines`), **Approve & send quote** (`POST .../approve`), **Refuse**
  (`POST .../reject`, nothing is sent to the customer).

Refreshes every 4 s, so messages sent from the simulator show up on their own.

## Run

1. Start P1's API (see `api/README.md`), on port 8000.
2. Then:

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:5173. The WhatsApp simulator link is in the top bar.
Another API address: `$env:API_URL="http://host:port"; npm run dev`.

## Scripts

| Command | What |
| --- | --- |
| `npm run dev` | Dev server on :5173 |
| `npm run build` | Type-check + production build |
| `npm run gen:api` | Regenerate `src/api/schema.d.ts` from the running API's OpenAPI schema |
| `npm run format` | Prettier |

## Files

| File | Role |
| --- | --- |
| `src/api/schema.d.ts` | Generated from the API's OpenAPI schema – don't edit |
| `src/api/types.ts` | Response shapes. Temporary: the API returns untyped dicts; delete once P1 adds `response_model`s |
| `src/api/client.ts` | One function per endpoint |
| `src/components/AlertsPanel.tsx` | Exception queue |
| `src/components/OrdersTable.tsx` | Inbox |
| `src/components/OrderDetail.tsx` | Lines, conversation, edit / approve / refuse |
