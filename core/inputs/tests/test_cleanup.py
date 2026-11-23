import pytest

from core.inputs.cleanup import clean_text, detect_language, filter_stt_hallucinations
from core.inputs.schemas import DetectedLanguage


def test_cleanup_preserves_numbers_negations_and_order_lines() -> None:
    assert (
        clean_text(
            "  Mets-moi 5… non pardon 3,5 kg de cœur de bœuf\x00\r\n\r\n"
            "2  cagettes de tomate calibre\u0301e\t\n"
        )
        == "Mets-moi 5… non pardon 3,5 kg de cœur de bœuf\n2 cagettes de tomate calibrée"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Sous-titrage ST' 501",
        "Sous-titres réalisés par la communauté d’Amara.org",
        "Merci d'avoir regardé.",
        "Thank you for watching!",
        "Amara.org",
        "ok ok ok ok ok",
    ],
)
def test_filter_recognizes_standalone_artifacts(text: str) -> None:
    assert filter_stt_hallucinations(text) == ("", ["possible_hallucination"])


def test_filter_preserves_short_replies_and_complete_order_lines() -> None:
    assert filter_stt_hallucinations(
        "ok\n3 kg de crevettes\nMerci d'avoir regardé le stock"
    ) == ("ok\n3 kg de crevettes\nMerci d'avoir regardé le stock", [])
    assert filter_stt_hallucinations("3 kg de crevettes\nAmara.org") == (
        "3 kg de crevettes",
        ["possible_hallucination"],
    )


@pytest.mark.parametrize(
    ("text", "provider", "customer", "expected"),
    [
        ("Salut, mets-moi 3 cases of mesclun and 2 kg de tomates", "fr", "fr", "mixed"),
        ("3 cases of mesclun et 2 kg sea bass", None, "fr", "mixed"),
        ("Could you send this on Thursday?", "fr", "fr", "en"),
        ("non attends, 3 kilos de saumon", "en", "en", "fr"),
        ("oui", None, "en", "fr"),
        ("3 kg", None, "en", "en"),
        ("ok", "English", "fr", "en"),
        ("ok", None, None, "fr"),
    ],
)
def test_language(
    text: str, provider: str | None, customer: str | None, expected: DetectedLanguage
) -> None:
    assert detect_language(text, provider, customer) == expected
