from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from contracts.models import InboundMessage
from core.inputs import config


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    env_file = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", env_file)
    for variable in (
        "STT_PROVIDER",
        "STT_FALLBACK_ORDER",
        "GROQ_API_KEY",
        "GROQ_STT_MODEL",
        "GEMINI_API_KEY",
        "GEMINI_STT_MODEL",
        "GEMINI_VISION_MODEL",
        "LOCAL_WHISPER_MODEL",
        "WHISPER_MODEL",
        "LOCAL_WHISPER_DEVICE",
        "LOCAL_WHISPER_COMPUTE_TYPE",
        "IMAGE_OCR_PROVIDER",
    ):
        monkeypatch.delenv(variable, raising=False)
    return env_file


@pytest.fixture
def message() -> Callable[..., InboundMessage]:
    def build(**updates: Any) -> InboundMessage:
        fields = {
            "id": "m1",
            "sender_phone": "+33600000000",
            "received_at": datetime(2026, 11, 23, 9, tzinfo=UTC),
            "type": "text",
        }
        return InboundMessage.model_validate({**fields, **updates})

    return build
