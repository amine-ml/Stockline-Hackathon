"""Normalize individual customer messages and chronological batches."""

import logging
from datetime import UTC, datetime
from pathlib import Path

from contracts.models import InboundMessage, Memory

from .audio_utils import MediaError, validate_audio
from .cleanup import clean_text, detect_language, filter_stt_hallucinations
from .config import (
    InputConfigurationError,
    InputSettings,
    SttProviderName,
    load_settings,
)
from .providers.base import (
    ImageProvider,
    ProviderError,
    ProviderUnavailableError,
    STTProvider,
)
from .providers.gemini_stt import GeminiSTT
from .providers.gemini_vision import GeminiVision
from .providers.groq_stt import GroqSTT
from .providers.local_stt import LocalSTT
from .schemas import (
    BatchInputResult,
    DetectedLanguage,
    NormalizedInput,
    RawTranscription,
)
from .vocabulary import build_gemini_glossary, build_whisper_prompt

_LOGGER = logging.getLogger(__name__)


def _normalize(
    message: InboundMessage,
    raw: RawTranscription,
    provider: str,
    customer_hint: str | None,
    *,
    from_stt: bool = False,
) -> NormalizedInput:
    cleaned = clean_text(raw.text)
    warnings = list(raw.warnings)
    confidence = raw.confidence_hint
    if from_stt:
        cleaned, artifacts = filter_stt_hallucinations(cleaned)
        warnings.extend(artifacts)
        if artifacts:
            confidence = min(confidence, 0.5) if confidence is not None else 0.5
    if not cleaned:
        warnings.append("empty_transcript")

    return NormalizedInput(
        message_id=message.id,
        received_at=message.received_at,
        source_type=message.type,
        raw_text=raw.text,
        cleaned_text=cleaned,
        language=detect_language(cleaned, raw.language, customer_hint),
        provider=provider,
        audio_duration_s=raw.audio_duration_s,
        confidence_hint=confidence if cleaned else 0.0,
        warnings=list(dict.fromkeys(warnings)),
    )


def ingest_message(
    message: InboundMessage, memory: Memory | None = None
) -> NormalizedInput:
    """Prepare a message for extraction while retaining its source metadata."""
    customer = memory.customer_by_phone(message.sender_phone) if memory else None
    customer_hint = customer.language if customer else None
    if message.type == "text" or (
        message.type == "audio" and (message.text or "").strip()
    ):
        return _normalize(
            message,
            RawTranscription(text=message.text or ""),
            "passthrough",
            customer_hint,
        )
    if message.type == "image":
        return _ingest_image(message, memory, customer_hint)

    return _ingest_audio(message, memory, customer_hint)


def _stt_provider(name: SttProviderName, settings: InputSettings) -> STTProvider:
    if name == "groq":
        return GroqSTT(settings.groq_api_key, settings.groq_stt_model)
    if name == "gemini":
        return GeminiSTT(settings.gemini_api_key, settings.gemini_stt_model)
    return LocalSTT(
        settings.local_whisper_model,
        settings.local_whisper_device,
        settings.local_whisper_compute_type,
    )


def _failed_audio(
    message: InboundMessage,
    customer_hint: str | None,
    warnings: list[str],
    duration: float | None = None,
) -> NormalizedInput:
    raw = RawTranscription(
        text="", warnings=[*warnings, "stt_failed"], audio_duration_s=duration
    )
    return _normalize(message, raw, "unavailable", customer_hint)


def _ingest_audio(
    message: InboundMessage,
    memory: Memory | None,
    customer_hint: str | None,
) -> NormalizedInput:
    if not message.media_path:
        return _failed_audio(message, customer_hint, ["missing_media_file"])
    try:
        audio = validate_audio(Path(message.media_path))
    except MediaError as exc:
        return _failed_audio(message, customer_hint, [exc.warning])
    try:
        settings = load_settings()
    except InputConfigurationError as exc:
        _LOGGER.warning("Invalid STT settings: %s", exc)
        return _failed_audio(
            message, customer_hint, ["invalid_stt_config"], audio.duration_s
        )

    products = memory.catalog() if memory else None
    warnings = []
    empty_result = None
    for name in settings.stt_providers:
        provider = _stt_provider(name, settings)
        if not provider.is_available():
            _LOGGER.info("STT %s is unavailable", name)
            warnings.append("provider_unavailable")
            continue
        prompt = (
            build_gemini_glossary(products)
            if name == "gemini"
            else build_whisper_prompt(products)
        )
        try:
            raw = provider.transcribe(audio, prompt, customer_hint)
        except ProviderError as exc:
            _LOGGER.info("STT %s: %s", name, exc)
            warnings.append(exc.warning)
            continue
        item = _normalize(message, raw, provider.name, customer_hint, from_stt=True)
        if item.cleaned_text:
            return item
        _LOGGER.info("STT %s returned no usable text", name)
        warnings.extend(item.warnings)
        if item.raw_text or empty_result is None:
            empty_result = item

    if empty_result is not None:
        empty_result.warnings = list(dict.fromkeys([*warnings, "stt_failed"]))
        return empty_result
    return _failed_audio(message, customer_hint, warnings, audio.duration_s)


def _image_provider(settings: InputSettings) -> ImageProvider:
    if settings.image_ocr_provider != "gemini":
        raise InputConfigurationError("IMAGE_OCR_PROVIDER must be gemini")
    return GeminiVision(settings.gemini_api_key, settings.gemini_vision_model)


def _ingest_image(
    message: InboundMessage,
    memory: Memory | None,
    customer_hint: str | None,
) -> NormalizedInput:
    caption = message.text or ""
    provider_name = "passthrough" if clean_text(caption) else "unavailable"
    try:
        if not message.media_path:
            raise MediaError("missing_media_file")
        provider = _image_provider(load_settings())
        glossary = build_gemini_glossary(memory.catalog() if memory else None)
        raw = provider.extract_text(Path(message.media_path), glossary)
        if clean_text(raw.text):
            raw.text = "\n".join(part for part in (caption, raw.text) if part)
            return _normalize(message, raw, provider.name, customer_hint)
        warning = "empty_image_transcript"
    except InputConfigurationError as exc:
        _LOGGER.warning("Invalid OCR settings: %s", exc)
        warning = "invalid_ocr_config"
    except ProviderUnavailableError as exc:
        _LOGGER.info("Image OCR is unavailable: %s", exc)
        warning = "image_provider_unavailable"
    except (MediaError, ProviderError) as exc:
        _LOGGER.info("Image OCR failed: %s", exc)
        warning = exc.warning

    raw = RawTranscription(
        text=caption, warnings=[warning, "image_ocr_failed"], confidence_hint=0.0
    )
    return _normalize(message, raw, provider_name, customer_hint)


def _sort_time(message: InboundMessage) -> datetime:
    received_at = message.received_at
    if received_at.utcoffset() is None:
        return received_at.replace(tzinfo=UTC)
    return received_at


def ingest_messages(
    messages: list[InboundMessage], memory: Memory | None = None
) -> BatchInputResult:
    """Preserve message attribution and the order in which corrections arrived."""
    items = [
        ingest_message(message, memory) for message in sorted(messages, key=_sort_time)
    ]
    nonempty = [item for item in items if item.cleaned_text]
    languages = {item.language for item in nonempty}
    language: DetectedLanguage = "fr"
    if "mixed" in languages or len(languages) > 1:
        language = "mixed"
    elif languages == {"en"}:
        language = "en"

    return BatchInputResult(
        items=items,
        combined_transcript="\n".join(item.cleaned_text for item in nonempty),
        language=language,
        source_message_ids=[item.message_id for item in items],
        warnings=list(
            dict.fromkeys(warning for item in items for warning in item.warnings)
        ),
    )
