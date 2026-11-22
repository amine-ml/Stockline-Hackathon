# core/extraction – C2 Order building (Amine Khalil)

Implements `process(messages, memory) -> ExtractionResult` from `contracts/models.py`: the customer's
WhatsApp message(s) become orders with product codes, quantities, units, confidence and flags.

```
messages + Memory
   │
   ├─ prompt.py   builds the prompt: customer, last 4 orders, open quote, catalog, messages, rules
   ├─ llm.py      asks the LLM (Gemini by default) for intent, reference and lines (+ a suggested sku)
   ├─ matcher.py  checks each suggested sku against the words said (rapidfuzz + customer's usual products)
   ├─ flags.py    converts to the selling unit (Product.conversions), then confidence + flags: unknown_product,
   │              ambiguous_unit (no unit or unknown packaging), out_of_stock, quantity_anomaly (>3× usual), low_confidence
   └─ process.py  ties it together; confirm/reject of a quote, "same as last week", several outlets
   ▼
ExtractionResult (validated by the contract's pydantic models)
```

Design choices (decided by Amine K.): the LLM suggests and the code checks the product code; Gemini Flash
by default; anomaly above 3× the customer's usual quantity; rapidfuzz for fuzzy matching; packagings
converted with `Product.conversions` (contract), and a packaging that can't be converted is flagged.

| File | What |
| --- | --- |
| `process.py` | Entry point `process()`. Never crashes: if the LLM fails, returns a `question` result with a note for the wholesaler |
| `prompt.py` | Prompt (in French) and `LlmAnswer`, the JSON shape the LLM must return |
| `llm.py` | Gemini / Groq / Ollama / replay, fallback models, error classification, disk cache in `.cache/` (git-ignored) |
| `matcher.py` | Words → sku. `normalise()`, `Matcher.match(words, hint, usual_skus)` |
| `flags.py` | `to_selling_unit()` ("2 cagettes" → 12 kg), `usual_quantity()`, `finish_line()`: unit when obvious, confidence, flags |
| `local_memory.py` | `LocalMemory`: the `Memory` interface on `data/fixtures/*.json` |
| `replay/` | Recorded LLM answers for the 15 test cases (offline tests and demo fallback) |
| `tests/` | Tests, no network needed |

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

Settings (environment variables):

- `LLM_PROVIDER=gemini|groq|ollama|replay` (default `gemini`).
- `LLM_MODEL`: one model or a **fallback list**, tried in order. Default for Gemini:
  `gemini-3.5-flash-lite,gemini-3.7-flash,gemini-3.8-flash`. If a model is overloaded (503), out of free quota
  (429) or unknown (404), the next one answers. Free quotas are per model (e.g. 20 requests/day for
  `gemini-3.8-flash`), so the list also gives more requests per day. List the models your key can use:
  `python -c "import os; from google import genai; c=genai.Client(api_key=os.environ['GEMINI_API_KEY']); [print(m.name) for m in c.models.list() if 'flash' in m.name]"`
- `LLM_CACHE=0` to skip the cache.

Retries are limited so quota use is predictable (at most 2 requests per model per message, no hidden retries
in Google's library). If no model can answer, `process()` still returns the "check by hand" result, and
`run_eval` stops and prints the real error (`--keep-going` to continue anyway).

## Use from the Platform (P1)

```python
from core.extraction.process import process
result = process(messages, memory)   # memory = your DB implementation of contracts.models.Memory
```

Pass all messages of the same customer received within a few minutes in one call: they are merged into
one order. For a reply to a quote, `memory.open_quotes()` must return the quote.
`process(..., input_confidence=0.6)` lowers line confidence when C1's transcription is unsure.

## Known limits / next

- Real Gemini run (22 Nov): 15/15 (before cases 16–18 were added) on `gemini-3.5-flash-lite`, 1.6 s per case. Our own test cases: need a harder set.
- Replay only knows the 15 test messages; anything else falls back to "check by hand".
- Next: more cases (photos as text from C1, "comme d'habitude", order number), a cheaper prompt for big
  catalogs (`relevant_products`), wire C1's `Transcript` once it exists.
