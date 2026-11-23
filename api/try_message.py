"""Run customer messages through the WHOLE chain, with the REAL Core (Gemini), and print every step.

Each run starts from a fresh copy of the starting data (data/fixtures/), in a temporary database, in
simulator mode: nothing is sent to WhatsApp, nothing touches api/app.db.

Usage (from api/):
  .venv\\Scripts\\python try_message.py "5 kg de saumon pour jeudi"
  .venv\\Scripts\\python try_message.py --phone +33622222222 "pour Bastille 3 kg de moules" "oui"
Several messages = one conversation, sent in order by the same customer.
"""

import argparse
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("messages", nargs="+", help="customer messages, in order")
    parser.add_argument("--phone", default="+33611111111", help="customer phone (default: C001 Le Petit Bistrot)")
    parser.add_argument("--retry-delay", type=float, default=None, help="seconds between AI retries (default 30)")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="try-"))
    os.environ["WHATSAPP_MODE"] = "simulator"
    import config

    config.WHATSAPP_MODE = "simulator"
    config.MEDIA_DIR = tmp / "media"
    import db
    import pipeline
    import seed
    import service
    from core.extraction import llm
    from sqlmodel import select
    from whatsapp import SimulatorClient, build_meta_payload

    db.init_engine(f"sqlite:///{(tmp / 'try.db').as_posix()}")
    client = SimulatorClient(config.MEDIA_DIR)

    # Capture what the Core returns, without changing it.
    captured = {}

    def spy(messages, memory):
        captured["result"] = pipeline._core_process(messages, memory)
        return captured["result"]

    pipeline.PROCESS = spy
    if args.retry_delay is not None:
        pipeline.RETRY_DELAY_SECONDS = args.retry_delay
    pipeline.SCHEDULE = lambda delay, fn: (print(f"  (waiting {delay}s before retry…)"), time.sleep(delay), fn())

    with db.get_session() as s:
        seed.seed_if_empty(s, config.SEED_DIR)
        customer = s.exec(select(db.CustomerRow).where(db.CustomerRow.phone == args.phone)).first()
        print(f"Customer: {customer.name + ' (' + customer.id + ')' if customer else 'UNKNOWN'} {args.phone}")
        print(f"Today in the test data: Monday 23/11/2026 · real clock: {datetime.now():%a %d/%m %H:%M}")

        for i, text in enumerate(args.messages, 1):
            print(f"\n{'=' * 72}\n[{i}] CUSTOMER WRITES: {text}")
            captured.clear()
            payload = build_meta_payload(args.phone, customer.name if customer else "", text=text)
            before = {m.id for m in s.exec(select(db.MessageRow))}
            rows = service.ingest_webhook(payload, s, client, config.MEDIA_DIR)
            t0 = time.time()
            orders = pipeline.handle_messages(s, client, rows)
            took = time.time() - t0

            r = captured.get("result")
            print(f"\n--- CORE (process() by Amine K.) · {took:.1f}s · model={llm.LAST_CALL.get('model')}"
                  f"{' (cached)' if llm.LAST_CALL.get('cached') else ''}"
                  f"{' · ERROR: ' + str(llm.LAST_CALL.get('error')) if llm.LAST_CALL.get('error') else ''}")
            if r:
                print(f"intent={r.intent} · language={r.language}"
                      f" · reference={r.reference.type + ':' + str(r.reference.value) if r.reference else '-'}")
                for o in r.orders:
                    print(f"  order: outlet={o.outlet or '-'} · delivery={o.delivery_date or '-'}")
                    for l in o.lines:
                        print(f"    - '{l.raw_text}' -> sku={l.sku} qty={l.quantity} unit={l.unit}"
                              f" conf={l.confidence:.2f} flags={l.flags or '-'}")
                for c in r.clarifications_needed:
                    print(f"  question: {c}")

            print("\n--- P1 (pipeline.py) ---")
            for row in rows:
                s.refresh(row)
                print(f"message status={row.processing_status} · attempts={row.attempts}"
                      f"{' · error: ' + row.processing_error if row.processing_error else ''}")
            if not orders:
                print("no order created or changed")
            for o in orders:
                s.refresh(o)
                print(f"order {o.id} · status={o.status} · v{o.quote_version} · customer={o.customer_id}"
                      f" · outlet={o.outlet or '-'} · delivery={o.delivery_date or '-'} · confidence={o.confidence}")
                for reason in o.review_reasons:
                    print(f"  review reason: {reason}")
            sent = [m for m in s.exec(select(db.MessageRow).where(db.MessageRow.direction == "out"))
                    if m.id not in before]
            for m in sent:
                print(f"\n--- SENT TO CUSTOMER (WhatsApp) ---\n{m.text}")
            if not sent:
                print("\n--- SENT TO CUSTOMER: nothing")


if __name__ == "__main__":
    main()
