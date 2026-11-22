# Stockline Hackathon

AI order desk for food wholesalers: WhatsApp voice notes (French/English) become structured orders,
approved in one click, then feed demand forecasting and automatic supplier purchasing.

- Plan: [short version](docs/PLAN_SHORT.md) · [full version](docs/PLAN.md)
- Rules for humans and coding assistants: [AGENTS.md](AGENTS.md)

| Folder | Content |
| --- | --- |
| `api/` | FastAPI backend (intake, speech-to-text, extraction) |
| `web/` | Next.js frontend (Inbox, Live call, Forecast, Purchasing) |
| `ml/` | Forecasting and purchasing |
| `data/` | Seed data and eval set metadata |

## Setup

```bash
cp .env.example .env   # fill in your keys, never commit .env
```
