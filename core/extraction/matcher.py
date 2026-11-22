"""Catalog matching: words the customer said -> product code (sku).

Design (chosen by Amine K., C2): the LLM *suggests* a sku, this code *checks* it.
- The suggestion is kept only if it exists in the catalog and its names look like the words said.
- Otherwise we fuzzy-match the words against names + aliases (rapidfuzz), with a small boost for
  products this customer already buys (so "tomates" means the tomatoes they usually order).
- No good match -> sku None (the line gets the `unknown_product` flag).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

from contracts.models import Product

STOPWORDS = {
    "de", "du", "des", "d", "la", "le", "les", "l", "un", "une", "en", "au", "aux", "et",
    "of", "the", "a", "an", "some", "and",
}
ACCEPT = 72  # minimum score (0-100) to accept a fuzzy match
HINT_OK = 55  # minimum score for the LLM's suggestion to be confirmed by the words
HISTORY_BOOST = 8  # added for products this customer has ordered before


def normalise(text: str) -> str:
    """'Tomates en Grappe' -> 'tomate grappe' (lowercase, no accents, no stopwords, singular)."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    words = re.findall(r"[a-z0-9]+", text.replace("'", " "))
    out = []
    for w in words:
        if w in STOPWORDS:
            continue
        if len(w) > 3 and w.endswith(("s", "x")) and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return " ".join(out)


@dataclass
class Match:
    sku: str | None
    score: float  # 0..1, feeds the line confidence
    how: str  # "hint", "alias", "fuzzy", "none" – useful when debugging / explaining to the jury


class Matcher:
    def __init__(self, catalog: list[Product]):
        self.products = {p.sku: p for p in catalog}
        self.names: dict[str, list[str]] = {
            p.sku: sorted({normalise(n) for n in (p.name_fr, p.name_en, *p.aliases) if n}) for p in catalog
        }

    def _score(self, words: str, sku: str) -> float:
        """0-100: how well these (normalised) words fit this product's names."""
        best = 0.0
        for name in self.names[sku]:
            if words == name:
                return 100.0
            s = 0.6 * fuzz.token_set_ratio(words, name) + 0.4 * fuzz.ratio(words, name)
            best = max(best, s)
        return best

    def match(self, words: str, hint: str | None = None, usual_skus: set[str] | frozenset = frozenset()) -> Match:
        w = normalise(words)
        if not w:
            if hint in self.products:
                return Match(hint, 0.85, "hint")
            return Match(None, 0.0, "none")

        if hint in self.products and self._score(w, hint) >= HINT_OK:
            return Match(hint, max(0.9, self._score(w, hint) / 100), "hint")

        scored = []
        for sku in self.products:
            s = self._score(w, sku)
            if s == 100.0:
                scored.append((s + (HISTORY_BOOST if sku in usual_skus else 0), sku, "alias"))
            else:
                scored.append((s + (HISTORY_BOOST if sku in usual_skus else 0), sku, "fuzzy"))
        scored.sort(reverse=True)
        best, sku, how = scored[0]
        if best < ACCEPT:
            return Match(None, 0.0, "none")
        # Two products almost tied and neither is a usual one -> lower confidence (the wholesaler checks)
        runner_up = scored[1][0] if len(scored) > 1 else 0
        score = min(best, 100) / 100
        if best - runner_up < 3 and sku not in usual_skus:
            score = min(score, 0.6)
        return Match(sku, score, how)
