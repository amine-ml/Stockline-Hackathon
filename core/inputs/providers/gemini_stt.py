"""Verbatim transcription of French, English and code-switched audio."""

from ..audio_utils import AudioFile
from ..schemas import RawTranscription
from .gemini_http import GeminiMediaClient

_AUDIO_INSTRUCTION = (
    "Transcribe only the attached audio. Keep the original languages, including any "
    "switches between French and English. Do not translate, summarize or complete the order. "
    "Keep all numbers, units, negations and self-corrections as spoken. Use catalog terms only "
    "as spelling hints and never add a product or a quantity from them. If speech is silent "
    "or unintelligible, return an empty transcript. Set language to fr, en or mixed "
    "only if supported by the speech; omit it otherwise."
)
_GEMINI_AUDIO_MIMES = {"audio/mp4": "audio/m4a", "audio/mpeg": "audio/mp3"}


class GeminiSTT:
    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self._client = GeminiMediaClient(api_key, model)

    def is_available(self) -> bool:
        return self._client.is_available()

    def transcribe(
        self,
        audio: AudioFile,
        prompt: str | None = None,
        customer_lang_hint: str | None = None,
    ) -> RawTranscription:
        instruction = _AUDIO_INSTRUCTION
        if customer_lang_hint in ("fr", "en"):
            instruction += (
                f" The customer's usual language is {customer_lang_hint}. "
                "Treat it as a hint for ambiguity only and keep any language switches."
            )
        if prompt:
            instruction += f"\n\nSpelling glossary:\n{prompt}"
        answer = self._client.transcribe(
            audio.path,
            size_bytes=audio.size_bytes,
            mime_type=_GEMINI_AUDIO_MIMES.get(audio.mime_type, audio.mime_type),
            instruction=instruction,
        )
        return RawTranscription(
            text=answer.transcript,
            language=answer.language,
            audio_duration_s=audio.duration_s,
        )
