"""process(): the Core pair's entry point (contracts/models.py: ProcessFn).

messages + memory  ->  LLM reads them (prompt.py, llm.py)
                   ->  each line: suggested sku checked by the matcher (matcher.py)
                   ->  confidence + flags (flags.py)
                   ->  ExtractionResult, validated by the contract's pydantic models
"""

from __future__ import annotations

from datetime import date

from contracts.models import (
    ExtractionResult,
    InboundMessage,
    Memory,
    Order,
    OrderLine,
    PastOrder,
    Reference,
)

from . import llm
from .flags import finish_line
from .matcher import Matcher
from .prompt import LlmAnswer, build_prompt


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _quote_as_order(quote: PastOrder, names: dict[str, str]) -> Order:
    """The open quote, unchanged (for confirm_quote)."""
    return Order(
        outlet=quote.outlet,
        delivery_date=quote.delivery_date,
        lines=[
            OrderLine(raw_text=f"{l.quantity:g} {l.unit} {names.get(l.sku, l.sku)}", sku=l.sku,
                      quantity=l.quantity, unit=l.unit, confidence=1.0)
            for l in quote.lines
        ],
    )


def _fallback(messages: list[InboundMessage], transcript: str, reason: str) -> ExtractionResult:
    """Never crash: give the Platform something it can show to the wholesaler."""
    return ExtractionResult(
        language="fr",
        transcript=transcript,
        intent="question",
        orders=[],
        clarifications_needed=[f"Message non compris automatiquement ({reason}). À vérifier à la main."],
        source_message_ids=[m.id for m in messages],
    )


def process(messages: list[InboundMessage], memory: Memory, input_confidence: float = 1.0) -> ExtractionResult:
    """Turn the customer's message(s) into orders.

    `input_confidence`: how sure C1's transcription is (0..1); lowers line confidence for bad audio.
    """
    if not messages:
        raise ValueError("process() needs at least one message")
    msgs = sorted(messages, key=lambda m: m.received_at)
    transcript = " ".join((m.text or "").strip() for m in msgs).strip()

    customer = memory.customer_by_phone(msgs[0].sender_phone)
    history = memory.order_history(customer.id) if customer else []
    quotes = memory.open_quotes(customer.id) if customer else []
    catalog = memory.catalog()
    names = {p.sku: p.name_fr for p in catalog}
    products = {p.sku: p for p in catalog}
    usual = {l.sku for o in history for l in o.lines}

    prompt = build_prompt(msgs, customer, history, quotes, catalog)
    try:
        answer: LlmAnswer = llm.ask(prompt, LlmAnswer, replay_id=llm.replay_key([m.text or "" for m in msgs]))
    except llm.LLMError as e:
        return _fallback(msgs, transcript, str(e)[:120])

    # ----- which past order / quote is this about? -----
    reference = None
    if answer.intent in ("confirm_quote", "reject_quote", "modify_order") and quotes:
        quote_id = answer.reference_value if any(q.id == answer.reference_value for q in quotes) else quotes[0].id
        reference = Reference(type="open_quote", value=quote_id)
    elif answer.reference_type:
        value = answer.reference_value
        if answer.reference_type in ("last_week", "usual") and history and not any(o.id == value for o in history):
            value = history[0].id
        reference = Reference(type=answer.reference_type, value=value)

    # ----- orders -----
    if answer.intent == "reject_quote":
        orders: list[Order] = []
    elif answer.intent == "confirm_quote" and reference and reference.type == "open_quote":
        quote = next(q for q in quotes if q.id == reference.value)
        orders = [_quote_as_order(quote, names)]
    else:
        quote = next((q for q in quotes if reference and q.id == reference.value), None)
        orders = []
        for o in answer.orders:
            lines = []
            for l in o.lines:
                m = matcher_for(catalog).match(l.product_words or l.raw_text, l.sku_hint, usual)
                line = OrderLine(raw_text=l.raw_text or l.product_words, sku=m.sku, quantity=l.quantity,
                                 unit=l.unit, notes=l.notes, confidence=1.0)
                lines.append(finish_line(line, products.get(m.sku) if m.sku else None, m.score, memory,
                                         history, input_confidence))
            if not lines:
                continue
            outlet = o.outlet
            if customer and customer.outlets and outlet:
                outlet = next((x for x in customer.outlets if x.lower() == outlet.lower()), outlet)
            delivery = _date(o.delivery_date) or (quote.delivery_date if quote else None)
            orders.append(Order(outlet=outlet, delivery_date=delivery, lines=lines))

    return ExtractionResult(
        language=answer.language,
        transcript=transcript,
        intent=answer.intent,
        reference=reference,
        orders=orders,
        clarifications_needed=answer.clarifications_needed,
        source_message_ids=[m.id for m in msgs],
    )


_MATCHERS: dict[int, Matcher] = {}


def matcher_for(catalog) -> Matcher:
    """Build the matcher once per catalog (it pre-normalises every product name)."""
    key = hash(tuple(p.sku for p in catalog))
    if key not in _MATCHERS:
        _MATCHERS[key] = Matcher(catalog)
    return _MATCHERS[key]
