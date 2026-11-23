# AGENTS.md – rules for every coding assistant and human on this repo

Claude Code (3 of us), Codex (1 of us) and humans all follow this file. Codex reads it directly; Claude
Code reaches it through `CLAUDE.md`. **Read it fully before any change.** If a request conflicts with these
rules, stop and ask the human.

## 0. The human decides, the assistant explains

This rule comes first. We all use similar assistants; if they make the decisions, every team ends up with
the same product. **The ideas and choices must come from the human.**

- **Before writing code:** explain in a few plain sentences what you plan to do and why, and what the
  alternatives are. Wait for the human's OK. For small fixes one sentence is enough.
- **Don't decide product or design questions alone:** features, what the customer sees, how the wholesaler
  works, data model, choice of library or AI model. Give 2–3 options with pros and cons and a
  recommendation, then let the human choose.
- **Before every commit / push:** explain what changed, why, and what could break, in plain words. The
  human reads it, thinks about it, and says OK or asks for changes. No push without that OK.
- **Ask, don't guess:** if the request is unclear, ask a short question instead of picking for the human.
- **Help the human understand:** if they don't understand the code you wrote, explain it until they do.
  Each person must be able to explain their own module to the jury.
- Prefer suggesting ideas the human hasn't thought of, and challenge their idea if you see a problem.

## 1. Project

AI order desk for food wholesalers (Stockline hackathon). Customers send WhatsApp messages (voice notes,
text, photos) in French or English. We turn them into a **quote** sent back to the customer on WhatsApp;
**the customer confirms or corrects it**, and the order is placed only once confirmed. The wholesaler only
handles exceptions. Then: demand forecasting, automatic supplier purchase orders, and optional extras.

Pitch line: *the customer validates their own order, the wholesaler only handles the exceptions.*

## 2. Team and ownership

Two pairs, separated by one interface (section 3). Each person owns their folders; **only edit your own
folders**. Need a change elsewhere? Tell the owner (team chat or a GitHub issue), don't do it yourself.

| Pair | Person | Owns | Folders |
| --- | --- | --- | --- |
| **Core** | C1 – Understanding | Speech-to-text FR/EN (incl. mixed languages), text cleanup, later photos/handwriting | `core/inputs/` |
| **Core** | C2 – Order building | LLM extraction, catalog matching, "same as last week", multi-message merge, confidence + flags, understanding customer replies to a quote (yes / corrections), eval | `core/extraction/`, `core/eval/`, `data/fixtures/` |
| **Platform** | P1 – Plumbing | WhatsApp intake, database, API, sending quotes and receiving customer replies, order status changes, deployment | `api/` |
| **Platform** | P2 – Product | Seed data, web UI (Inbox with order statuses, exception queue, approve), quote layout, forecasting, purchasing, extras | `web/`, `ml/`, `data/seed/` |
| everyone | – | Shared contract, docs, your own status file | `contracts/` (by PR only), `docs/` |

Names: **C1 = Mohamed Amine**, **C2 = Amine Khalil**, **P1 = Youssef**, **P2 = Daycem**.

Priorities:

- **Core:** one voice note → correct order → customer replies to a quote ("oui", "non, 3 kg pas 5") →
  "the usual / same as last week" → several messages merged → one message for several outlets → photos.
- **Platform:** DB + API → WhatsApp intake → quote sent on WhatsApp + customer reply handled → Inbox with
  statuses and exception queue → reminders for unanswered quotes → forecast → purchasing → extras
  (anomaly guard, "you forgot X", ERP export, live call).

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

### Order lifecycle (quote flow)

1. Customer message arrives → `process()` builds the order → status `draft`.
2. **Clean order** (every line matched, in stock, no flag) → a quote is sent to the customer on WhatsApp →
   `quote_sent`. **Any flag** (unknown product, out of stock, unusual quantity, ambiguous unit) →
   `needs_review`: the wholesaler checks it and approves before the quote is sent.
3. The customer replies; the Platform passes the reply to `process()` with the open quote in `Memory`:
   - "oui", "ok", a Confirm button → intent `confirm_quote` → `confirmed`. The order is placed.
   - A correction ("non, 3 kg pas 5", "ajoute des citrons") → intent `modify_order` → new quote version,
     back to step 2.
   - "annule" → intent `reject_quote` → `rejected`.
   - No answer after a set delay → `no_reply`: remind the customer, or the wholesaler decides.
4. `confirmed` orders feed preparation, forecasting and purchasing; `exported` once sent to an ERP.

At every step the customer is kept informed by automatic messages that don't commit the wholesaler
(acknowledgement, "en cours de vérification", "petit souci technique", clarification question): see the
rule on customer messages in section 6.

Confirmation is a simple reply or button, no signature. Store the customer's reply and its time as proof.
WhatsApp allows free-form messages only within 24 h of the customer's last message; later reminders need
a pre-approved template.

## 4. Sync ritual (every 1–2 hours)

Everyone does it at roughly the same time, when the team chat says "sync".

- **Claude Code:** run `/sync`.
- **Codex:** type `sync` (or "run the sync ritual from AGENTS.md").
- **By hand:** follow the same steps.

When asked to "sync", the assistant runs these steps in order, in short lines:

1. **Check:** show the current branch and `git status`. If on `main`, stop and ask which branch to use.
2. **Freeze:** run the tests of the human's module if they exist. If something is broken, ask whether to
   fix it, stub it, or push anyway.
3. **Status:** update `docs/status/<first-name>.md` (ask the name if unknown): done since last sync, in
   progress, blocked, needs from others, contract changes wanted. Under 15 lines.
4. **Push:** show the changed files and a proposed commit message, **wait for OK**, then commit and push
   the branch. Warn if files outside the human's own folders (section 2) were touched. Open or update
   the pull request to `main`; the pair partner reviews and merges it if it runs.
5. **Read the others:** `git fetch --all`. Read `.git/last-sync` if it exists (hash of `origin/main` at the
   previous sync), otherwise look at the last 3 hours. Summarise new commits on `origin/main` and the
   other remote branches, read every `docs/status/*.md`, check whether `contracts/` changed.
6. **Update:** propose `git merge origin/main` into the branch; do it after OK. Resolve conflicts only in
   the human's own folders, ask about anything else.
7. **Report:** at most 10 lines: what each teammate did, what affects this module, contract changes,
   anything someone is waiting on. Then write the current `origin/main` hash to `.git/last-sync`.

## 5. Git

- Branch names: `<first-name>/<feature>`, e.g. `youssef/extraction`. One branch per feature, small PRs.
- Never push to `main` directly, never force-push, never rewrite shared history.
- Assistants commit or push only when their human asks (the sync ritual counts as asking), and always
  after explaining the change and getting an OK (section 0).
- Commit messages: short, in English, say what and why.

### Two GitHub repos during the hackathon

- **Team repo** (`amine-ml/Stockline-Hackathon`, this one): all daily work, branches and pull requests.
- **Submission repo** (created by Youssef on Mon 23/11 at 20:00, URL added here once it exists): receives
  only **validated** versions of `main`, from Mon 19:00 to Tue 18:00.
- A version is validated when it is merged into `main`, runs, and the team agreed at a sync or a meeting
  point. Then the same `main` is pushed to **both** repos at the same time, so they never differ.
- Only Youssef pushes to the submission repo (remote `submit`):
  `git push origin main && git push submit main`. Nobody works or opens branches there.

## 6. Code conventions

- Code, identifiers, comments, UI text: **English**. Customer messages and transcripts: French or English.
- Python 3.11+, type hints, pydantic models from `contracts/`, `ruff` formatting.
- TypeScript strict, `prettier`. Generate API types from the FastAPI OpenAPI schema, don't retype them.
- Keep things simple and runnable locally. Each module has a short `README.md` with how to run and test it.
- **Messages to customers: inform freely, commit only with a human.** Keep the customer informed at every
  step. Validated by the team lead on 23/11.
  - **Sent automatically** (they don't commit the wholesaler to anything): acknowledgements ("bien reçu,
    en cours de traitement"), status updates ("en cours de vérification", "petit souci technique, nous
    revenons vers vous"), clarification questions ("5 kg ou 5 pièces ?"), and confirming what the customer
    just decided ("commande confirmée", "commande annulée").
  - **The one exception that commits but is automatic:** the quote of a **clean** order (section 3). The
    order is still placed only after the customer says yes. The wholesaler can switch auto-quotes off.
  - **Needs the wholesaler's approval** (they commit him): any price outside a clean quote, a discount, a
    substitution or alternative product, availability or delivery promises ("oui on livre dimanche"), the
    quote of an order under review.
  - **Suppliers:** nothing is sent without the wholesaler's approval.

## 7. Tools and costs

Coding assistants: 3× Claude Pro (Claude Code) and 1× ChatGPT plan (Codex). These subscriptions do **not**
pay for the API calls our app makes. We have no API credits by default, so use free options first;
anything paid must be optional behind an env var.

- Speech-to-text: `faster-whisper` locally (auto language detection FR/EN), or Groq Whisper free tier.
- LLM: Gemini API free tier (Google AI Studio), Groq free tier, or Ollama locally.
- Database: SQLite locally. WhatsApp: Twilio sandbox, with file upload as the fallback.
- Settings and keys go in `.env` (copy `.env.example`). Add new variables to `.env.example` with a comment.

## 8. Secrets and data

- Never commit `.env`, API keys, audio files, real customer data or large files.
- Small seed and fixture files (JSON/CSV) live in `data/`. Audio goes in the team Drive folder.
