import base64
import json
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from core.inputs.audio_utils import AudioFile, validate_audio
from core.inputs.providers.base import (
    ProviderError,
    ProviderMediaError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from core.inputs.providers.groq_stt import GROQ_MAX_AUDIO_BYTES, GroqSTT


@pytest.fixture
def audio(tmp_path: Path) -> AudioFile:
    path = tmp_path / "note.opus"
    path.write_bytes(b"fake ogg bytes")
    return validate_audio(path)


@pytest.fixture
def mock_http(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[Callable[[httpx.Request], httpx.Response]], None]:
    def setup(handler: Callable[[httpx.Request], httpx.Response]) -> None:
        def post(url: str, **kwargs: Any) -> httpx.Response:
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                return client.post(url, **kwargs)

        monkeypatch.setattr(httpx, "post", post)

    return setup


@pytest.mark.parametrize(
    ("transcript", "language"),
    [
        ("5 kg de saumon", "french"),
        ("5 kg of salmon", "english"),
        ("Salut, 5 kg of salmon", "french"),
    ],
)
def test_groq_upload_and_verbose_response(
    audio: AudioFile,
    mock_http: Callable[[Callable[[httpx.Request], httpx.Response]], None],
    transcript: str,
    language: str,
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/openai/v1/audio/transcriptions"
        assert request.headers["Authorization"] == "Bearer fixture-key"
        assert b'filename="note.ogg"' in request.content
        assert b"Content-Type: audio/ogg" in request.content
        assert b"whisper-large-v3" in request.content
        assert b"verbose_json" in request.content
        assert b"mesclun" in request.content
        assert b'name="language"' not in request.content
        return httpx.Response(
            200,
            json={
                "text": transcript,
                "language": language,
                "duration": 1.75,
                "segments": [{"avg_logprob": -0.1, "no_speech_prob": 0.02}],
            },
        )

    mock_http(respond)
    result = GroqSTT("fixture-key", "whisper-large-v3").transcribe(
        audio, "mesclun", customer_lang_hint="fr"
    )
    assert result.text == transcript
    assert result.language == language
    assert result.audio_duration_s == 1.75
    assert result.confidence_hint == pytest.approx(0.887)
    assert result.warnings == []


def test_groq_silence_quality_hint(
    audio: AudioFile,
    mock_http: Callable[[Callable[[httpx.Request], httpx.Response]], None],
) -> None:
    mock_http(
        lambda _: httpx.Response(
            200,
            json={
                "text": "Amara.org",
                "segments": [{"avg_logprob": -0.8, "no_speech_prob": 0.9}],
            },
        )
    )
    result = GroqSTT("fixture-key", "whisper-large-v3").transcribe(audio)
    assert result.text == "Amara.org"
    assert result.warnings == ["low_audio_quality"]
    assert result.confidence_hint == pytest.approx(0.045)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (429, ProviderRateLimitError),
        (403, ProviderUnavailableError),
        (503, ProviderError),
    ],
)
def test_groq_http_errors_are_classified(
    audio: AudioFile,
    mock_http: Callable[[Callable[[httpx.Request], httpx.Response]], None],
    status: int,
    error: type[ProviderError],
) -> None:
    mock_http(lambda _: httpx.Response(status, text="provider response details"))
    with pytest.raises(error) as failure:
        GroqSTT("fixture-key", "whisper-large-v3").transcribe(audio)
    assert "provider response details" not in str(failure.value)


def test_groq_availability_and_free_tier_size_limit(audio: AudioFile) -> None:
    with pytest.raises(ProviderUnavailableError, match="GROQ_API_KEY"):
        GroqSTT("", "whisper-large-v3").transcribe(audio)
    with pytest.raises(ProviderMediaError, match="25 MB"):
        GroqSTT("fixture-key", "whisper-large-v3").transcribe(
            replace(audio, size_bytes=GROQ_MAX_AUDIO_BYTES + 1)
        )


def test_gemini_audio_upload_and_mixed_transcript(
    audio: AudioFile,
    mock_http: Callable[[Callable[[httpx.Request], httpx.Response]], None],
) -> None:
    from core.inputs.providers.gemini_stt import GeminiSTT

    def respond(request: httpx.Request) -> httpx.Response:
        assert (
            request.url.path == "/v1beta/models/gemini-3.5-flash-lite:generateContent"
        )
        assert request.headers["x-goog-api-key"] == "fixture-key"
        payload = json.loads(request.content)
        media = payload["contents"][0]["parts"][0]["inlineData"]
        assert media["mimeType"] == "audio/ogg"
        assert base64.b64decode(media["data"]) == b"fake ogg bytes"
        assert payload["generationConfig"]["responseMimeType"] == "application/json"
        system_text = payload["systemInstruction"]["parts"][0]["text"]
        assert "self-corrections" in system_text and "mesclun" in system_text
        return gemini_response(
            {"transcript": "Oui, 3 kg of salmon", "language": "mixed"}
        )

    mock_http(respond)
    result = GeminiSTT("fixture-key", "gemini-3.5-flash-lite").transcribe(
        audio, "mesclun", customer_lang_hint="fr"
    )
    assert result.text == "Oui, 3 kg of salmon"
    assert result.language == "mixed"


def gemini_response(answer: dict[str, object]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"text": "internal thought", "thought": True},
                            {"text": json.dumps(answer)},
                        ]
                    },
                }
            ],
        },
    )


def test_gemini_rate_limit_and_invalid_answer(
    audio: AudioFile,
    mock_http: Callable[[Callable[[httpx.Request], httpx.Response]], None],
) -> None:
    from core.inputs.providers.gemini_stt import GeminiSTT

    provider = GeminiSTT("fixture-key", "gemini-3.5-flash-lite")
    mock_http(lambda _: httpx.Response(429, text="quota"))
    with pytest.raises(ProviderRateLimitError):
        provider.transcribe(audio)
    mock_http(
        lambda _: gemini_response({"transcript": "fixture", "language": "spanish"})
    )
    with pytest.raises(ProviderError, match="invalid transcription"):
        provider.transcribe(audio)


def test_gemini_rejects_oversize_before_upload(audio: AudioFile) -> None:
    from core.inputs.providers.gemini_stt import GeminiSTT

    with pytest.raises(ProviderMediaError, match="inline limit"):
        GeminiSTT("fixture-key", "gemini-3.5-flash-lite").transcribe(
            replace(audio, size_bytes=15_000_001)
        )


def test_local_whisper_loads_once_and_runs_vad_without_downloading(
    audio: AudioFile, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.inputs.providers import local_stt

    calls = []
    (tmp_path / "tokenizer.json").touch()

    class WhisperModel:
        def __init__(self, model: str, **kwargs: Any) -> None:
            calls.append(model)
            assert kwargs == {
                "device": "cpu",
                "compute_type": "int8",
                "local_files_only": True,
            }

        def transcribe(
            self, path: str, **kwargs: Any
        ) -> tuple[object, SimpleNamespace]:
            assert path == str(audio.path)
            assert kwargs == {
                "language": None,
                "initial_prompt": "mesclun",
                "vad_filter": True,
                "multilingual": True,
            }
            segments = iter(
                [
                    SimpleNamespace(
                        text="Salut, 3 kg of salmon",
                        avg_logprob=-0.05,
                        no_speech_prob=0.03,
                    ),
                ]
            )
            return segments, SimpleNamespace(language="fr", duration=1.2)

    monkeypatch.setitem(
        sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=WhisperModel)
    )
    local_stt._load_model.cache_clear()
    try:
        first = local_stt.LocalSTT(str(tmp_path), "cpu", "int8").transcribe(
            audio, "mesclun"
        )
        second = local_stt.LocalSTT(str(tmp_path), "cpu", "int8").transcribe(
            audio, "mesclun"
        )
        assert calls == [str(tmp_path)]
        assert first == second
        assert first.text == "Salut, 3 kg of salmon"
        assert first.audio_duration_s == 1.2
        assert first.confidence_hint == pytest.approx(0.923)
    finally:
        local_stt._load_model.cache_clear()


def test_missing_local_whisper_is_an_optional_dependency(
    audio: AudioFile, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.inputs.providers import local_stt

    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    local_stt._load_model.cache_clear()
    provider = local_stt.LocalSTT("small", "cpu", "int8")
    assert not provider.is_available()
    with pytest.raises(ProviderUnavailableError, match="faster-whisper"):
        provider.transcribe(audio)


def test_gemini_handwriting_keeps_lines_and_marks_uncertainty(
    mock_http: Callable[[Callable[[httpx.Request], httpx.Response]], None],
    tmp_path: Path,
) -> None:
    from core.inputs.providers.gemini_vision import GeminiVision

    path = tmp_path / "order.heic"
    path.write_bytes(b"fixture")
    transcript = "3 kg de saumon\n[illegible] kg de moules"

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        media = payload["contents"][0]["parts"][0]["inlineData"]
        assert media["mimeType"] == "image/heic"
        assert "Salmon" in payload["systemInstruction"]["parts"][0]["text"]
        return gemini_response({"transcript": transcript, "language": "fr"})

    mock_http(respond)
    raw = GeminiVision("fixture-key", "gemini-3.5-flash-lite").extract_text(
        path, "Salmon"
    )
    assert raw.text == transcript
    assert raw.language == "fr"
    assert raw.warnings == ["illegible_handwriting"]
    assert raw.confidence_hint == 0.5
