import wave
from pathlib import Path

import pytest

from core.inputs.audio_utils import MediaError, validate_audio


@pytest.mark.parametrize(
    ("suffix", "mime"),
    [
        (".ogg", "audio/ogg"),
        (".OPUS", "audio/ogg"),
        (".m4a", "audio/mp4"),
        (".mp3", "audio/mpeg"),
        (".webm", "audio/webm"),
        (".flac", "audio/flac"),
        (".aac", "audio/aac"),
    ],
)
def test_supported_mime_types(tmp_path: Path, suffix: str, mime: str) -> None:
    path = tmp_path / f"voice{suffix}"
    path.write_bytes(b"fixture")
    audio = validate_audio(path)
    assert audio.mime_type == mime
    assert audio.size_bytes == len(b"fixture")
    assert audio.duration_s is None


def test_pcm_wav_duration(tmp_path: Path) -> None:
    path = tmp_path / "tiny.wav"
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x00\x00" * 800)
    result = validate_audio(path)
    assert result.mime_type == "audio/wav"
    assert result.duration_s == pytest.approx(0.1)


@pytest.mark.parametrize(
    ("state", "warning"),
    [
        ("missing", "missing_media_file"),
        ("directory", "missing_media_file"),
        ("empty", "empty_media_file"),
        ("unsupported", "unsupported_media_format"),
    ],
)
def test_invalid_media_has_explicit_warning(
    tmp_path: Path, state: str, warning: str
) -> None:
    path = tmp_path / "voice.ogg"
    if state == "directory":
        path.mkdir()
    elif state == "empty":
        path.touch()
    elif state == "unsupported":
        path = path.with_suffix(".txt")
        path.write_bytes(b"fixture")
    with pytest.raises(MediaError, match=warning):
        validate_audio(path)
