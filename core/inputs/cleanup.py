"""Normalize whitespace and identify language without rewriting order content."""

import re
from unicodedata import category, normalize

from .schemas import DetectedLanguage

_WORD = re.compile(r"[^\W\d_]+")
_FRENCH_MARKERS = frozenset(
    [
        "ajoute",
        "ajoutez",
        "annule",
        "alors",
        "attend",
        "attends",
        "avec",
        "besoin",
        "bonjour",
        "bonsoir",
        "botte",
        "bottes",
        "cagette",
        "cagettes",
        "ce",
        "ceci",
        "cette",
        "colis",
        "comme",
        "crevettes",
        "demain",
        "des",
        "deux",
        "douzaine",
        "du",
        "enlevez",
        "et",
        "fais",
        "faut",
        "fois",
        "jeudi",
        "jour",
        "jusqu",
        "lundi",
        "mais",
        "mardi",
        "merci",
        "mercredi",
        "mets",
        "mettez",
        "moi",
        "moules",
        "ne",
        "non",
        "oignon",
        "oignons",
        "ou",
        "oui",
        "parle",
        "partir",
        "pas",
        "pardon",
        "petit",
        "peux",
        "plaît",
        "pour",
        "prends",
        "prenez",
        "rajoute",
        "reste",
        "sais",
        "salade",
        "salut",
        "samedi",
        "saumon",
        "serai",
        "seulement",
        "sous",
        "sur",
        "tomates",
        "tout",
        "trois",
        "une",
        "vais",
        "vendredi",
        "veux",
        "voudrai",
        "voudrais",
        "écaillé",
        "était",
    ]
)
_ENGLISH_MARKERS = frozenset(
    [
        "add",
        "and",
        "another",
        "any",
        "are",
        "back",
        "bass",
        "beef",
        "bunch",
        "bunches",
        "buy",
        "can",
        "cancel",
        "chicken",
        "cod",
        "confirm",
        "could",
        "crate",
        "crates",
        "cream",
        "cut",
        "delivered",
        "delivery",
        "don",
        "dozen",
        "eggs",
        "get",
        "give",
        "good",
        "goodnight",
        "got",
        "gutted",
        "have",
        "hello",
        "hey",
        "just",
        "last",
        "let",
        "need",
        "of",
        "one",
        "onions",
        "only",
        "order",
        "our",
        "piece",
        "pieces",
        "please",
        "put",
        "same",
        "scaled",
        "send",
        "salmon",
        "some",
        "thanks",
        "thank",
        "that",
        "the",
        "then",
        "they",
        "this",
        "three",
        "today",
        "tomorrow",
        "tomatoes",
        "too",
        "two",
        "us",
        "want",
        "week",
        "what",
        "with",
        "wrong",
        "yes",
        "you",
        "your",
    ]
)
_HALLUCINATION = re.compile(
    r"(?:sous[- ]titrage st['’]?\s*501|"
    r"sous[- ]titres r[ée]alis[ée]s(?: par la communaut[ée] d['’]amara\.org)?|"
    r"merci d['’]avoir regard[ée](?: cette vid[ée]o)?|"
    r"thank you for watching|amara\.org)[.!…]*",
    re.IGNORECASE,
)
_PROVIDER_LANGUAGES: dict[str, DetectedLanguage] = {
    "fr": "fr",
    "french": "fr",
    "français": "fr",
    "en": "en",
    "english": "en",
    "mixed": "mixed",
}


def clean_text(text: str) -> str:
    text = normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(
        " " if char != "\n" and category(char) == "Cc" else char for char in text
    )
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def _is_silence_artifact(line: str) -> bool:
    if _HALLUCINATION.fullmatch(line):
        return True
    words = line.casefold().split()
    if len(words) < 5:
        return False
    first_word = words[0].strip(".,!?…")
    return _WORD.fullmatch(first_word) is not None and all(
        word.strip(".,!?…") == first_word for word in words
    )


def filter_stt_hallucinations(text: str) -> tuple[str, list[str]]:
    """Remove known standalone artifacts from an already cleaned STT transcript."""
    lines = text.splitlines()
    kept = [line for line in lines if line and not _is_silence_artifact(line)]
    warnings = ["possible_hallucination"] if len(kept) < len(lines) else []
    return "\n".join(kept), warnings


def detect_language(
    text: str, provider_lang: str | None = None, customer_hint: str | None = None
) -> DetectedLanguage:
    words = set(_WORD.findall(normalize("NFC", text).casefold()))
    french = bool(words & _FRENCH_MARKERS)
    english = bool(words & _ENGLISH_MARKERS)
    if french and english:
        return "mixed"
    if french:
        return "fr"
    if english:
        return "en"

    provider = _PROVIDER_LANGUAGES.get((provider_lang or "").strip().casefold())
    if provider is not None and (provider != "mixed" or text.strip()):
        return provider
    if customer_hint == "en":
        return "en"
    return "fr"
