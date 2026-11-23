"""Send bounded inline media to Gemini and read a structured response."""

import base64
import json
from pathlib import Path
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..schemas import DetectedLanguage
from .base import ProviderError, ProviderMediaError, ProviderUnavailableError
from .http import HTTP_TIMEOUT_SECONDS, response_json

# Bound the complete inline request, including base64 and the glossary.
MAX_INLINE_REQUEST_BYTES = 20_000_000
_MAX_RAW_BYTES = MAX_INLINE_REQUEST_BYTES * 3 // 4
_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "OBJECT",
    "properties": {
        "transcript": {"type": "STRING"},
        "language": {"type": "STRING", "enum": ["fr", "en", "mixed"]},
    },
    "required": ["transcript"],
}


class GeminiTranscript(BaseModel):
    transcript: str
    language: DetectedLanguage | None = None


class _Part(BaseModel):
    text: str = ""
    thought: bool = False


class _Content(BaseModel):
    parts: list[_Part] = Field(default_factory=list)


class _Candidate(BaseModel):
    finish_reason: str | None = Field(default=None, alias="finishReason")
    content: _Content | None = None


class _Response(BaseModel):
    candidates: list[_Candidate] = Field(default_factory=list)


class GeminiMediaClient:
    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model.removeprefix("models/")

    def is_available(self) -> bool:
        return bool(self._api_key)

    def transcribe(
        self,
        path: Path,
        *,
        size_bytes: int,
        mime_type: str,
        instruction: str,
    ) -> GeminiTranscript:
        if not self.is_available():
            raise ProviderUnavailableError("GEMINI_API_KEY is missing")
        if size_bytes > _MAX_RAW_BYTES:
            raise ProviderMediaError(
                "media_too_large", "Media exceeds Gemini inline limit"
            )
        try:
            with path.open("rb") as media:
                data = media.read(_MAX_RAW_BYTES + 1)
        except OSError as exc:
            raise ProviderError("Gemini could not read the media file") from exc
        if len(data) > _MAX_RAW_BYTES:
            raise ProviderMediaError(
                "media_too_large", "Media exceeds Gemini inline limit"
            )
        if not data:
            raise ProviderMediaError(
                "empty_media_file", "Gemini needs a nonempty media file"
            )

        payload = {
            "systemInstruction": {"parts": [{"text": instruction}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": mime_type,
                                "data": base64.b64encode(data).decode("ascii"),
                            }
                        }
                    ],
                },
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": _RESPONSE_SCHEMA,
            },
        }
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        if len(body) > MAX_INLINE_REQUEST_BYTES:
            raise ProviderMediaError(
                "media_too_large", "Gemini inline request exceeds 20 MB"
            )

        try:
            response = httpx.post(
                f"{_BASE_URL}/{quote(self._model, safe='')}:generateContent",
                headers={
                    "x-goog-api-key": self._api_key,
                    "Content-Type": "application/json",
                },
                content=body,
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        except httpx.RequestError as exc:
            raise ProviderError("Gemini request could not complete") from exc

        try:
            result = _Response.model_validate(response_json(response, "Gemini"))
        except ValidationError as exc:
            raise ProviderError("Gemini returned an invalid response") from exc
        if not result.candidates:
            raise ProviderError("Gemini returned no candidate")
        candidate = result.candidates[0]
        if candidate.finish_reason not in (None, "STOP") or candidate.content is None:
            raise ProviderError("Gemini did not complete the transcription")
        answer = "".join(
            part.text for part in candidate.content.parts if not part.thought
        )
        try:
            return GeminiTranscript.model_validate_json(answer)
        except ValidationError as exc:
            raise ProviderError("Gemini returned invalid transcription data") from exc
