"""End-to-end test of process() without network: LLM answers come from core/extraction/replay/."""

import json

import pytest

from contracts.models import ExtractionResult, InboundMessage
from core.eval.run_eval import score
from core.extraction import llm
from core.extraction.local_memory import FIXTURES, LocalMemory
from core.extraction.process import process

CASES = sorted((FIXTURES / "cases").glob("*.json"))
MEM = LocalMemory()


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "replay")


def run(path):
    case = json.loads(path.read_text(encoding="utf-8"))
    msgs = [InboundMessage(**m) for m in case["messages"]]
    return ExtractionResult(**case["expected"]), process(msgs, MEM)


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_case(path):
    expected, got = run(path)
    s = score(expected, got)
    assert s["perfect"], s["problems"]


def test_score_catches_mistakes():
    expected, got = run(FIXTURES / "cases" / "07_quantity_anomaly.json")
    wrong = got.model_copy(deep=True)
    wrong.orders[0].lines[0].quantity = 5
    wrong.orders[0].lines[0].flags = []
    s = score(expected, wrong)
    assert not s["perfect"] and s["line_acc"] == 0


def test_unknown_messages_do_not_crash():
    msg = InboundMessage(id="x", sender_phone="+33611111111", received_at="2026-11-23T10:00:00",
                         type="text", text="message jamais vu")
    result = process([msg], MEM)  # no recorded answer -> fallback, not an exception
    assert result.intent == "question" and result.orders == [] and result.clarifications_needed


def test_wrong_llm_hint_is_corrected():
    # replay for case 08 suggests SAU-FIL for "cabillaud" on purpose
    _, got = run(FIXTURES / "cases" / "08_out_of_stock.json")
    assert {l.sku for l in got.orders[0].lines} == {"THO-ROU", "CAB-DOS"}


def test_replay_key_ignores_case_and_spaces():
    assert llm.replay_key(["Oui c'est parfait"]) == llm.replay_key(["  oui c'est parfait "])
