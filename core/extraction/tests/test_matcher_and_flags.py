import pytest

from contracts.models import OrderLine
from core.extraction.flags import finish_line
from core.extraction.local_memory import LocalMemory
from core.extraction.matcher import Matcher, normalise

MEM = LocalMemory()
M = Matcher(MEM.catalog())


def test_normalise():
    assert normalise("Tomates en Grappe") == "tomate grappe"
    assert normalise("Échalotes") == "echalote"
    assert normalise("2 kg d'entrecôte") == "2 kg entrecote"


@pytest.mark.parametrize(
    "words, sku",
    [
        ("saumon", "SAU-FIL"),
        ("salmon", "SAU-FIL"),
        ("tomates grappe", "TOM-GRA"),
        ("tomate en grappe", "TOM-GRA"),
        ("vine tomatoes", "TOM-GRA"),
        ("citrons verts", "CIT-VER"),
        ("lemons", "CIT-JAU"),
        ("buffalo mozzarellas", "MOZ-BUF"),
        ("basil", "BAS-BAS"),
        ("crevettes grises", "CREV-GRI"),
        ("échalotes", "ECH-GRI"),
        ("entrecôte", "BOE-ENT"),
        ("poireaux", "POI-LEG"),
    ],
)
def test_words_find_the_right_product(words, sku):
    assert M.match(words).sku == sku


def test_unknown_product():
    m = M.match("truffes noires")
    assert m.sku is None and m.score == 0


def test_history_decides_between_close_products():
    # "tomates" alone: vine or cherry? The customer usually buys vine tomatoes.
    assert M.match("tomates", usual_skus={"TOM-GRA"}).sku == "TOM-GRA"
    assert M.match("tomates", usual_skus={"TOM-CER"}).sku == "TOM-CER"


def test_hint_is_checked_against_the_words():
    assert M.match("saumon", hint="SAU-FIL").how == "hint"
    # LLM suggested tuna but the customer said salmon -> the code overrides it
    m = M.match("saumon", hint="THO-ROU")
    assert m.sku == "SAU-FIL" and m.how != "hint"
    # made-up code -> ignored
    assert M.match("saumon", hint="SALMON-123").sku == "SAU-FIL"


def _line(sku, q, unit):
    return OrderLine(raw_text="x", sku=sku, quantity=q, unit=unit, confidence=1)


def test_flags():
    hist = MEM.order_history("C001")
    cat = {p.sku: p for p in MEM.catalog()}
    f = lambda sku, q, u: finish_line(_line(sku, q, u), cat.get(sku), 1.0, MEM, hist)
    assert f("SAU-FIL", 5, "kg").flags == []
    assert f("SAU-FIL", 50, "kg").flags == ["quantity_anomaly"]  # usual ~5 kg
    assert f("SAU-FIL", 14, "kg").flags == []  # under 3x
    assert f("SAU-FIL", 5, None).flags == ["ambiguous_unit"]
    assert f("THO-ROU", 2, "kg").flags == ["out_of_stock"]
    assert f(None, 2, "kg").flags == ["unknown_product"]
    piece = f("MOZ-BUF", 6, None)
    assert piece.unit == "piece" and piece.flags == []


def test_low_confidence_from_weak_transcript():
    cat = {p.sku: p for p in MEM.catalog()}
    line = finish_line(_line("SAU-FIL", 5, "kg"), cat["SAU-FIL"], 1.0, MEM, [], input_confidence=0.4)
    assert "low_confidence" in line.flags
