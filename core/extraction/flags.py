"""Confidence and flags for each order line.

A line with any flag sends the whole order to the wholesaler (status `needs_review`) before the quote is
sent to the customer (AGENTS.md section 3). So flags must catch real problems without crying wolf.
"""

from __future__ import annotations

from statistics import median

from contracts.models import Memory, OrderLine, PastOrder, Product

ANOMALY_FACTOR = 3.0  # chosen by Amine K.: flag when > 3x this customer's usual quantity
LOW_CONFIDENCE = 0.6


def usual_quantity(history: list[PastOrder], sku: str, unit: str | None) -> float | None:
    """Median quantity of this product in the customer's past orders (same unit), if ordered at least twice."""
    qs = [l.quantity for o in history for l in o.lines if l.sku == sku and (unit is None or l.unit == unit)]
    return median(qs) if len(qs) >= 2 else None


def finish_line(
    line: OrderLine,
    product: Product | None,
    match_score: float,
    memory: Memory,
    history: list[PastOrder],
    input_confidence: float = 1.0,
) -> OrderLine:
    """Fill in unit (when obvious), confidence and flags. Returns a new OrderLine."""
    flags: list[str] = []
    unit = line.unit

    if line.sku is None or product is None:
        flags.append("unknown_product")
    else:
        # "6 mozzarellas": product sold by the piece and no unit said -> pieces, no question needed
        if unit is None and line.quantity is not None and product.unit == "piece":
            unit = "piece"
        if line.quantity is not None and unit is None:
            flags.append("ambiguous_unit")

        stock = memory.stock(line.sku)
        if stock is not None and (stock <= 0 or (unit == product.unit and line.quantity and line.quantity > stock)):
            flags.append("out_of_stock")

        usual = usual_quantity(history, line.sku, unit)
        if usual and line.quantity and line.quantity > ANOMALY_FACTOR * usual:
            flags.append("quantity_anomaly")

    confidence = match_score * input_confidence
    if line.quantity is None:
        confidence *= 0.5
    if unit is None:
        confidence *= 0.7
    confidence = round(max(0.0, min(1.0, confidence)), 2)
    if confidence < LOW_CONFIDENCE and "unknown_product" not in flags:
        flags.append("low_confidence")

    return line.model_copy(update={"unit": unit, "confidence": confidence, "flags": flags})
