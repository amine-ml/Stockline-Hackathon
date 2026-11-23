"""Provider interfaces and typed failures for the ingestion pipeline."""

from pathlib import Path
from typing import Protocol

from ..audio_utils import AudioFile
from ..schemas import RawTranscription


class STTProvider(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def transcribe(
        self,
        audio: AudioFile,
        prompt: str | None = None,
        customer_lang_hint: str | None = None,
    ) -> RawTranscription: ...


class ImageProvider(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def extract_text(
        self, image_path: Path, glossary: str | None = None
    ) -> RawTranscription: ...


class ProviderError(RuntimeError):
    """A provider could not process this media."""

    warning = "provider_failed"


class ProviderUnavailableError(ProviderError):
    """The provider, credentials or configured model are unavailable."""

    warning = "provider_unavailable"


class ProviderRateLimitError(ProviderError):
    """The provider has reached its rate limit or free quota."""

    warning = "provider_rate_limited"


class ProviderMediaError(ProviderError):
    """The media exceeded a provider's request limits or supported formats."""

    def __init__(self, warning: str, message: str) -> None:
        self.warning = warning
        super().__init__(message)
