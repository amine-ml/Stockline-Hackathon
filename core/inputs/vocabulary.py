"""Build food-wholesaler transcription prompts from the shared catalog."""

from collections.abc import Iterable
from typing import get_args
from unicodedata import normalize

from contracts.models import Product, Unit

WHISPER_PROMPT_MAX_CHARS = 799
DOMAIN_TERMS = (
    *get_args(Unit),
    "case",
    "crate",
    "bunch",
    "cat. 1",
    "calibré",
    "vidé",
    "écaillé",
    "mesclun",
    "beurre sec",
    "grappe",
    "cœur de bœuf",
    "scaled",
    "gutted",
)


def _unique_terms(terms: Iterable[str]) -> list[str]:
    seen = set()
    unique = []
    for term in terms:
        term = " ".join(normalize("NFC", term).split())
        key = term.casefold()
        if term and key not in seen:
            seen.add(key)
            unique.append(term)
    return unique


def build_whisper_prompt(products: list[Product] | None = None) -> str:
    catalog_terms = (
        term
        for product in products or []
        for term in (product.name_fr, product.name_en, *product.aliases)
    )
    entries = []
    length = 0
    for term in _unique_terms((*DOMAIN_TERMS, *catalog_terms)):
        added_length = len(term) + (2 if entries else 0)
        if length + added_length <= WHISPER_PROMPT_MAX_CHARS:
            entries.append(term)
            length += added_length
    return ", ".join(entries)


def build_gemini_glossary(products: list[Product] | None = None) -> str:
    lines = ["Wholesale terms: " + ", ".join(DOMAIN_TERMS)]
    if products:
        lines.append("Catalog names and aliases:")
        for product in products:
            names = _unique_terms((product.name_fr, product.name_en, *product.aliases))
            if names:
                lines.append("- " + " / ".join(names) + f" (sold in {product.unit})")
    return "\n".join(lines)
