# Stockline Hackathon

AI order desk for food wholesalers: WhatsApp messages (voice, text, photos – French/English) become
structured orders, approved in one click, then feed demand forecasting and automatic supplier purchasing.

- Rules for humans and coding assistants: [AGENTS.md](AGENTS.md) (read first)
- Shared contract between the two pairs: [contracts/models.py](contracts/models.py)
- Team status: [docs/status/](docs/status/) · Background plan: [docs/PLAN.md](docs/PLAN.md)

| Folder | Content | Pair |
| --- | --- | --- |
| `core/` | Messages → order: speech-to-text, extraction, catalog matching, eval | Core |
| `api/` | WhatsApp intake, database, API | Platform |
| `web/` | Inbox, review/approve, forecast and purchasing screens | Platform |
| `ml/` | Forecasting and purchasing | Platform |
| `data/` | `seed/` (catalog, customers, history) and `fixtures/` (example messages + expected orders) | both |
| `contracts/` | Shared pydantic models (change by PR only) | both |

## Setup

```bash
cp .env.example .env   # fill in your keys, never commit .env
```
