# Stockline Hackathon

AI order desk for food wholesalers: WhatsApp messages (voice, text, photos – French/English) become
structured orders, approved in one click, then feed demand forecasting and automatic supplier purchasing.

- Rules for humans and coding assistants: [AGENTS.md](AGENTS.md) (read first)
- Shared contract between the two pairs: [contracts/models.py](contracts/models.py)
- Team status: [docs/status/](docs/status/)

## Team: two pairs

We work as two pairs joined by one interface, `process(messages, memory) -> ExtractionResult`
([contracts/models.py](contracts/models.py)). Each person only edits their own folders.
Full rules: [AGENTS.md](AGENTS.md) section 2.

| Pair | Role | Does | Folders |
| --- | --- | --- | --- |
| **Core** | C1 – Understanding | Speech-to-text FR/EN, text cleanup, later photos | `core/inputs/` |
| **Core** | C2 – Order building | Extraction, catalog matching, "same as last week", merging messages, reading customer replies to a quote, eval | `core/extraction/`, `core/eval/`, `data/fixtures/` |
| **Platform** | P1 – Plumbing | WhatsApp intake, database, API, sending quotes, order statuses, deployment | `api/` |
| **Platform** | P2 – Product | Seed data, web UI (Inbox, exception queue, approve), forecast, purchasing | `web/`, `ml/`, `data/seed/` |

Names: **C1 = Mohamed Amine**, **C2 = Amine Khalil**, **P1 = Youssef**, **P2 = Daycem**.

## Folders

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
