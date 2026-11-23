from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from contracts.models import InboundMessage
from core.inputs import ingest_message, ingest_messages, pipeline
from core.inputs.audio_utils import AudioFile
from core.inputs.config import InputSettings
from core.inputs.providers.base import ProviderError, ProviderRateLimitError
from core.inputs.schemas import RawTranscription


@pytest.mark.parametrize("text", ["oui", "ok", "annule", "ok ok ok ok ok"])
def test_text_replies_are_not_filtered(
    message: Callable[..., InboundMessage], text: str
) -> None:
    item = ingest_message(message(text=text))
    assert item.cleaned_text == text
    assert item.provider == "passthrough"
    assert item.warnings == []


@pytest.mark.parametrize("path", [None, "/unused/existing.ogg"])
def test_pretranscribed_audio_is_preserved(
    message: Callable[..., InboundMessage], path: str | None
) -> None:
    transcript = " 5 kg… non pardon 3 kg de saumon  "
    item = ingest_message(message(type="audio", text=transcript, media_path=path))
    assert item.raw_text == transcript
    assert item.cleaned_text == transcript.strip()
    assert item.provider == "passthrough"
    assert item.source_type == "audio"


def test_batch_order_attribution_language_and_warning_deduplication(
    message: Callable[..., InboundMessage],
) -> None:
    messages = [
        message(
            id="m3", received_at=datetime(2026, 11, 23, 10, tzinfo=UTC), text="and cod"
        ),
        message(id="m1", received_at=datetime(2026, 11, 23, 8), text="5 kg de saumon"),
        message(id="m2", text="non pardon 3 kg"),
        message(id="m4", text=""),
        message(id="m5", text=" "),
    ]
    result = ingest_messages(messages)
    assert result.source_message_ids == ["m1", "m2", "m4", "m5", "m3"]
    assert result.combined_transcript == "5 kg de saumon\nnon pardon 3 kg\nand cod"
    assert result.language == "mixed"
    assert result.warnings == ["empty_transcript"]


def test_empty_batch() -> None:
    result = ingest_messages([])
    assert not result.items
    assert result.combined_transcript == ""
    assert result.language == "fr"


class FakeStt:
    def __init__(self, name: str, outcome: RawTranscription | ProviderError) -> None:
        self.name = name
        self.outcome = outcome

    def is_available(self) -> bool:
        return True

    def transcribe(
        self,
        audio: AudioFile,
        prompt: str | None = None,
        customer_lang_hint: str | None = None,
    ) -> RawTranscription:
        if isinstance(self.outcome, ProviderError):
            raise self.outcome
        return self.outcome


def test_groq_rate_limit_falls_through_to_gemini(
    message: Callable[..., InboundMessage],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "voice.ogg"
    path.write_bytes(b"fixture")
    calls = []

    def provider(name: str, settings: InputSettings) -> FakeStt:
        calls.append(name)
        if name == "groq":
            return FakeStt(name, ProviderRateLimitError("quota"))
        return FakeStt(
            name, RawTranscription(text="Salut, 3 kg of salmon", language="fr")
        )

    monkeypatch.setattr(pipeline, "_stt_provider", provider)
    result = ingest_message(message(type="audio", media_path=str(path)))
    assert calls == ["groq", "gemini"]
    assert result.provider == "gemini"
    assert result.language == "mixed"
    assert result.cleaned_text == "Salut, 3 kg of salmon"
    assert result.warnings == []


def test_silence_is_filtered_and_original_transcript_can_be_inspected(
    message: Callable[..., InboundMessage],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "voice.ogg"
    path.write_bytes(b"fixture")
    monkeypatch.setenv("STT_PROVIDER", "groq")
    monkeypatch.setattr(
        pipeline,
        "_stt_provider",
        lambda name, settings: FakeStt(name, RawTranscription(text="Amara.org")),
    )
    result = ingest_message(message(type="audio", media_path=str(path)))
    assert result.raw_text == "Amara.org"
    assert not result.cleaned_text
    assert result.confidence_hint == 0.0
    assert set(result.warnings) == {
        "possible_hallucination",
        "empty_transcript",
        "stt_failed",
    }


def test_unavailable_or_missing_media_stays_out_of_extraction(
    message: Callable[..., InboundMessage],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline.LocalSTT, "is_available", lambda _: False)
    path = tmp_path / "voice.ogg"
    result = ingest_message(message(type="audio", media_path=str(path)))
    assert set(result.warnings) == {
        "missing_media_file",
        "empty_transcript",
        "stt_failed",
    }

    path.write_bytes(b"fixture")
    result = ingest_message(message(type="audio", media_path=str(path)))
    assert set(result.warnings) == {
        "provider_unavailable",
        "empty_transcript",
        "stt_failed",
    }
    assert result.provider == "unavailable"


def test_local_fallback_after_both_cloud_providers_fail(
    message: Callable[..., InboundMessage],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "voice.ogg"
    path.write_bytes(b"fixture")
    calls = []

    def provider(name: str, settings: InputSettings) -> FakeStt:
        calls.append(name)
        if name == "local":
            return FakeStt("faster-whisper", RawTranscription(text="3 kg de saumon"))
        return FakeStt(name, ProviderError("unavailable"))

    monkeypatch.setattr(pipeline, "_stt_provider", provider)
    result = ingest_message(message(type="audio", media_path=str(path)))
    assert calls == ["groq", "gemini", "local"]
    assert result.provider == "faster-whisper"
    assert result.cleaned_text == "3 kg de saumon"


class FakeOcr:
    name = "gemini-vision"

    def __init__(self, text: str) -> None:
        self.text = text

    def is_available(self) -> bool:
        return True

    def extract_text(
        self, image_path: Path, glossary: str | None = None
    ) -> RawTranscription:
        assert glossary and "mesclun" in glossary
        return RawTranscription(text=self.text)


@pytest.mark.parametrize("caption", ["Pour Bastille", None])
def test_ocr_preserves_caption_and_original_order_lines(
    message: Callable[..., InboundMessage],
    monkeypatch: pytest.MonkeyPatch,
    caption: str | None,
) -> None:
    ocr = FakeOcr("3 kg de saumon\n2 cagettes de tomates")
    monkeypatch.setattr(pipeline, "_image_provider", lambda settings: ocr)
    result = ingest_message(message(type="image", text=caption, media_path="order.jpg"))
    assert result.cleaned_text == "\n".join(
        part for part in (caption, ocr.text) if part
    )
    assert result.provider == "gemini-vision"
    assert result.warnings == []


def test_image_failures_keep_caption_and_flag_incomplete_order(
    message: Callable[..., InboundMessage],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caption = "Pour Bastille demain"
    missing = ingest_message(message(type="image", text=caption))
    assert missing.cleaned_text == caption
    assert missing.provider == "passthrough"
    assert missing.confidence_hint == 0.0
    assert set(missing.warnings) == {"missing_media_file", "image_ocr_failed"}

    monkeypatch.setenv("GEMINI_API_KEY", "fixture-key")
    path = tmp_path / "missing.png"
    missing = ingest_message(message(type="image", media_path=str(path)))
    assert not missing.cleaned_text
    assert set(missing.warnings) == {
        "missing_media_file",
        "image_ocr_failed",
        "empty_transcript",
    }

    monkeypatch.setattr(pipeline, "_image_provider", lambda settings: FakeOcr(""))
    empty = ingest_message(message(type="image", text=caption, media_path="order.png"))
    assert empty.cleaned_text == caption
    assert set(empty.warnings) == {"empty_image_transcript", "image_ocr_failed"}
