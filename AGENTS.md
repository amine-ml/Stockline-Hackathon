# AGENTS.md – rules for every coding assistant and human on this repo

Claude Code, Gemini CLI, Copilot and humans all follow this file. **Read it fully before any change.**
If a request conflicts with these rules, stop and ask the human.

## 1. Project

AI order desk for food wholesalers (Stockline hackathon). Customers send WhatsApp messages (voice notes,
text, photos) in French or English. We turn them into structured orders that a human approves in one click.
Then: demand forecasting, automatic supplier purchase orders, and optional extras.

## 2. Team and ownership

Two pairs, separated by one interface (section 3). Each person owns their folders; **only edit your own
folders**. Need a change elsewhere? Tell the owner (team chat or a GitHub issue), don't do it yourself.

| Pair | Person | Owns | Folders |
| --- | --- | --- | --- |
| **Core** | C1 – Understanding | Speech-to-text FR/EN (incl. mixed languages), text cleanup, later photos/handwriting | `core/inputs/` |
| **Core** | C2 – Order building | LLM extraction, catalog matching, "same as last week", multi-message merge, confidence + flags, eval | `core/extraction/`, `core/eval/`, `data/fixtures/` |
| **Platform** | P1 – Plumbing | WhatsApp intake, database, API, replies to customers, deployment | `api/` |
| **Platform** | P2 – Product | Seed data, web UI (Inbox, review, approve), forecasting, purchasing, extras | `web/`, `ml/`, `data/seed/` |
| everyone | – | Shared contract, docs, your own status file | `contracts/` (by PR only), `docs/` |

Fill in names: C1 = ?, C2 = ?, P1 = ?, P2 = ?

Priorities:

- **Core:** one voice note → correct order → "the usual / same as last week" → several messages merged →
  one message for several outlets → photos.
- **Platform:** DB + API → WhatsApp intake → Inbox with approve → confirmation / clarification reply on
  WhatsApp → forecast → purchasing → extras (anomaly guard, "you forgot X", ERP export, live call).

## 3. The interface between the two pairs

Defined in code in [`contracts/models.py`](contracts/models.py). This is the source of truth.

```python
process(messages: list[InboundMessage], memory: Memory) -> ExtractionResult
```

- **Core** implements `process` in `core/` and tests it with a local `Memory` built from JSON files.
- **Platform** turns WhatsApp messages into `InboundMessage`, implements `Memory` on the real database,
  calls `process`, and stores / shows the `ExtractionResult`.
- Neither pair waits for the other: build against `data/fixtures/` (example messages + expected output).

**Contract changes:** only through a pull request touching `contracts/`, approved by one person from each
pair, announced in the team chat. Never change it silently, never change it inside a feature PR.

## 4. Sync ritual (every 1–2 hours)

Everyone does it at roughly the same time, when the team chat says "sync". Claude Code: run `/sync`.
Gemini CLI: run `/sync`. Others: follow these steps by hand.

1. **Freeze:** get your work to a state that runs (stub what's unfinished). Run your tests.
2. **Status:** update your file `docs/status/<your-name>.md` (done, in progress, blocked, what you need
   from others, contract changes you want).
3. **Push:** commit on your branch and push it. Open or update your pull request to `main`.
4. **Merge:** your pair partner reviews quickly; merge into `main` if it runs. `main` must always run.
5. **Read the others:** fetch, read what changed on `main` and the other branches since your last sync,
   and read everyone's `docs/status/*.md`. Update your own branch from `main` (`git merge origin/main`).
6. **Report:** your assistant tells you in a few lines what the others did, what affects your module,
   and any conflict or contract change.

## 5. Git

- Branch names: `<first-name>/<feature>`, e.g. `youssef/extraction`. One branch per feature, small PRs.
- Never push to `main` directly, never force-push, never rewrite shared history.
- Assistants commit or push only when their human asks (the sync ritual counts as asking).
- Commit messages: short, in English, say what and why.

## 6. Code conventions

- Code, identifiers, comments, UI text: **English**. Customer messages and transcripts: French or English.
- Python 3.11+, type hints, pydantic models from `contracts/`, `ruff` formatting.
- TypeScript strict, `prettier`. Generate API types from the FastAPI OpenAPI schema, don't retype them.
- Keep things simple and runnable locally. Each module has a short `README.md` with how to run and test it.
- Every agent action that reaches a customer or a supplier needs a human **approve** step. No silent sends.

## 7. Tools and costs

We have no API credits by default. Use free options first; anything paid must be optional behind an env var.

- Speech-to-text: `faster-whisper` locally (auto language detection FR/EN), or Groq Whisper free tier.
- LLM: Gemini API free tier (Google AI Studio), Groq free tier, or Ollama locally.
- Database: SQLite locally. WhatsApp: Twilio sandbox, with file upload as the fallback.
- Settings and keys go in `.env` (copy `.env.example`). Add new variables to `.env.example` with a comment.

## 8. Secrets and data

- Never commit `.env`, API keys, audio files, real customer data or large files.
- Small seed and fixture files (JSON/CSV) live in `data/`. Audio goes in the team Drive folder.
