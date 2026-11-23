"""Confidence and flags for each order line.

A line with any flag sends the whole order to the wholesaler (status `needs_review`) before the quote is
sent to the customer (AGENTS.md section 3). So flags must catch real problems without crying wolf.

Units: customers order in packagings ("2 cagettes") while stock and history are compared in the product's
selling unit (kg, piece…). `to_selling_unit()` converts using `Product.conversions` from the contract, plus
universal ones (g -> kg, douzaine -> piece). Decided by Amine K.: a unit we can't convert is flagged
`ambiguous_unit` (the wholesaler checks), rather than letting a quote out that nobody can price or check.
"""

from __future__ import annotations

from statistics import median

from contracts.models import Memory, OrderLine, PastOrder, Product

ANOMALY_FACTOR = 3.0  # chosen by Amine K.: flag when > 3x this customer's usual quantity
LOW_CONFIDENCE = 0.6

# Conversions true for every product: (customer unit, selling unit) -> factor
UNIVERSAL = {("g", "kg"): 0.001, ("douzaine", "piece"): 12.0}


def to_selling_unit(product: Product, quantity: float | None, unit: str | None) -> float | None:
    """Quantity expressed in the product's selling unit, or None if it can't be converted.

    2 cagettes of tomatoes (sold per kg, cagette = 6 kg) -> 12.0
    """
    if quantity is None or unit is None:
        return None
    if unit == product.unit:
        return quantity
    if unit in product.conversions:
        return quantity * product.conversions[unit]
    if (unit, product.unit) in UNIVERSAL:
        return quantity * UNIVERSAL[(unit, product.unit)]
    return None


def usual_quantity(history: list[PastOrder], product: Product) -> float | None:
    """Median quantity of this product in the customer's past orders, in its selling unit.

    Past lines in another unit are converted first; lines that can't be converted are ignored.
    Needs at least two past orders of the product.
    """
    qs = []
    for o in history:
        for l in o.lines:
            if l.sku == product.sku:
                q = to_selling_unit(product, l.quantity, l.unit)
                if q is not None:
                    qs.append(q)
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

        qty = to_selling_unit(product, line.quantity, unit)  # None if missing or not convertible
        if line.quantity is not None and qty is None:
            # no unit ("5 de saumon") or a unit we can't convert ("1 carton de saumon")
            flags.append("ambiguous_unit")

        stock = memory.stock(line.sku)
        if stock is not None and (stock <= 0 or (qty is not None and qty > stock)):
            flags.append("out_of_stock")

        usual = usual_quantity(history, product)
        if usual and qty and qty > ANOMALY_FACTOR * usual:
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
