# Stockline Hackathon – Team Game Plan

> Snapshot of the shared plan doc (https://claude.ai/artifact/DcrA31tTs1D5jgyFpdYcGL), 2026-11-22.
> The doc is the living version; update it there and re-sync here if needed.

## 1. What we are building (one sentence)

**An AI order desk for food wholesalers: a customer sends a WhatsApp voice note in French or English, and a few seconds later a clean, ERP-ready order is waiting for one-click approval. The same platform then forecasts demand and drafts the purchase orders to suppliers.**

Everything lives in one web app with four tabs that tell one story:

| Tab | Hackathon task | What the judge sees |
| --- | --- | --- |
| **Inbox** | Voice notes → orders (task 1, our priority) | Voice note in, structured order out, with a confidence score per line and one-click approval |
| **Live call** | Live voice agent | During a call, the order form fills itself as the customer speaks |
| **Forecast** | Demand prediction | Expected quantity per product per day, with "why" explanations |
| **Purchasing** | Automatic purchasing | Supplier POs drafted from forecast minus stock, ready to approve and send |

Under the four tabs: a shared **customer memory** (who buys what, how often, at what price). This is what makes "same as last week" work, what feeds the forecast, and it is the term Stockline itself uses on its site.

## 2. Who judges us, and what they care about

Stockline is a YC S25 company from two Polytechnique alumni. They sell an **AI-native ERP for food wholesalers**, and order entry is their entry point. Their landing page tells us what they value (use their vocabulary in the pitch):

- **Order capture from phone, SMS, WhatsApp and email**, including informal requests such as "same as last week, double the tomatoes", "the usual", or a photo of a handwritten list. Supplier invoices too.
- **Company memory**: who buys what, at what price, how often; whether a customer cares more about quality or price.
- **Forecasting and purchasing**: demand peaks, shortages, churn, and suggested purchases.
- **Agents for selling, pricing and purchasing**: win back quiet accounts, sell short-dated stock, place supplier orders.
- **Human approval**: agents act only after the team approves. **Our app must have an approve button everywhere.**
- **Their customers**: fish, meat, cheese, produce and flowers. Prices change daily, products are cut to order, weights vary, and customers order at odd hours.

Their main competitors (good for the "why we are better" slide and for ideas):

- **Choco** (OrderAgent + VoiceAgent, built with OpenAI Realtime): multilingual capture across voicemail, WhatsApp, email and photos; one-scan human review; **Autopilot** sends confident orders straight to the ERP and flags only exceptions against customer history; the voice agent checks stock, proposes alternatives and upsells short-shelf-life items.
- **Pepper** (US, $50M Series C): Order Agent uses the **order guide and order history** to reach high accuracy; AI-generated order guides; alerts.
- **Butter / GrubMarket, Fresho, Cut+Dry, Rekki**: same category.

**Takeaway:** order capture alone is now standard. We win on (a) French-market details such as units, accents and slang, (b) memory-driven intelligence, (c) closing the loop from order to forecast to purchase in one demo.

**Action at H0:** ask the organisers for the judging criteria, whether they provide sample voice notes, a catalog or order history, and whether the demo must be live.

## 3. Priorities and scope

Rule 1: **finish every official task before building anything the brief did not ask for.** Judges grade against the brief first; a missing official task costs more than any extra earns.

Rule 2: **at every moment, `main` must contain a demo that works.** We add layers; we never break the previous one.

The brief (Stockline, translated) asks for exactly four things: *agents that listen to voice notes and take the orders, demand forecasting, purchasing that happens on its own, and a voice agent that enters the order live while you talk with your customers.*

| Priority | What | Status in the brief |
| --- | --- | --- |
| **MUST** | The four official tasks, each working end to end in a basic version | Required |
| **SHOULD** | Our notes: FR/EN quality, "same as last week" / order reference, grouped orders, multi-message merging | Not required, but they make task 1 credible to judges |
| **NICE** | Extras from section 7 (clarification loop, anomaly guard, autopilot…) | Not asked for; only once MUST is done and SHOULD is solid |

**Order inside MUST** (by importance and dependency):

1. **Voice notes → orders** (our starting point, the core of Stockline's business)
2. **Demand forecasting**
3. **Automatic purchasing** (built on the forecast)
4. **Live voice agent during a call** (official, but the hardest and most demo-risky, so it comes last and stays minimal: browser mic → streaming transcript → order form fills itself)

**Layer 0 – walking skeleton, MUST task 1 (by H6)** Upload an audio file → transcript → LLM extraction → JSON order → shown in the Inbox. Hard-coded catalog. Ugly UI is fine.

**Layer 1 – task 1 done properly, MUST (by H12)**

- Real WhatsApp intake (Twilio WhatsApp sandbox; it takes 10 minutes. Do **not** try Meta Business verification during the hackathon).
- French and English (the brief's users are French wholesalers; English is our second language).
- Catalog matching with aliases ("tomates grappe", "tomate cerise", "cherry tom"), units (kg, colis, cagette, carton, pièce, botte, douzaine, "un demi") and pack sizes.
- Confidence per line + review queue + approve / edit / reject.
- Confirmation message sent back to the customer on WhatsApp.

**Layer 2 – the other three official tasks, MUST (H12–H20)** Basic but end to end: forecast per product and day; supplier purchase orders drafted from forecast minus stock, with approval; live-call copilot v1 (see section 6). P4 can start forecasting from H2 since it only needs the dataset.

**Checkpoint 2 = all four official tasks demoable. Nothing from SHOULD or NICE is merged into the demo before this.** (Exception: work on SHOULD items can start on a branch by someone whose MUST piece is already done.)

**Layer 3 – our notes, SHOULD (H20–H26)**

- **"Same as last week" / "same as order #1234" / "the usual"**: the LLM calls a `get_order_history(customer, ref)` tool, copies the order, then applies edits ("but double the tomatoes, no lemons").
- **Grouped order**: one message → several orders. Covers (1) a customer with several outlets ("for the Bastille restaurant… and for Oberkampf…") and (2) one buyer ordering for several businesses. Model it as `Message 1 → N Orders`, each with its own delivery site and date.
- **Multi-message merging**: customers send three voice notes in a row ("ah, I forgot, add…", "cancel the leeks"). Merge messages from the same customer within an N-minute window into one draft order, and apply the corrections.
- Code-switching FR/EN within one message, noisy audio.

**Layer 4 – extras, NICE (only if ahead, before the H28 freeze)** Pick from section 7.

## 4. Team split (4 people)

Each person owns one module end to end and the interface around it. Names are placeholders; assign them at kickoff.

| Owner | Module | Owns |
| --- | --- | --- |
| **P1 – Voice & intake** | Audio → text | WhatsApp webhook, audio download, speech-to-text (STT) benchmark, language detection, later the live-call streaming |
| **P2 – Order intelligence** | Text → order | LLM extraction prompt and schema, catalog matching, history tool, grouped orders, corrections, confidence, eval set |
| **P3 – Platform** | App | DB schema, API, Inbox / Review UI, auth-less demo accounts, deployment, overall design polish |
| **P4 – Data, forecast & purchasing + pitch** | Brains & story | Synthetic dataset (catalog, customers, 6 months of orders), forecasting, purchase suggestions, pitch deck, demo script, backup video |

P4 starts with the dataset in the first 3 hours, because everyone else depends on it. One person (suggest P4) is also **"demo captain"**: they decide what is frozen and run rehearsals.

## 5. Timeline (~36 hours)

| Time | What | Exit criterion |
| --- | --- | --- |
| **H0–H2** | Kickoff: read the brief together, agree on the schema (section 8), create the repo and accounts, ask the organisers questions | Shared schema and repo exist; everyone can run the app locally |
| **H2–H6** | Layer 0 in parallel against mocks; P4 generates data | Audio file → order visible in UI |
| **H6–H12** | Layer 1: WhatsApp, matching, review queue, FR/EN | **Checkpoint 1:** a teammate sends a real WhatsApp voice note, and it appears correctly in the Inbox |
| **H12–H20** | Layer 2, the other official tasks: forecast and purchasing (P4, started at H2), live call v1 (P1), UI for all four tabs (P3), P2 hardens task 1 | **Checkpoint 2:** all four official tasks work end to end |
| **Night** | Sleep in two shifts of ~4h (P1+P3, then P2+P4). Tired teams lose demos | – |
| **H20–H28** | Layer 3 (SHOULD: our notes), eval set, then Layer 4 extras only if ahead | Accuracy number we can put on a slide |
| **H28** | **Feature freeze.** Only bug fixes from here | – |
| **H28–H33** | Demo script, deck, record a **backup video** of the full demo | Backup video exists |
| **H33–H36** | 3+ full rehearsals with a timer, Q&A prep | Pitch fits the time slot with 30 s to spare |

## 6. Technical choices

Keep the stack boring so the AI tools are most productive.

- **Frontend:** Next.js + Tailwind + shadcn/ui. Deploy to Vercel.
- **Backend:** FastAPI (Python, so forecasting and audio work stay in one language), deployed on Railway or Render. Alternative: everything in Next.js API routes if the team is stronger in TypeScript.
- **DB:** Supabase (Postgres + storage for audio + realtime so the Inbox updates live when a voice note arrives, which is a great demo moment).
- **WhatsApp:** Twilio WhatsApp sandbox → webhook → download media → queue.
- **Speech-to-text:** P1 benchmarks 3 options on our own 20 test clips in the first hours. Candidates: OpenAI `gpt-4o-transcribe` / Whisper, **Mistral Voxtral** (strong French, and a French-ecosystem pick may resonate with a Paris jury), ElevenLabs Scribe, Deepgram (best for streaming in the live call). **Pass the catalog's product names as a prompt / keyword boost**, because it greatly improves recognition of product names.
- **Extraction:** an LLM with tool use and structured JSON output. Tools: `search_catalog(query)`, `get_customer_history(customer_id)`, `get_order(order_ref)`, `check_stock(sku)`. Low temperature; JSON schema validation; retry on failure.
- **Catalog matching:** first fuzzy match + aliases, then embeddings, then **reranking by this customer's history** (if Le Bistrot always buys "tomate grappe", "tomates" means that). This history prior is where we beat a generic solution.
- **Forecasting (P4):** start with a strong baseline (same weekday average over the last 4 weeks × trend), then LightGBM or Prophet with weekday, holidays, weather and events as features if time allows. Show a baseline vs. model metric (MAPE). Explanations in plain words: "+30% on Friday because of the weekend; −20% because of the school holidays".
- **Purchasing:** `to_order = forecast over lead time + safety stock − stock on hand − incoming`, rounded to supplier pack size and minimum order. Group by supplier, draft one PO per supplier, approve → send (email or WhatsApp to supplier). Mind perishability: fish has a 1–2 day shelf life, so over-ordering is waste.
- **Live call (MUST, last of the four):** the brief says the agent records the order **while you talk with your customer**, so build a **copilot that listens** to the conversation, not a bot that answers. Browser mic → streaming STT → the LLM updates the order form every few seconds, highlighting new lines. Optional v2 (NICE): a fully autonomous voice agent for night orders (OpenAI Realtime or ElevenLabs Conversational AI) to match Choco.

## 7. Ideas beyond the brief (NICE: pick 2–3 only after MUST and SHOULD)

Ordered by impact for the effort:

1. **Smart clarification loop.** If a line is ambiguous ("5 de saumon": 5 kg? 5 fillets?), the agent automatically sends a WhatsApp question back to the customer and updates the order when the reply arrives. Very visible in a live demo.
2. **Anomaly guard.** "Le Bistrot usually orders 5 kg of salmon, this says 50 kg. Confirm?" Uses the memory, prevents costly errors, and matches Choco's "flag only exceptions" logic.
3. **"You forgot something" nudge.** "You usually also order lemons on Thursdays, should I add them?" Upsell + fewer missing items.
4. **Autopilot threshold.** A slider: orders above X% confidence from trusted customers go straight to "approved". Show the % of orders that needed no human review.
5. **Stock-aware substitutions.** Item out of stock → propose the closest alternative, and push short-dated stock to customers who buy similar items (Stockline lists this as a pricing-agent job).
6. **Variable weight and cut-to-order.** "2 whole sea bass, scaled and gutted" → quantity in pieces, estimated kg, preparation notes. This matches Stockline's fish/meat/cheese customers.
7. **Delivery logic.** Cut-off times ("orders after 22:00 go to the day after tomorrow"), delivery days per customer, delivery site per outlet.
8. **Ask your data.** A chat box: "Which customers stopped ordering this month?" → list + a drafted win-back message. Stockline uses this exact example on its site.
9. **ERP export.** One-click CSV/JSON export in a standard format, proving it plugs into existing software.
10. **Photo/handwriting and email intake.** Same pipeline, one more input type. Cheap if the extraction is clean.

## 8. Shared data contract (agree on this at H0)

This is the most important hour of the hackathon: if the schema is fixed, four people plus their AI assistants can work in parallel without conflicts. The source of truth is [`AGENTS.md`](../AGENTS.md).

**Tables:** `customers` (name, outlets, language, delivery days, preferences), `products` (sku, name_fr, name_en, aliases[], unit, pack_size, variable_weight, price, supplier_id, shelf_life_days), `stock`, `messages` (channel, audio_url, transcript, language, customer_id, received_at), `orders` (customer_id, outlet, delivery_date, status, source_message_ids[], confidence), `order_lines` (product_id, raw_text, quantity, unit, notes, confidence, flags[]), `suppliers`, `purchase_orders`, `forecasts`.

**Extraction output (the contract between P1/P2 and P3):**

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
         "quantity": 2, "unit": "cagette", "confidence": 0.94,
         "flags": []}
      ]
    }
  ],
  "clarifications_needed": ["Saumon: kg or fillets?"]
}
```

## 9. Tools and collaboration (3× Claude Pro, 1× Google AI Pro)

**Who uses what**

- **The three Claude Pro members (P1, P2, P3):** Claude Code in the terminal as your main coding agent, plus the Claude app for research and planning. Pro has usage limits that reset every few hours, so heavy agent use can run out mid-session. Use the lighter model for routine edits, keep the strongest one for hard problems (extraction prompt, tricky bugs), and don't all burn your limits during the same hours.
- **The Google AI Pro member (P4: data, forecast, pitch):** Gemini CLI or Gemini in the IDE for coding, Gemini with long context for the dataset and forecasting notebooks, NotebookLM / Google Slides for the pitch. Their module (Python, data, notebooks) is the most independent one, so a different AI tool doesn't matter there.
- **Everyone:** check the free GitHub Copilot offer in the GitHub Student Developer Pack. It is a useful fallback when your main assistant hits its limit.

**Subscriptions ≠ API keys.** Your app itself calls the models through APIs, which are billed separately from Claude Pro / Google AI Pro. Ask the organisers for API credits at H0. Google AI Studio has a free tier for the Gemini API, a good free option for extraction and even audio input. Set spending limits on every key.

**How we share work**

- **GitHub for all code.** One monorepo (`/web`, `/api`, `/ml`, `/data`), one branch per person/feature, small pull requests merged several times a day, `main` protected and always demoable.
- **`AGENTS.md` at the repo root** holding the schema, the JSON contract, conventions and "don't edit other modules' files". `CLAUDE.md` and `GEMINI.md` just point to it, so the four different assistants follow the same rules.
- **GitHub Issues + a Project board** as the todo list: one issue per task, assigned to its owner, columns To do / Doing / Done.
- **Preview deploys:** connect the repo to Vercel so every PR gets its own URL.
- **Not in git:** audio clips, large datasets and model files go in Supabase Storage (or a shared Google Drive folder); only small seed CSVs live in the repo. Secrets: commit a `.env.example`, share the real `.env` privately, never commit it.
- **Plans, decisions, results:** the shared plan doc (everyone can comment), the Google Drive folder for the pitch deck and demo videos.
- **Chat:** a WhatsApp or Discord group with three pinned items: the repo, the doc, the board. Pair on hard bugs with VS Code Live Share.
- **Rhythm:** 5-minute stand-up at each checkpoint, merge before each one, and nobody's agent changes the shared schema without telling the group.

## 10. Test data and evaluation

- **Record 30–50 real voice notes as a team** on day 1: French, English, mixed, fast speech, kitchen noise in the background, different accents, slang ("mets-moi", "comme d'hab"), corrections mid-sentence. These clips are our eval set and our demo material.
- Extra clips can be generated with TTS, but real voices are more convincing.
- **Metrics to put on a slide:** STT word error rate, **line-level order accuracy** (correct product + quantity + unit), % of orders needing no human edit, average processing time (seconds).

## 11. Demo and pitch

**Demo script (~3 min):**

1. **The problem in 15 s:** "Every morning, someone at a wholesaler listens to 200 voice notes and retypes them." Play one real, messy French voice note.
2. **The magic:** a judge (or teammate) sends a voice note from their phone live → it appears in the Inbox within seconds, structured, matched to the catalog. Then "same as last week but double the tomatoes" → works.
3. **The intelligence:** anomaly flag + automatic clarification question on WhatsApp + reply updates the order.
4. **The live call:** 20 seconds of conversation, the form fills itself.
5. **Close the loop:** Forecast tab → "tomorrow you need 120 kg of salmon" → Purchasing tab → supplier PO drafted → approve.
6. **Numbers:** accuracy on our eval set, time saved per order, then the vision.

**Rules:**

- Pre-seed the demo account so every tab looks alive (P4's dataset).
- Have the **backup video** ready, plus a pre-recorded voice note in case the venue Wi-Fi or WhatsApp fails.
- Name the product. Frame it with Stockline's words: order entry as the entry point, company memory, human approval.
- Prepare answers for: "How does it handle a product not in the catalog?", "What if the transcription is wrong?", "How would you integrate with an existing ERP?", "Cost per order?" (compute it: STT + LLM cost per voice note).

## 12. Risks and how we handle them

| Risk | Mitigation |
| --- | --- |
| WhatsApp setup fails | Twilio sandbox at H2; file upload + web recorder as fallback |
| Venue Wi-Fi dies during demo | Phone hotspot + backup video |
| Scope creep | Feature freeze at H28; demo captain decides |
| Integration hell at the end | Shared schema at H0, merge every few hours, checkpoints |
| API rate limits / cost | Spending limits, cache transcripts, small eval set |
| Exhaustion | Sleep shifts; nobody codes the last 3 hours |
