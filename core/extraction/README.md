# core/extraction – C2 Order building (Amine Khalil)

Implements `process(messages, memory) -> ExtractionResult` from `contracts/models.py`: the customer's
WhatsApp message(s) become orders with product codes, quantities, units, confidence and flags.

```
messages + Memory
   │
   ├─ prompt.py   builds the prompt: customer, last 4 orders, open quote, catalog, messages, rules
   ├─ llm.py      asks the LLM (Gemini by default) for intent, reference and lines (+ a suggested sku)
   ├─ matcher.py  checks each suggested sku against the words said (rapidfuzz + customer's usual products)
   ├─ flags.py    confidence + flags: unknown_product, ambiguous_unit, out_of_stock, quantity_anomaly (>3× usual), low_confidence
   └─ process.py  ties it together; confirm/reject of a quote, "same as last week", several outlets
   ▼
ExtractionResult (validated by the contract's pydantic models)
```

Design choices (decided by Amine K.): the LLM suggests and the code checks the product code; Gemini Flash
by default; anomaly above 3× the customer's usual quantity; rapidfuzz for fuzzy matching.

| File | What |
| --- | --- |
| `process.py` | Entry point `process()`. Never crashes: if the LLM fails, returns a `question` result with a note for the wholesaler |
| `prompt.py` | Prompt (in French) and `LlmAnswer`, the JSON shape the LLM must return |
| `llm.py` | Gemini / Groq / Ollama / replay, retry once, disk cache in `.cache/` (git-ignored) |
| `matcher.py` | Words → sku. `normalise()`, `Matcher.match(words, hint, usual_skus)` |
| `flags.py` | `finish_line()`: unit when obvious, confidence, flags |
| `local_memory.py` | `LocalMemory`: the `Memory` interface on `data/fixtures/*.json` |
| `replay/` | Recorded LLM answers for the 15 test cases (offline tests and demo fallback) |
| `tests/` | 58 tests, no network needed |

## Run

From the repo root:

```bash
pip install -r core/extraction/requirements.txt
pytest core/extraction                                 # offline, ~1 s

# with the real LLM (put GEMINI_API_KEY in .env or export it)
export GEMINI_API_KEY=...                              # free at https://aistudio.google.com
python -m core.eval.run_eval                           # scores on the 15 cases
python -m core.eval.run_eval --case 06 --show          # one case, full output

LLM_PROVIDER=replay python -m core.eval.run_eval       # offline, recorded answers
```

`.env` settings: `LLM_PROVIDER=gemini|groq|ollama|replay`, `LLM_MODEL` (optional, default
`gemini-flash-latest`; check the exact model names in your AI Studio console), `LLM_CACHE=0` to skip the cache.

## Use from the Platform (P1)

```python
from core.extraction.process import process
result = process(messages, memory)   # memory = your DB implementation of contracts.models.Memory
```

Pass all messages of the same customer received within a few minutes in one call: they are merged into
one order. For a reply to a quote, `memory.open_quotes()` must return the quote.
`process(..., input_confidence=0.6)` lowers line confidence when C1's transcription is unsure.

## Known limits / next

- Not yet run against the real Gemini API (no network in the setup session): first real run will tell.
- Replay only knows the 15 test messages; anything else falls back to "check by hand".
- Next: more cases (photos as text from C1, "comme d'habitude", order number), a cheaper prompt for big
  catalogs (`relevant_products`), wire C1's `Transcript` once it exists.
