# amine (Amine Khalil) – C2 Order building

- Done since last sync: `data/fixtures/` (35 products, 5 customers, 4 weeks of history, open quote, 15 test cases), `LocalMemory`, `process()` (Gemini + matcher + flags), eval script. 58 offline tests pass; 15/15 cases in replay mode.
- In progress: first run against the real Gemini API, then more test cases.
- Blocked / waiting on: nothing.
- I need from others: P1 – call `process(messages, memory)` with all messages of a customer received within a few minutes; `open_quotes()` must return the waiting quote. C1 – a transcript confidence I can pass as `input_confidence`.
- Contract changes I want: none for now.
