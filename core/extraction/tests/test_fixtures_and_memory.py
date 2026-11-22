import json

import pytest

from contracts.models import ExtractionResult, InboundMessage, Memory
from core.extraction.local_memory import FIXTURES, LocalMemory

CASES = sorted((FIXTURES / "cases").glob("*.json"))


@pytest.fixture(scope="module")
def memory():
    return LocalMemory()


def test_local_memory_follows_the_contract(memory):
    # Protocol check: every method of contracts.models.Memory exists
    for name in ("catalog", "customer_by_phone", "order_history", "stock", "open_quotes"):
        assert callable(getattr(memory, name))
    m: Memory = memory  # type-checkers accept it
    assert len(m.catalog()) >= 30


def test_customer_by_phone_accepts_any_format(memory):
    for phone in ("+33611111111", "0611111111", "whatsapp:+33 6 11 11 11 11"):
        assert memory.customer_by_phone(phone).id == "C001"
    assert memory.customer_by_phone("+33699999999") is None


def test_history_is_newest_first_and_excludes_quotes(memory):
    hist = memory.order_history("C001")
    assert [o.id for o in hist] == ["O-C001-4", "O-C001-3", "O-C001-2", "O-C001-1"]
    assert all(o.status != "quote_sent" for o in memory.order_history("C004"))
    assert memory.order_history("C005") == []


def test_open_quotes_and_stock(memory):
    assert [q.id for q in memory.open_quotes("C004")] == ["Q-1001"]
    assert memory.open_quotes("C001") == []
    assert memory.stock("THO-ROU") == 0
    assert memory.stock("NOPE") is None


def test_every_history_sku_exists(memory):
    skus = {p.sku for p in memory.catalog()}
    for cid in ("C001", "C002", "C003", "C004", "C005"):
        for o in memory.order_history(cid) + memory.open_quotes(cid):
            assert {l.sku for l in o.lines} <= skus, o.id


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_cases_match_the_contract(path, memory):
    case = json.loads(path.read_text(encoding="utf-8"))
    msgs = [InboundMessage(**m) for m in case["messages"]]
    expected = ExtractionResult(**case["expected"])
    skus = {p.sku for p in memory.catalog()}
    assert expected.source_message_ids == [m.id for m in msgs]
    assert memory.customer_by_phone(msgs[0].sender_phone) is not None
    for order in expected.orders:
        for line in order.lines:
            assert line.sku is None or line.sku in skus
            assert (line.sku is None) == ("unknown_product" in line.flags)
