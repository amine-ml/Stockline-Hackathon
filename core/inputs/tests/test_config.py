from pathlib import Path

import pytest

from core.inputs.config import InputConfigurationError, load_settings


def test_free_default_and_default_fallback() -> None:
    settings = load_settings()
    assert settings.stt_provider == "auto"
    assert settings.stt_providers == ("groq", "gemini", "local")
    assert settings.groq_api_key == settings.gemini_api_key == ""


def test_file_settings_env_precedence_and_legacy_name(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    isolated_settings.write_text(
        "GROQ_API_KEY=fixture-key\nWHISPER_MODEL=base\nSTT_FALLBACK_ORDER=local, groq, local\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GROQ_API_KEY", "")
    settings = load_settings()
    assert settings.stt_providers == ("local", "groq")
    assert settings.local_whisper_model == "base"
    assert not settings.groq_api_key


def test_pinned_provider_ignores_fallback_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STT_PROVIDER", "GEMINI")
    monkeypatch.setenv("STT_FALLBACK_ORDER", "unused")
    assert load_settings().stt_providers == ("gemini",)


def test_invalid_fallback_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STT_FALLBACK_ORDER", "groq,other")
    with pytest.raises(InputConfigurationError, match="STT_FALLBACK_ORDER"):
        load_settings()
