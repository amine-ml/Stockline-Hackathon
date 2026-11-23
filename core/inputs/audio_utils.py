"""Validate local media without decoding audio or importing an optional SDK."""

import stat
import wave
from dataclasses import dataclass
from pathlib import Path

_AUDIO_MIMES = {
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".wav": "audio/wav",
    ".webm": "audio/webm",
}


class MediaError(ValueError):
    """The inbound media is missing, unreadable, empty or unsupported."""

    def __init__(self, warning: str) -> None:
        self.warning = warning
        super().__init__(warning)


@dataclass(frozen=True)
class AudioFile:
    path: Path
    mime_type: str
    size_bytes: int
    duration_s: float | None = None


def media_file_size(path: Path) -> int:
    try:
        info = path.stat()
    except FileNotFoundError as exc:
        raise MediaError("missing_media_file") from exc
    except (OSError, ValueError) as exc:
        raise MediaError("unreadable_media_file") from exc
    if not stat.S_ISREG(info.st_mode):
        raise MediaError("missing_media_file")
    if not info.st_size:
        raise MediaError("empty_media_file")
    return info.st_size


def _wav_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as source:
            return source.getnframes() / source.getframerate()
    except (wave.Error, EOFError, OSError):
        return None


def validate_audio(path: Path) -> AudioFile:
    size = media_file_size(path)
    mime_type = _AUDIO_MIMES.get(path.suffix.lower())
    if mime_type is None:
        raise MediaError("unsupported_media_format")
    duration = _wav_duration(path) if mime_type == "audio/wav" else None
    return AudioFile(
        path=path, mime_type=mime_type, size_bytes=size, duration_s=duration
    )
