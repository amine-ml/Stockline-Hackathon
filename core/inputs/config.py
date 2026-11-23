"""Load C1 settings on demand, with environment variables taking precedence."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, cast

from dotenv import dotenv_values

SttProviderName = Literal["groq", "gemini", "local"]
SttMode = Literal["auto", "groq", "gemini", "local"]
DEFAULT_FALLBACK_ORDER: tuple[SttProviderName, ...] = ("groq", "gemini", "local")
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


@dataclass(frozen=True)
class InputSettings:
    stt_provider: SttMode = "auto"
    stt_fallback_order: tuple[SttProviderName, ...] = DEFAULT_FALLBACK_ORDER
    groq_api_key: str = field(default="", repr=False)
    groq_stt_model: str = "whisper-large-v3"
    gemini_api_key: str = field(default="", repr=False)
    gemini_stt_model: str = "gemini-3.5-flash-lite"
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    local_whisper_model: str = "small"
    local_whisper_device: str = "auto"
    local_whisper_compute_type: str = "int8"
    image_ocr_provider: str = "gemini"

    @property
    def stt_providers(self) -> tuple[SttProviderName, ...]:
        if self.stt_provider == "auto":
            return self.stt_fallback_order
        return (self.stt_provider,)


class InputConfigurationError(ValueError):
    """The input settings contain an unsupported value."""


def load_settings() -> InputSettings:
    values = {**dotenv_values(ENV_FILE, interpolate=False), **os.environ}

    def setting(name: str, default: str = "") -> str:
        return (values.get(name) or "").strip() or default

    mode = setting("STT_PROVIDER", "auto").lower()
    if mode != "auto" and mode not in DEFAULT_FALLBACK_ORDER:
        raise InputConfigurationError(
            "STT_PROVIDER must be auto, groq, gemini or local"
        )

    order = DEFAULT_FALLBACK_ORDER
    if mode == "auto":
        fallback = setting("STT_FALLBACK_ORDER", ",".join(order)).lower()
        names = tuple(dict.fromkeys(part.strip() for part in fallback.split(",")))
        if any(name not in DEFAULT_FALLBACK_ORDER for name in names):
            raise InputConfigurationError(
                "STT_FALLBACK_ORDER must list groq, gemini or local, separated by commas"
            )
        order = cast(tuple[SttProviderName, ...], names)

    return InputSettings(
        stt_provider=cast(SttMode, mode),
        stt_fallback_order=order,
        groq_api_key=setting("GROQ_API_KEY"),
        groq_stt_model=setting("GROQ_STT_MODEL", "whisper-large-v3"),
        gemini_api_key=setting("GEMINI_API_KEY"),
        gemini_stt_model=setting("GEMINI_STT_MODEL", "gemini-3.5-flash-lite"),
        gemini_vision_model=setting("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite"),
        local_whisper_model=setting(
            "LOCAL_WHISPER_MODEL", setting("WHISPER_MODEL", "small")
        ),
        local_whisper_device=setting("LOCAL_WHISPER_DEVICE", "auto"),
        local_whisper_compute_type=setting("LOCAL_WHISPER_COMPUTE_TYPE", "int8"),
        image_ocr_provider=setting("IMAGE_OCR_PROVIDER", "gemini").lower(),
    )
