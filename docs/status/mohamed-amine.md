# Mohamed Amine — C1 input ingestion

- Done: text and supplied transcripts, Groq/Gemini/local STT, Gemini photo OCR, CLI and setup.
- Verification: 64 C1 tests, 89 C2 tests, 18 replay cases through C1 → C2, and an offline CPU voice-note smoke test.
- Integration: `from core.inputs import ingest_message, ingest_messages`. Both accept optional `Memory`.
- Next: P1/C2 can pass stored media through ingestion and route empty or uncertain replies for review.
- Shared contract: current `InboundMessage`, `Memory` and `ExtractionResult` suffice.
