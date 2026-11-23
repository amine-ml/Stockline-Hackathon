"""Optional CPU/CUDA transcription using pre-cached faster-whisper models."""

from __future__ import annotations

from functools import cache
from importlib.util import find_spec
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from ..audio_utils import AudioFile
from ..schemas import RawTranscription
from .base import ProviderError, ProviderUnavailableError
from .whisper_quality import whisper_quality

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

_LOAD_LOCK = Lock()


@cache
def _load_model(model: str, device: str, compute_type: str) -> WhisperModel:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise ProviderUnavailableError("faster-whisper could not be imported") from exc
    try:
        # Reject incomplete caches before faster-whisper can download a tokenizer.
        model_path = Path(model)
        if not model_path.is_dir():
            from faster_whisper.utils import download_model

            model_path = Path(download_model(model, local_files_only=True))
        if not (model_path / "tokenizer.json").is_file():
            raise ProviderUnavailableError(
                "The local Whisper model is missing tokenizer.json"
            )
        return WhisperModel(
            str(model_path),
            device=device,
            compute_type=compute_type,
            local_files_only=True,
        )
    except ProviderUnavailableError:
        raise
    except Exception as exc:
        raise ProviderUnavailableError(
            "Could not load the local Whisper model; check its cache, device and compute type"
        ) from exc


class LocalSTT:
    name = "faster-whisper"

    def __init__(self, model: str, device: str, compute_type: str) -> None:
        self._model = model
        self._device = device
        self._compute_type = compute_type

    def is_available(self) -> bool:
        return find_spec("faster_whisper") is not None

    def transcribe(
        self,
        audio: AudioFile,
        prompt: str | None = None,
        customer_lang_hint: str | None = None,
    ) -> RawTranscription:
        # Prevent duplicate model loads when two requests share a cold cache.
        with _LOAD_LOCK:
            model = _load_model(self._model, self._device, self._compute_type)
        try:
            iterator, metadata = model.transcribe(
                str(audio.path),
                language=None,
                initial_prompt=prompt,
                vad_filter=True,
                multilingual=True,
            )
            segments = list(iterator)
        except Exception as exc:
            raise ProviderError("Local Whisper could not transcribe the audio") from exc

        confidence, warnings = whisper_quality(segments)
        return RawTranscription(
            text="\n".join(segment.text for segment in segments),
            language=metadata.language,
            audio_duration_s=metadata.duration,
            confidence_hint=confidence,
            warnings=warnings,
        )
