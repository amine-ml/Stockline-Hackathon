"""Groq Whisper speech-to-text, using the free-tier file limit."""

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..audio_utils import AudioFile
from ..schemas import RawTranscription
from .base import ProviderError, ProviderMediaError, ProviderUnavailableError
from .http import HTTP_TIMEOUT_SECONDS, response_json
from .whisper_quality import whisper_quality

GROQ_MAX_AUDIO_BYTES = 25_000_000
_GROQ_TRANSCRIPTIONS_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class _Segment(BaseModel):
    avg_logprob: float | None = Field(default=None, allow_inf_nan=False)
    no_speech_prob: float | None = Field(default=None, ge=0.0, le=1.0)


class _VerboseResponse(BaseModel):
    text: str
    language: str | None = None
    duration: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    segments: list[_Segment] | None = None


class GroqSTT:
    name = "groq"

    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def is_available(self) -> bool:
        return bool(self._api_key)

    def transcribe(
        self,
        audio: AudioFile,
        prompt: str | None = None,
        customer_lang_hint: str | None = None,
    ) -> RawTranscription:
        if not self.is_available():
            raise ProviderUnavailableError("GROQ_API_KEY is missing")
        if audio.size_bytes > GROQ_MAX_AUDIO_BYTES:
            raise ProviderMediaError(
                "media_too_large", "Audio exceeds Groq's free-tier 25 MB limit"
            )
        if audio.mime_type == "audio/aac":
            raise ProviderMediaError(
                "unsupported_media_format", "Groq does not accept raw AAC"
            )

        # WhatsApp uses Ogg containers for Opus voice notes.
        filename = audio.path.name
        if audio.path.suffix.lower() == ".opus":
            filename = audio.path.with_suffix(".ogg").name
        data = {"model": self._model, "response_format": "verbose_json"}
        if prompt:
            data["prompt"] = prompt

        try:
            with audio.path.open("rb") as source:
                response = httpx.post(
                    _GROQ_TRANSCRIPTIONS_URL,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    data=data,
                    files={"file": (filename, source, audio.mime_type)},
                    timeout=HTTP_TIMEOUT_SECONDS,
                )
        except (httpx.RequestError, OSError) as exc:
            raise ProviderError(
                "Groq transcription request could not complete"
            ) from exc

        try:
            result = _VerboseResponse.model_validate(response_json(response, "Groq"))
        except ValidationError as exc:
            raise ProviderError("Groq returned invalid transcription data") from exc
        confidence, warnings = whisper_quality(result.segments or [])
        return RawTranscription(
            text=result.text,
            language=result.language,
            audio_duration_s=result.duration
            if result.duration is not None
            else audio.duration_s,
            confidence_hint=confidence,
            warnings=warnings,
        )
