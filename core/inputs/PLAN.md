# C1 Implementation Plan — `core/inputs/` (Understanding & Input Ingestion)

> **Owner:** Mohamed Amine (`C1 – Understanding`)  
> **Scope:** Speech-to-Text (FR / EN / mixed), non-destructive text cleanup, language detection, multi-message input normalization, and image/handwriting transcription.  
> **Read first:** `AGENTS.md` and `contracts/models.py` before writing any code.

---

## 1. Strict Repository Rules (from `AGENTS.md`)

1. **Folder ownership:** Only create/edit files inside:
   - `core/inputs/`
   - `docs/status/mohamed-amine.md` (during syncs)
   - `.env.example` (only to document new env vars with comments)
   - **NEVER edit** `contracts/models.py`, `core/extraction/`, `core/eval/`, `api/`, `web/`, `ml/`, or `data/seed/`.
2. **Git discipline:** Work on a feature branch named `mohamed-amine/<feature>` (e.g., `mohamed-amine/inputs-pipeline`). Never commit or push without explicit approval from the human.
3. **Code style:** Python 3.11+, strict type hints, Pydantic v2 models, `ruff` formatting/linting. All code, identifiers, docstrings, comments, and logs must be in **English**. Customer transcripts stay in their original **French / English / mixed** language.
4. **Zero-cost default:** All default providers must work at **$0** (free tier or local). Any paid option must be opt-in behind an environment variable.
5. **Secrets & media:** Never commit `.env`, API keys, real customer data, or audio/image files. Keep unit tests lightweight with mocks or tiny programmatically generated WAV buffers in `tmp_path`.

---

## 2. Interface with `contracts/models.py` and C2 (`core/extraction/`)

### 2.1 Inputs received by `core/inputs/`
From `contracts/models.py`:
- `InboundMessage`:
  - `id: str`
  - `channel: Literal["whatsapp", "upload", "email", "call"]`
  - `sender_phone: str`
  - `customer_id: str | None`
  - `received_at: datetime`
  - `type: Literal["audio", "text", "image"]`
  - `text: str | None` — present for `text` messages, optional caption for `image`, or **pre-existing transcript** for `audio` (e.g., fixtures or call transcripts).
  - `media_path: str | None` — local path to the downloaded audio or image file.
- `Memory | None` (optional):
  - `memory.catalog() -> list[Product]` — used to build the wholesaler domain vocabulary (`name_fr`, `name_en`, `aliases`, `unit`) to drastically improve STT accuracy on food/kitchen jargon.
  - `memory.customer_by_phone(phone) -> Customer | None` — used only as a **soft language hint** (`Customer.language`) for ambiguous short utterances, **never** to force a single language (mixed FR/EN must remain supported).

### 2.2 Internal Output Contract provided to C2 (`core/inputs/schemas.py`)
Define clean Pydantic models that map directly to what C2 needs to populate `ExtractionResult` (`language`, `transcript`, `source_message_ids`) and flag low-quality inputs:

```python
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

DetectedLanguage = Literal["fr", "en", "mixed"]


class NormalizedInput(BaseModel):
    message_id: str
    received_at: datetime
    source_type: Literal["audio", "text", "image"]
    raw_text: str
    cleaned_text: str
    language: DetectedLanguage
    # Examples include "passthrough", "groq", "gemini", and "faster-whisper".
    provider: str
    audio_duration_s: float | None = None
    confidence_hint: float | None = Field(default=None, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)


class BatchInputResult(BaseModel):
    items: list[NormalizedInput]
    combined_transcript: str  # chronologically ordered text ready for C2 and UI
    language: DetectedLanguage
    source_message_ids: list[str]
    warnings: list[str] = Field(default_factory=list)
```

### 2.3 Public API (`core/inputs/__init__.py`)
Expose two main functions for C2:
- `ingest_message(message: InboundMessage, memory: Memory | None = None) -> NormalizedInput`
- `ingest_messages(messages: list[InboundMessage], memory: Memory | None = None) -> BatchInputResult`

---

## 3. Target Module Structure

```text
core/inputs/
├── __init__.py          # Exports ingest_message, ingest_messages, NormalizedInput, BatchInputResult
├── PLAN.md              # This development plan
├── README.md            # Setup, env vars, CLI usage, and test commands
├── config.py            # Environment variable configuration & fallback order
├── schemas.py           # NormalizedInput, BatchInputResult, RawTranscription
├── vocabulary.py        # Builds domain glossary prompts from Memory.catalog() + wholesaler terms
├── audio_utils.py       # Audio format validation (.ogg/.opus/.m4a/.mp3/.wav/.webm), MIME detection, duration/size checks
├── cleanup.py           # Non-destructive text cleanup, Whisper hallucination filter, FR/EN/mixed detection
├── pipeline.py          # Main orchestration: routing by message.type, fallback chain, multi-message merging
├── cli.py               # Local CLI tool to test audio/image files quickly
├── providers/
│   ├── __init__.py
│   ├── base.py          # STTProvider & ImageProvider Protocols + typed errors
│   ├── groq_stt.py      # Primary fast STT: Groq free tier (whisper-large-v3)
│   ├── gemini_stt.py    # Secondary / code-switching STT: Google AI Studio free tier (native audio)
│   ├── local_stt.py     # Offline fallback: faster-whisper (Silero VAD enabled, lazy-loaded)
│   └── gemini_vision.py # Image / handwritten order list transcription (Phase 5)
└── tests/
    ├── test_cleanup.py
    ├── test_vocabulary.py
    ├── test_audio_utils.py
    ├── test_pipeline.py
    └── test_providers.py
```

---

## 4. Environment Variables (Document in `.env.example`)

Add the following variables with comments to `.env.example` (never put real keys in `.env.example`):

```env
# --- Core Inputs (C1: STT & Image OCR) ---
# Provider mode: "auto" (uses STT_FALLBACK_ORDER) or explicit "groq" | "gemini" | "local"
STT_PROVIDER=auto
STT_FALLBACK_ORDER=groq,gemini,local

# Groq free tier (https://console.groq.com)
GROQ_API_KEY=
GROQ_STT_MODEL=whisper-large-v3

# Google AI Studio free tier (https://aistudio.google.com) - used for multimodal STT & image OCR
GEMINI_API_KEY=
GEMINI_STT_MODEL=gemini-3.5-flash-lite
GEMINI_VISION_MODEL=gemini-3.5-flash-lite

# Local offline fallback (faster-whisper)
LOCAL_WHISPER_MODEL=small
LOCAL_WHISPER_DEVICE=auto
LOCAL_WHISPER_COMPUTE_TYPE=int8

# Image / handwriting provider
IMAGE_OCR_PROVIDER=gemini
```

---

## 5. Step-by-Step Development Roadmap

Implement strictly in this order. After **each step**, run `ruff check core/inputs`, `ruff format --check core/inputs`, and `pytest core/inputs/tests`.

### Step 0 — Branch & Dependency Audit
1. Confirm we are on a feature branch (e.g., `mohamed-amine/inputs-pipeline`), not `main`.
2. Check existing `pyproject.toml` / `requirements*.txt` to see what packages are already installed (`pydantic`, `httpx`, `groq`, `google-genai`, `faster-whisper`, `pytest`, `ruff`).
3. Do **not** make heavy packages (`faster-whisper`) crash imports if not yet installed: import optional provider SDKs lazily inside provider methods and raise `ProviderUnavailableError` cleanly if missing.

### Step 1 — Schemas, Config, Vocabulary Builder & Non-Destructive Cleanup
*Goal: Unblock C2 immediately with a working `ingest_messages()` for text and pre-transcribed messages.*

1. **`schemas.py`**: Implement `NormalizedInput`, `BatchInputResult`, and `RawTranscription`.
2. **`config.py`**: Load settings from environment variables with safe defaults (`STT_PROVIDER=auto`, `STT_FALLBACK_ORDER=groq,gemini,local`).
3. **`vocabulary.py`**:
   - Build a base food-wholesaler glossary covering units (`kg, g, piece, colis, cagette, carton, botte, douzaine, litre`), packaging terms, and common kitchen/preparation words (`cat. 1, calibré, vidé, écaillé, mesclun, beurre sec, grappe, cœur de bœuf, scaled, gutted, case, crate, bunch`).
   - Accept optional `products: list[Product]` (from `memory.catalog()`) and extract `name_fr`, `name_en`, and `aliases`.
   - Provide two formatters:
     - `build_whisper_prompt(products) -> str`: compact, deduplicated, strictly capped under **~800 characters (~200 tokens)** because Whisper truncates prompts beyond 224 tokens.
     - `build_gemini_glossary(products) -> str`: fuller structured list of product names and aliases for Gemini's system instruction.
4. **`cleanup.py`**:
   - **Non-destructive normalization:**
     - Strip leading/trailing whitespace, collapse repeated spaces/newlines, normalize Unicode (NFC), clean stray control chars.
     - **CRITICAL:** Never rewrite numbers, units, product names, negations, or self-corrections (e.g., keep `"mets-moi 5... non pardon 3 kilos"` intact so C2 extracts the final intent accurately).
   - **Whisper hallucination filter:**
     - Detect and strip/flag known silence hallucinations (e.g., `"Sous-titrage ST' 501"`, `"Sous-titres réalisés"`, `"Merci d'avoir regardé"`, `"Thank you for watching"`, `"Amara.org"`, repeated single-word loops like `"ok ok ok ok ok"`).
     - If text becomes empty after filtering, append `"possible_hallucination"` and `"empty_transcript"` to `warnings`.
   - **Language detection (`detect_language(text, provider_lang=None, customer_hint=None) -> Literal["fr", "en", "mixed"]`):**
     - Lightweight deterministic heuristic combining French/English stopword & vocabulary markers + optional provider language tag.
     - Must return `"mixed"` when meaningful markers of **both** French and English appear in the same message (e.g., `"Salut, mets-moi 3 cases of mesclun and 2 kg de tomates"`).
     - Fall back to `provider_lang` (if `fr` or `en`), then `customer_hint`, then `"fr"` for ultra-short ambiguous inputs (`"ok"`, `"3 kg"`).
5. **Minimal ingestion:** Export `ingest_message` and `ingest_messages` for text and supplied transcripts. Preserve source IDs, corrections and chronological order. Apply hallucination filtering only to results from STT providers.
6. **Unit tests:** `test_cleanup.py`, `test_vocabulary.py`, `test_pipeline.py`.

### Step 2 — Audio Utilities & Primary STT Provider (Groq `whisper-large-v3`)
*Goal: Fast (<1s) free-tier transcription for WhatsApp `.ogg` voice notes and uploads.*

1. **`audio_utils.py`**:
   - Supported extensions: `.ogg`, `.opus`, `.m4a`, `.mp3`, `.wav`, `.webm`, `.flac`, and `.aac` (Gemini/local).
   - Map extensions to accurate MIME types (`audio/ogg`, `audio/mp4`, `audio/mpeg`, `audio/wav`, `audio/webm`, etc.).
   - Validate file existence and non-zero byte size. Enforce Groq's 25 MB limit in its adapter. Raise clean typed exceptions or emit warnings if invalid/missing.
   - Extract audio duration when lightweight (e.g., via Python `wave` for `.wav` or provider response metadata).
2. **`providers/base.py`**:
   - Define `STTProvider` Protocol (`name: str`, `is_available() -> bool`, `transcribe(audio: AudioFile, prompt: str | None = None, customer_lang_hint: str | None = None) -> RawTranscription`).
   - Define `ImageProvider` Protocol (`name: str`, `is_available() -> bool`, `extract_text(image_path: Path, glossary: str | None = None) -> RawTranscription`).
   - Define exceptions: `ProviderError`, `ProviderUnavailableError`, `ProviderRateLimitError`.
3. **`providers/groq_stt.py`**:
   - Use Groq Audio Transcriptions endpoint (`whisper-large-v3` default; prefer `httpx` or official `groq` SDK with strict timeout e.g. 20s).
   - **Do NOT hard-force `language="fr"`** — leave auto-detection enabled so EN and mixed FR/EN work naturally.
   - Pass `prompt=build_whisper_prompt(...)` and `response_format="verbose_json"` to capture `duration`, `language`, and segment-level `no_speech_prob` / `avg_logprob`.
   - Compute a simple `confidence_hint` from segment stats (`no_speech_prob`, `avg_logprob`); attach `"low_audio_quality"` warning if `no_speech_prob` is high across segments.
   - Catch HTTP `429` as `ProviderRateLimitError` so the pipeline immediately falls back.
4. **Unit tests:** Mocked Groq responses (normal FR, EN, mixed, hallucination, 429 rate limit, missing key) in `test_providers.py` and `test_audio_utils.py`.

### Step 3 — Gemini Multimodal Audio STT & Orchestrator Fallback Chain
*Goal: Superior accuracy on noisy kitchen audio, short quote replies, and FR/EN code-switching + resilient failover.*

1. **`providers/gemini_stt.py`**:
   - Use Google AI Studio free tier (`google-genai` SDK or direct REST via `httpx`) with inline audio bytes + MIME type (`.ogg`, `.mp3`, `.wav`, `.m4a`, `.webm`).
   - Use a strict, concise transcription system instruction:
     - Transcribe verbatim in the exact language(s) spoken (preserve FR/EN code-switching, never translate).
     - Preserve numbers, units, and self-corrections faithfully.
     - Use the injected wholesaler glossary to spell product names accurately.
     - If the audio is silent or unintelligible, return an empty string (do not invent an order).
     - Return structured JSON with `transcript` and `language` (`"fr" | "en" | "mixed"`).
   - Handle `429` / quota errors as `ProviderRateLimitError`.
2. **`pipeline.py`**:
   - Implement `ingest_message(message: InboundMessage, memory: Memory | None = None) -> NormalizedInput`:
     - **Case `type == "text"`:** Use `message.text or ""`, run cleanup + language detection, `provider="passthrough"`.
     - **Case `type == "audio"`:**
       - If `message.text` already contains a transcript (even when the original media is retained): use `message.text`, run cleanup, `provider="passthrough"`.
       - Otherwise validate `media_path`, build domain prompt from `memory.catalog()` if available, and iterate through the configured provider chain (`groq -> gemini -> local` when `STT_PROVIDER=auto`).
       - Log provider failures cleanly and fall back to the next available provider.
       - If all providers fail or `media_path` is missing, do **not** crash `process()` with an unhandled exception: return empty `cleaned_text=""` with explicit warnings (`"stt_failed"`, `"missing_media_file"`, etc.) and `confidence_hint=0.0` so C2 can flag `low_confidence` / ask for clarification.
     - **Case `type == "image"`:** Route to image provider (implemented in Step 5; stubbed gracefully with `"image_provider_unavailable"` warning until Step 5). If `message.text` (caption) is also present, preserve and merge it cleanly with the extracted image text.
   - Implement `ingest_messages(messages: list[InboundMessage], memory: Memory | None = None) -> BatchInputResult`:
     - Sort messages chronologically by `received_at`.
     - Run `ingest_message` on each.
     - Build `combined_transcript`:
       - If 1 message: just `item.cleaned_text`.
       - If multiple messages: join non-empty `cleaned_text` items cleanly with `\n` (preserving chronological order so later corrections like `"ah rajoute 2 kg d'oignons"` follow the original order naturally).
     - Aggregate `language`:
       - If all non-empty items are `"fr"` → `"fr"`.
       - If all non-empty items are `"en"` → `"en"`.
       - If mix of `"fr"` and `"en"`, or any item is `"mixed"` → `"mixed"`.
     - Collect `source_message_ids = [m.id for m in sorted_messages]` and deduplicated `warnings`.
3. **Unit tests:** `test_pipeline.py` covering fallback order (Groq 429 → Gemini succeeds; both fail → local fallback; all fail → graceful warning), pre-transcribed audio, multi-message merging, mixed-language aggregation.

### Step 4 — Offline Local Fallback (`faster-whisper`)
*Goal: 100% offline safety net in case Wi-Fi drops or API quotas hit limits during demo.*

1. **`providers/local_stt.py`**:
   - Lazy-load `faster_whisper.WhisperModel` (cached as a singleton per `(model_size, device, compute_type)`) with a pre-cached model and tokenizer so local requests can run with the network off.
   - Enable **`vad_filter=True`** (Silero VAD) to cut kitchen background noise and prevent Whisper hallucinations on silence.
   - Pass `initial_prompt=build_whisper_prompt(...)` and leave `language=None` for automatic FR/EN detection.
   - Default to `model="small"`, `compute_type="int8"` (fast enough on CPU; user can set `LOCAL_WHISPER_MODEL=large-v3-turbo` via `.env` on GPU/Apple Silicon).
2. **Unit tests:** Mock `WhisperModel` in `test_providers.py` to verify VAD parameters, prompt passing, lazy loading, and graceful `ProviderUnavailableError` when `faster-whisper` is not installed.

### Step 5 — Photos & Handwritten Lists (`type == "image"`)
*Goal: Support customers who photograph handwritten kitchen order sheets, whiteboards, or invoices.*

1. **`providers/gemini_vision.py`**:
   - Validate image extensions (`.jpg`, `.jpeg`, `.png`, `.webp`, `.heic`) and MIME types.
   - Use Gemini free tier (`GEMINI_VISION_MODEL`) with a focused prompt:
     - Read all handwritten or printed order lines accurately (products, quantities, units, outlet names, delivery dates, notes).
     - Use the injected wholesaler glossary (`memory.catalog()`) to disambiguate messy handwriting.
     - Output clean line-by-line plain text (one item/note per line), preserving the original language (FR/EN/mixed), without inventing unreadable items (mark illegible words as `[illegible]` and emit `"illegible_handwriting"` warning).
2. **Caption handling in `pipeline.py`**:
   - WhatsApp photo messages often include a text caption (e.g., `"Pour le resto Bastille demain"` + photo of list). Combine `message.text` and the OCR output cleanly (`f"{caption}\n{ocr_text}"`).
3. **Unit tests:** Mocked Gemini Vision extraction with & without caption, missing image file, illegible warning.

### Step 6 — Local CLI, Documentation & Integration Verification
1. **`cli.py`**:
   - Provide a simple CLI: `python -m core.inputs.cli path/to/file.ogg [--provider auto|groq|gemini|local] [--type audio|image]`.
   - Prints JSON output of `NormalizedInput` (provider used, detected language, duration, warnings, raw vs cleaned text) for rapid live testing with team audio files from Google Drive.
2. **`README.md`**:
   - Document required env vars, how to install dependencies, how to run `pytest core/inputs/tests`, how to run the CLI on a sample voice note, and how C2 imports `ingest_messages`.
3. **Verification checklist before opening PR:**
   - `ruff check core/inputs` passes with 0 errors.
   - `ruff format --check core/inputs` passes.
   - `pytest core/inputs/tests` passes 100% offline (no network calls in unit tests).
   - No files modified outside `core/inputs/` (and `.env.example` / `docs/status/mohamed-amine.md`).
   - Update `docs/status/mohamed-amine.md` (under 15 lines) with progress and the exact import signature for C2 (`Amine Khalil`).

---

## 6. Critical Edge Cases to Handle & Test

| Edge Case | Expected Behavior in `core/inputs/` |
| :--- | :--- |
| Short quote confirmation (`"oui"`, `"ok"`, `"annule"`) | Never dropped or mistranslated; language falls back cleanly to customer hint / `"fr"`; fast turnaround. |
| Mixed FR/EN (`"3 cases of mesclun et 2 kg sea bass"`) | Transcribed verbatim without translating either half; `language == "mixed"`. |
| Self-correction (`"5 kilos... non pardon 3 kilos"`) | Preserved verbatim in `cleaned_text` so C2 resolves the final quantity. |
| Silent / noisy kitchen audio | Whisper hallucinations stripped; `warnings` includes `"possible_hallucination"` or `"empty_transcript"`; `confidence_hint` lowered. |
| Pre-transcribed `InboundMessage` (`type="audio"`, `text="..."`, `media_path=None`) | Skips STT API call, runs cleanup + language detection, returns `provider="passthrough"`. |
| Multi-message order (voice note + follow-up text + photo with caption) | Sorted by `received_at`, combined cleanly into `combined_transcript`, all IDs preserved in `source_message_ids`. |
| API rate limit (`429`) or missing API key | Automatic failover to next provider in `STT_FALLBACK_ORDER`; if all fail, returns safe empty result with warning (never crashes `process()`). |
| Unsupported / missing media file | Returns safe empty `NormalizedInput` with `"missing_media_file"` or `"unsupported_media_format"` warning. |

---

## 7. Instructions for the Coding Assistant

- Work **one step at a time** (Steps 0 → 6). After finishing each step, summarize changed files and test results briefly.
- Keep dependencies minimal and pure-Python where possible (prefer `httpx` or lightweight official SDKs; guard optional imports cleanly).
- Do not modify `contracts/models.py`. If you spot a gap in the contract, stop and report it to Mohamed Amine so he can coordinate a dedicated contract PR with the team.
- Never commit audio files or `.env`. Ask Mohamed Amine before running `git commit` or `git push`.