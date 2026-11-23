# C1 input ingestion

C1 prepares WhatsApp text, audio and photos for order extraction. It keeps the source
message IDs, original transcription, normalized text, language and quality warnings.
French, English and mixed orders retain their wording, including quantities, negations and
corrections.

## Set up

Run these commands from the repository root with Python 3.11 or later.

```bash
python -m pip install -r core/inputs/requirements.txt
cp .env.example .env
```

Use free-tier `GROQ_API_KEY` and `GEMINI_API_KEY` values in `.env` for cloud
transcription. Text and supplied transcripts work with no credentials. Environment
variables override values in the root `.env`.

| Setting | Default and behavior |
| --- | --- |
| `STT_PROVIDER` | `auto`. Choose `groq`, `gemini` or `local` to pin a provider. |
| `STT_FALLBACK_ORDER` | `groq,gemini,local`. In auto mode, try the next provider after an error or an empty transcript. |
| `GROQ_STT_MODEL` | `whisper-large-v3`. Groq accepts audio up to 25 MB on the free tier. |
| `GEMINI_STT_MODEL`, `GEMINI_VISION_MODEL` | `gemini-3.5-flash-lite`. Gemini receives inline media in a request capped at 20 MB including encoding and glossary. |
| `LOCAL_WHISPER_MODEL` | `small`. Use a cached model name or a complete model directory. `WHISPER_MODEL` is accepted when this setting is unset. |
| `LOCAL_WHISPER_DEVICE`, `LOCAL_WHISPER_COMPUTE_TYPE` | `auto` and `int8`. Use `cpu` to pin the CPU during the demo. |
| `IMAGE_OCR_PROVIDER` | `gemini`. Photos use the Gemini key. |

Cache the local model once while connected. Install the optional local requirements first.

```bash
python -m pip install -r core/inputs/requirements-local.txt
python -c "from faster_whisper.utils import download_model; download_model('small')"
```

The runtime loads local weights and the tokenizer from disk on the first local request.
Use `STT_PROVIDER=local` for audio processing on the demo machine without network access.

## Try a file

```bash
python -m core.inputs.cli /path/to/voice.ogg --provider auto --verbose
python -m core.inputs.cli /path/to/order.jpg --type image
```

The CLI writes one JSON object with the provider, language, duration when available,
raw and cleaned text, confidence hint and warnings. Exit status is 1 when the cleaned
text is empty. Audio files may be OGG/Opus, M4A, MP3, WAV, WebM, FLAC or AAC. Raw
AAC uses Gemini or local Whisper. Photo formats include JPG, PNG, WebP and HEIC/HEIF.

## Use from C2

Import `ingest_message(message, memory=None)` or `ingest_messages(messages, memory=None)`
from `core.inputs`. The optional `Memory` supplies catalog spellings and the customer's
usual language. A batch keeps timestamps and IDs for all input messages, including failures.
Timestamps without an offset are interpreted as UTC for sorting.

```python
from core.inputs import ingest_messages

batch = ingest_messages(messages, memory)
by_id = {item.message_id: item for item in batch.items}
prepared = [
    message.model_copy(update={"text": by_id[message.id].cleaned_text})
    for message in messages
]
input_confidence = min(
    (item.confidence_hint for item in batch.items if item.confidence_hint is not None),
    default=1.0,
)
```

C2 can pass `prepared` and `input_confidence` to the existing `process()` and use
`batch.combined_transcript`, `batch.language` and `batch.source_message_ids` for the
result. A missing confidence hint means the provider supplied no score. Check
`batch.warnings` and each item's confidence before acting on an automatic quote or a
confirmation. For empty, low-confidence or incomplete media, use the review or
clarification path. The C2 line confidence parameter does not cover quote confirmation.
P1 should run ingestion on media that it has downloaded and stored.

## Tests

```bash
python -m pip install pytest ruff
ruff check core/inputs
ruff format --check core/inputs
pytest core/inputs/tests
```

The tests use simulated cloud responses and temporary media files. For a live demo
check, run the CLI on a team sample and verify the numbers, units and corrections.
