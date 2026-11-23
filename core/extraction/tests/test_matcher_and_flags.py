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


# ---------- unit conversions (Product.conversions from the contract) ----------

from core.extraction.flags import to_selling_unit, usual_quantity  # noqa: E402

CAT = {p.sku: p for p in MEM.catalog()}


@pytest.mark.parametrize(
    "sku, q, unit, expected",
    [
        ("TOM-GRA", 2, "cagette", 12),  # cagette = 6 kg
        ("TOM-GRA", 1, "carton", 10),
        ("TOM-GRA", 3, "kg", 3),  # already the selling unit
        ("TOM-GRA", 500, "g", 0.5),  # universal g -> kg
        ("MOZ-BUF", 1, "douzaine", 12),  # universal douzaine -> pieces
        ("MOZ-BUF", 2, "carton", 24),  # carton = 12 pieces
        ("SAU-FIL", 1, "carton", None),  # salmon has no carton: unknown
        ("TOM-GRA", 2, None, None),  # no unit
    ],
)
def test_to_selling_unit(sku, q, unit, expected):
    assert to_selling_unit(CAT[sku], q, unit) == expected


def test_every_conversion_is_positive():
    for p in MEM.catalog():
        assert all(v > 0 for v in p.conversions.values()), p.sku


def test_flags_with_packaging():
    hist = MEM.order_history("C001")  # usually 3 kg of vine tomatoes
    f = lambda sku, q, u, h=hist: finish_line(_line(sku, q, u), CAT[sku], 1.0, MEM, h).flags
    assert f("TOM-GRA", 1, "cagette") == []  # 6 kg: fine
    assert f("TOM-GRA", 2, "carton") == ["quantity_anomaly"]  # 20 kg > 3 x 3 kg
    assert f("CIT-JAU", 2, "cagette", []) == ["out_of_stock"]  # 10 kg, stock 8 kg
    assert f("SAU-FIL", 1, "carton") == ["ambiguous_unit"]  # can't convert: the wholesaler checks
    assert f("TOM-GRA", 500, "g") == []  # 0.5 kg


def test_usual_quantity_converts_past_orders():
    p = CAT["TOM-GRA"]
    from contracts.models import PastOrder, PastOrderLine
    past = [PastOrder(id=f"x{i}", customer_id="C", lines=[PastOrderLine(sku="TOM-GRA", quantity=q, unit=u)])
            for i, (q, u) in enumerate([(1, "cagette"), (6, "kg"), (1, "cagette")])]
    assert usual_quantity(past, p) == 6  # 6 kg, 6 kg, 6 kg
