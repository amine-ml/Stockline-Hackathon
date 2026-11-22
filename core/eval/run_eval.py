"""Score process() on every test case in data/fixtures/cases/.

    python -m core.eval.run_eval                 # uses LLM_PROVIDER from the environment (default gemini)
    LLM_PROVIDER=replay python -m core.eval.run_eval   # offline, recorded answers
    python -m core.eval.run_eval --case 06       # only cases whose id contains "06"
    python -m core.eval.run_eval --show          # print the full result of each case
    python -m core.eval.run_eval --keep-going    # don't stop when the LLM can't be reached

If no model can answer a case (quota, overloaded, wrong name, bad key), the script prints the real error and
stops, instead of scoring the "check by hand" fallback on every case and using up the quota.

What is compared (not raw_text, confidence, transcript or the wording of questions):
- intent, and reference type + value
- per order (matched by outlet, else by position): lines as (sku, quantity, unit)
- flags: the expected "decision" flags must be there, and no unexpected ones
  (low_confidence is ignored: it depends on the model)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts.models import ExtractionResult, InboundMessage  # noqa: E402
from core.extraction import llm  # noqa: E402
from core.extraction.local_memory import FIXTURES, LocalMemory  # noqa: E402
from core.extraction.process import process  # noqa: E402

DECISION_FLAGS = {"unknown_product", "ambiguous_unit", "quantity_anomaly", "out_of_stock"}


def _key(line) -> tuple:
    return (line.sku, float(line.quantity) if line.quantity is not None else None, line.unit)


def _pair_orders(expected, got):
    by_outlet = {o.outlet: o for o in got}
    pairs = []
    for i, e in enumerate(expected):
        g = by_outlet.get(e.outlet) if e.outlet else (got[i] if i < len(got) else None)
        pairs.append((e, g))
    return pairs


def score(expected: ExtractionResult, got: ExtractionResult) -> dict:
    exp_lines = sum(len(o.lines) for o in expected.orders)
    got_lines = sum(len(o.lines) for o in got.orders)
    ok_lines = flag_ok = 0
    problems = []
    for e, g in _pair_orders(expected.orders, got.orders):
        if g is None:
            problems.append(f"missing order {e.outlet or ''}".strip())
            continue
        if e.delivery_date and e.delivery_date != g.delivery_date:
            problems.append(f"delivery {g.delivery_date} (expected {e.delivery_date})")
        remaining = list(g.lines)
        for el in e.lines:
            gl = next((x for x in remaining if _key(x) == _key(el)), None)
            if gl is None:
                problems.append(f"line {_key(el)} not found")
                continue
            remaining.remove(gl)
            ok_lines += 1
            ef, gf = set(el.flags) & DECISION_FLAGS, set(gl.flags) & DECISION_FLAGS
            if ef == gf:
                flag_ok += 1
            else:
                problems.append(f"{el.sku or 'unknown'} flags {sorted(gf)} (expected {sorted(ef)})")
        for x in remaining:
            problems.append(f"extra line {_key(x)}")
    if len(got.orders) > len(expected.orders):
        problems.append(f"{len(got.orders) - len(expected.orders)} extra order(s)")

    intent_ok = expected.intent == got.intent
    if not intent_ok:
        problems.insert(0, f"intent {got.intent} (expected {expected.intent})")
    ref_ok = (expected.reference is None and got.reference is None) or (
        expected.reference is not None and got.reference is not None
        and expected.reference.type == got.reference.type and expected.reference.value == got.reference.value
    )
    if not ref_ok:
        problems.insert(0, f"reference {got.reference} (expected {expected.reference})")

    denom = max(exp_lines, got_lines)
    return {
        "intent_ok": intent_ok,
        "reference_ok": ref_ok,
        "line_acc": ok_lines / denom if denom else 1.0,
        "flags_ok": flag_ok,
        "lines_expected": exp_lines,
        "perfect": intent_ok and ref_ok and not problems,
        "problems": problems,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="only run cases whose id contains this text")
    ap.add_argument("--show", action="store_true", help="print each full result")
    ap.add_argument("--keep-going", action="store_true", help="don't stop when the LLM can't be reached")
    args = ap.parse_args()

    memory = LocalMemory()
    paths = sorted((FIXTURES / "cases").glob("*.json"))
    if args.case:
        paths = [p for p in paths if args.case in p.stem]
    try:
        provider, models = llm.settings()
    except llm.LLMError as e:
        print(f"Configuration error: {e}")
        return 2
    print(f"Provider: {provider}  models (in fallback order): {', '.join(models)}  cases: {len(paths)}\n")

    rows = []
    for p in paths:
        case = json.loads(p.read_text(encoding="utf-8"))
        msgs = [InboundMessage(**m) for m in case["messages"]]
        expected = ExtractionResult(**case["expected"])
        t0 = time.time()
        got = process(msgs, memory)
        dt = time.time() - t0
        s = score(expected, got)
        rows.append((case["id"], s, dt))
        call = dict(llm.LAST_CALL)
        if call.get("error"):
            print(f"XX {case['id']:<24} LLM FAILED  {dt:5.1f}s  {call['error']}")
            if not args.keep_going:
                print("\nStopped: the LLM could not answer, so the scores would be meaningless.")
                print("Fix the problem above (or set LLM_MODEL / LLM_PROVIDER), then run again.")
                print("Use --keep-going to score the remaining cases anyway.")
                return 3
            continue
        mark = "OK " if s["perfect"] else "!! "
        used = "cache:" + call["model"] if call.get("cached") else (call.get("model") or "")
        print(f"{mark}{case['id']:<24} lines {s['line_acc']:>4.0%}  {dt:5.1f}s  {used:<24} {'; '.join(s['problems'])[:90]}")
        if args.show:
            print(got.model_dump_json(indent=2, exclude_none=True))

    n = len(rows)
    if n == 0:
        print("\nNo case could be scored.")
        return 3
    total_lines = sum(r[1]["lines_expected"] for r in rows)
    print("\n--- Summary ---")
    print(f"Perfect cases     : {sum(r[1]['perfect'] for r in rows)}/{n}")
    print(f"Intent accuracy   : {sum(r[1]['intent_ok'] for r in rows) / n:.0%}")
    print(f"Reference accuracy: {sum(r[1]['reference_ok'] for r in rows) / n:.0%}")
    print(f"Line accuracy     : {sum(r[1]['line_acc'] for r in rows) / n:.0%}  (product + quantity + unit)")
    print(f"Flag accuracy     : {sum(r[1]['flags_ok'] for r in rows) / max(total_lines, 1):.0%}")
    print(f"Average time      : {sum(r[2] for r in rows) / n:.1f}s per case")
    return 0 if all(r[1]["perfect"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
