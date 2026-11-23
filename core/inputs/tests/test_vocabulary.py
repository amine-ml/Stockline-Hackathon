from contracts.models import Product
from core.inputs.vocabulary import build_gemini_glossary, build_whisper_prompt


def test_domain_terms_and_catalog_aliases_are_deduplicated() -> None:
    product = Product(
        sku="BAS",
        name_fr="Bar",
        name_en="Sea bass",
        aliases=[" bar ", "Loup de mer", "Sea BASS"],
        unit="kg",
    )
    words = build_whisper_prompt([product]).split(", ")
    assert {
        "douzaine",
        "case",
        "cœur de bœuf",
        "Bar",
        "Sea bass",
        "Loup de mer",
    } <= set(words)
    assert len({word.casefold() for word in words}) == len(words)
    assert "- Bar / Sea bass / Loup de mer (sold in kg)" in build_gemini_glossary(
        [product]
    )


def test_whisper_budget_preserves_whole_terms_and_gemini_gets_full_glossary() -> None:
    oversized = "x" * 1000
    product = Product(
        sku="FISH", name_fr=oversized, name_en="Hake", aliases=[], unit="kg"
    )
    prompt = build_whisper_prompt([product])
    assert len(prompt) < 800
    assert oversized not in prompt
    assert prompt.endswith("Hake")
    assert oversized in build_gemini_glossary([product])
