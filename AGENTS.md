# AGENTS.md – rules for every coding assistant on this repo

Claude Code, Gemini CLI, Copilot and humans all follow this file. Read it before making changes.
Full context and plan: [`docs/PLAN.md`](docs/PLAN.md).

## Project

AI order desk for food wholesalers (Stockline hackathon). WhatsApp voice notes (FR/EN) → structured orders →
human approval. Then demand forecasting and automatic supplier purchase orders, plus a live-call copilot.

## Repo layout and owners

| Folder | What | Owner |
| --- | --- | --- |
| `api/` | FastAPI backend: WhatsApp webhook, STT, LLM extraction, DB access | P1 (intake, STT) + P2 (extraction, matching) |
| `web/` | Next.js + Tailwind + shadcn/ui frontend: Inbox, Live call, Forecast, Purchasing tabs | P3 |
| `ml/` | Forecasting and purchasing logic, notebooks | P4 |
| `data/` | Small seed data (catalog, customers, order history CSV/JSON) and eval set metadata | P4 |
| `docs/` | Plan, decisions, demo script | everyone |

**Only edit files in your own module.** If you need a change elsewhere, open an issue or tell the owner.
Never change the shared contract below without telling the whole team.

## Shared data contract (source of truth)

### Tables

- `customers`: id, name, outlets[], language, delivery_days[], preferences
- `products`: sku, name_fr, name_en, aliases[], unit, pack_size, variable_weight, price, supplier_id, shelf_life_days
- `stock`: sku, quantity_on_hand, incoming, updated_at
- `messages`: id, channel, audio_url, transcript, language, customer_id, received_at
- `orders`: id, customer_id, outlet, delivery_date, status (`draft | needs_review | approved | rejected | exported`), source_message_ids[], confidence
- `order_lines`: id, order_id, product_id (sku), raw_text, quantity, unit, notes, confidence, flags[]
- `suppliers`: id, name, lead_time_days, min_order, contact
- `purchase_orders`: id, supplier_id, lines[], status (`draft | approved | sent`), created_at
- `forecasts`: sku, date, predicted_quantity, explanation

### Extraction output (api → web)

```json
{
  "language": "fr",
  "intent": "new_order | modify_order | repeat_order | question",
  "reference": {"type": "last_week | order_id | usual", "value": "1234"},
  "orders": [
    {
      "outlet": "Bastille",
      "delivery_date": "2026-11-24",
      "lines": [
        {"raw_text": "deux cagettes de tomates grappe", "sku": "TOM-GRAP",
         "quantity": 2, "unit": "cagette", "confidence": 0.94, "flags": []}
      ]
    }
  ],
  "clarifications_needed": ["Saumon: kg or fillets?"]
}
```

- `orders` is a list: one message can produce several orders (grouped orders, several outlets).
- `sku` is `null` when no catalog match; `flags` uses values such as `low_confidence`, `unknown_product`,
  `quantity_anomaly`, `ambiguous_unit`, `out_of_stock`.
- Allowed units: `kg`, `g`, `piece`, `colis`, `cagette`, `carton`, `botte`, `douzaine`, `litre`.

## Conventions

- Code, comments, identifiers and UI text in **English**. Customer audio and transcripts can be French or English.
- Python: 3.11+, type hints, `ruff` formatting. TypeScript: strict mode, `prettier`.
- Every user-facing agent action needs a human **approve** step (no silent sends).
- Small commits, one branch per feature (`p1/whatsapp-webhook`, `p3/inbox-ui`…), pull requests into `main`.
  `main` must always run and demo.
- Build against mocks when another module isn't ready: use the JSON contract above as fixture data.

## Secrets and data

- Never commit `.env`, API keys, audio files or large datasets. Copy `.env.example` to `.env` locally.
- Audio and big files go in Supabase Storage or the team Drive folder; only small seed files in `data/`.
