# Work log – Amine Khalil (C2 Order building)

Running log of what was done, decided and why. Newest entries at the bottom.
Short status for the team lives in `docs/status/amine.md`; this file keeps the full history.

How to add an entry:

```markdown
## YYYY-MM-DD HH:MM – short title
- Done: …
- Decided: … (and why)
- Open: …
```

---

## 2026-11-22 16:44 – Hackathon kickoff and plan

- Read the Stockline brief: WhatsApp voice orders → orders, demand forecasting, automatic purchasing, live voice agent.
- Researched Stockline (YC S25, "AI-native ERP for food wholesalers") and competitors (Choco, Pepper).
- Wrote a first team plan (claude.ai doc + `docs/PLAN.md`), then a condensed version and MUST / SHOULD / NICE priorities.
- Decided: GitHub monorepo for code, `AGENTS.md` as the shared rules file for all coding assistants.

## 2026-11-22 17:09 – Repo created

- Pushed the first commit to `amine-ml/Stockline-Hackathon`: plan, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, README, `.env.example`, `.gitignore`.

## 2026-11-22 18:44 – Switched to Youssef's setup

- Youssef proposed new team rules on `youssef/ma-partie`: two pairs (Core / Platform), shared contract `contracts/models.py`, `/sync` ritual, free tools first.
- Decided: follow Youssef's rules; `AGENTS.md` is the source of truth and wins over `docs/`.
- PR #1: removed the old plan files. PR #2, #3: merged Youssef's work (Codex instead of Gemini CLI, quote flow).
- PR #4: README shows the two pairs on the repo front page.
- Replaced the claude.ai doc content with a copy of `AGENTS.md` (repo stays the reference).
- Roles (AGENTS.md): C1 Mohamed Amine, **C2 Amine Khalil (me)**, P1 Youssef, P2 Daycem.

## 2026-11-22 19:17 – Started C2 (Order building)

- C1 has not started: I work from fake text messages; C1's transcripts plug in later.
- Deleted the `core/inputs/` draft written by mistake when I thought I was C1 (never pushed).
- Decided: invent realistic fixtures in `data/fixtures/` (my folder) for tests and the demo.

## 2026-11-22 19:37 – Design choices for `process()` (AGENTS.md rule 0: my decisions)

- Product matching: **the LLM suggests a product code, the code checks it** (vs code-only or LLM-only).
  Why: best accuracy, and the LLM can never invent a code.
- AI model: **Gemini Flash** (free tier), default `LLM_MODEL=gemini-flash-latest`; Groq / Ollama available.
- Unusual quantity: flag when **> 3× the customer's usual** quantity (median of past orders).
- Fuzzy matching library: **rapidfuzz**.

## 2026-11-22 19:50 – C2 first version built (branch `amine/extraction`, not pushed yet)

- `data/fixtures/`: 35 products, 5 customers (incl. 2 outlets, English speaker, open quote Q-1001, new customer),
  4 weeks of history, stock, 15 test cases + README.
- `core/extraction/`: `process.py`, `prompt.py`, `llm.py` (Gemini/Groq/Ollama/replay + cache), `matcher.py`,
  `flags.py`, `local_memory.py`, recorded answers in `replay/`, README, requirements.
- `core/eval/run_eval.py`: scores intent, reference, lines (product + quantity + unit) and flags.
- Results: 58 offline tests pass; 15/15 cases in replay mode (incl. wrong / missing LLM hints fixed by the matcher).
- Learned: *open quote* = quote sent to the customer and waiting for "oui" / correction / "annule"
  (status `quote_sent`); *intent* = what the customer wants to do (new order, repeat, modify, confirm, reject, question).

## 2026-11-22 20:09 – Pushed, PR #8 open

- Pushed `amine/extraction` (rebased on latest main, which added the submission-repo rule) and opened PR #8,
  reviewer Mohamed Amine. Not merged.

## 2026-11-22 21:18 – Windows encoding fix

- On my Windows laptop 7 replay tests failed: exactly the cases with accents ("voilà", "entrecôte", "échalotes").
- Cause: files were read with `read_text()` without `encoding="utf-8"`; Windows defaults to another encoding,
  so "é" became "Ã©". It also garbled accented catalog names, which would have broken matching with Gemini too.
- Fix: every file read/write now says `encoding="utf-8"` (5 files). Reproduced and verified: 58 tests pass.
- Also: fixed my laptop's Git login (was signed in with the wrong GitHub account, now `amine-ml`).
- Made a French PDF explaining the pipeline and each member's role (not in the repo).

## 2026-11-22 21:51 – First real runs with Gemini: 15/15

- Got a free Gemini API key (AI Studio, personal Google account).
- Problem 1: default model `gemini-flash-latest` → 404 "model not found". Listed the models my key can use
  (`models.list()`): gemini-2.5-flash, 3.1-flash-lite, 3.5-flash(-lite), 3.6/3.7/3.8-flash, …
- Problem 2: `gemini-3.8-flash` → 503 "high demand" (Google's servers overloaded), then 429: the free tier
  allows only **20 requests per day for this model** (quota is per model, resets ~11 h later).
- Each failure was hidden by the eval as "intent question" (the fallback), which made diagnosis slow.
- Switched to **`gemini-3.5-flash-lite`**: **15/15 cases, 100% intent / reference / lines / flags, 1.6 s per case.**
- Learned: tokens per request depend on our prompt (~2,000 input tokens), not on the model; the limit that
  matters is requests per day, which differs per model (lite models are more generous).
- Caveat: the 15 cases were written by us while designing the prompt; need a harder set written by someone
  else (teammate, real transcripts from C1) for a score we can defend in the pitch.

## 2026-11-22 22:20 – Fallback models and visible LLM errors

- Decided (after tonight's 404 / 503 / 429 problems):
  1. no retry on a daily-quota error (429 "per day") or unknown model (404): go to the next model at once;
  2. `LLM_MODEL` accepts a fallback list; default `gemini-3.5-flash-lite,gemini-3.7-flash,gemini-3.8-flash`
     (protects the live demo when one model is overloaded or out of quota; quotas are per model);
  3. `run_eval` prints which model answered each case, and when no model can answer it prints the real error
     and stops (`--keep-going` to continue);
  4. Google's library's hidden retries turned off: at most 2 requests per model per message.
- Invalid / missing key stops immediately (every model would fail the same way).
- 14 new tests with fake providers (72 tests total), replay still 15/15.

## 2026-11-22 22:31 – PR #8 merged

- Merged PR #8 into main myself, without Mohamed Amine's review (my choice; to announce in the team chat).
- Checked first that no API key was in the code. Each person keeps their own key; P1 needs one on the demo machine.

## 2026-11-22 23:10 – Unit conversions (contract PR #9 + feature branch)

- Problem: customers order in packagings ("2 cagettes") while stock, history and prices are in the selling unit
  (kg, piece). The code kept the customer's unit and silently skipped the stock / quantity checks.
- Decided: **option C**, put conversions in the shared contract (one source of truth for C2 checks, P1 prices,
  P2 display) rather than in my own file (option B).
- **PR #9 (contract only)**: `Product.conversions: dict[Unit, float] = {}`, e.g. `{"cagette": 6, "carton": 10}`.
  Optional, nothing breaks. Waiting for approval from Youssef or Daycem (AGENTS.md section 3).
- Decided: a unit that can't be converted ("un carton de saumon") is **flagged `ambiguous_unit`**
  (the wholesaler checks) rather than let through.
- Branch `amine/unit-conversions` (on top of PR #9): conversions for 22 products in the fixtures, lemons stock
  8 kg, `to_selling_unit()` (+ universal g -> kg, douzaine -> 12 pieces) used for stock and unusual-quantity
  checks (past orders converted too), packagings shown to Gemini in the prompt, cases 16–18.
  89 tests pass, replay 18/18. Prompt changed -> the next real Gemini run uses new requests (no cache).

### Open

- [x] Commit, push `amine/extraction` and open a PR (PR #8, review by Mohamed Amine).
- [x] First run with the real Gemini API (15/15 on gemini-3.5-flash-lite).
- [x] Default model + fallbacks, visible LLM errors in the eval (changes 1–4).
- [ ] Harder test set written by a teammate who didn't see the prompt; report that score in the pitch.
- [ ] Safer corrections: LLM returns only the changes, code applies them to the quote (no line can disappear).
- [x] Stock / quantity checks when units differ (conversions, PR #9 + branch `amine/unit-conversions`).
- [ ] Get PR #9 approved by Youssef or Daycem, merge it, then open the feature PR.
- [ ] More test cases: "comme d'habitude", order number, photo text from C1.
- [ ] Plug in C1's transcript (`input_confidence`) once it exists.
