"""Each test gets a fresh database and media folder, in simulator mode, with a fake Core (no LLM call)."""

import os
import re
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(API_DIR.parent))  # repo root: `contracts` and `core`

SKU_BY_WORD = {"saumon": "SAU-FIL", "tomates": "TOM-GRA", "tomate": "TOM-GRA", "persil": "PER-PLA", "truffe": None}


def fake_process(messages, memory):
    """Stands in for the Core's process(): understands a few fixed phrasings, same output format.

    "oui" -> confirm the open quote · "annule" -> reject it · "plutot ..." -> modify it ·
    "<n> <unit> <product>" -> new order; a trailing "!" adds a quantity_anomaly flag.
    """
    from contracts.models import ExtractionResult, Order, OrderLine, Reference

    text = " ".join(m.text or "" for m in messages).strip().lower()
    ids = [m.id for m in messages]
    customer = memory.customer_by_phone(messages[0].sender_phone)
    quotes = memory.open_quotes(customer.id) if customer else []
    ref = Reference(type="open_quote", value=quotes[0].id) if quotes else None

    def result(intent, orders=(), reference=None):
        return ExtractionResult(language="fr", transcript=text, intent=intent, reference=reference,
                                orders=list(orders), source_message_ids=ids)

    if text in ("oui", "yes") and ref:
        return result("confirm_quote", reference=ref)
    if text.startswith("annule") and ref:
        return result("reject_quote", reference=ref)
    lines = []
    for qty, unit, word in re.findall(r"(\d+(?:[.,]\d+)?)\s*(kg|cagettes?|bottes?)\s*(?:de\s+)?(\w+)", text):
        sku = SKU_BY_WORD.get(word)
        lines.append(OrderLine(raw_text=f"{qty} {unit} {word}", sku=sku, quantity=float(qty.replace(",", ".")),
                               unit=unit.rstrip("s"), confidence=0.95 if sku else 0.2,
                               flags=(["quantity_anomaly"] if "!" in text else []) + ([] if sku else ["unknown_product"])))
    if not lines:
        return result("question")
    if text.startswith("plutot") and ref:
        return result("modify_order", [Order(lines=lines)], reference=ref)
    return result("new_order", [Order(lines=lines)])


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import pipeline

    monkeypatch.setattr(pipeline, "PROCESS", fake_process)
    monkeypatch.setattr(pipeline, "CORE_ERROR", lambda: None)
    monkeypatch.setattr(pipeline, "SCHEDULE", lambda delay, fn: fn())  # retries run at once in tests
    os.environ["WHATSAPP_MODE"] = "simulator"
    import config

    monkeypatch.setattr(config, "WHATSAPP_MODE", "simulator")
    monkeypatch.setattr(config, "DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(config, "META_WA_VERIFY_TOKEN", "test-verify")
    monkeypatch.setattr(config, "META_APP_SECRET", "")

    from fastapi.testclient import TestClient

    import main

    with TestClient(main.app) as c:
        yield c
