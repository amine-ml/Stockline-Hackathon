"""Price an order and write the quote message sent to the customer on WhatsApp.

Simple text version so the pipeline works end to end; P2 owns the final quote layout (AGENTS.md section 2)
and can replace format_quote() without touching the rest.
"""

from dataclasses import dataclass

from db import CustomerRow, OrderLineRow, OrderRow, ProductRow

UNIT_FR = {"kg": "kg", "g": "g", "piece": "pièce(s)", "colis": "colis", "cagette": "cagette(s)",
           "carton": "carton(s)", "botte": "botte(s)", "douzaine": "douzaine(s)", "litre": "litre(s)"}
UNIT_EN = {"kg": "kg", "g": "g", "piece": "piece(s)", "colis": "parcel(s)", "cagette": "crate(s)",
           "carton": "box(es)", "botte": "bunch(es)", "douzaine": "dozen", "litre": "litre(s)"}


@dataclass
class PricedLine:
    name: str
    quantity: float
    unit: str
    selling_quantity: float  # in the product's selling unit (e.g. kg)
    selling_unit: str
    unit_price: float
    total: float


def price_line(line: OrderLineRow, product: ProductRow | None, english: bool = False) -> PricedLine | None:
    """None when the line can't be priced (unknown product, no price, unit we can't convert)."""
    if product is None or product.price is None or line.quantity is None or not line.unit:
        return None
    if line.unit == product.unit:
        selling_qty = line.quantity
    elif line.unit in (product.conversions or {}):
        selling_qty = line.quantity * product.conversions[line.unit]
    elif line.unit == "g" and product.unit == "kg":
        selling_qty = line.quantity / 1000
    else:
        return None
    return PricedLine(
        name=product.name_en if english else product.name_fr,
        quantity=line.quantity,
        unit=line.unit,
        selling_quantity=selling_qty,
        selling_unit=product.unit,
        unit_price=product.price,
        total=round(selling_qty * product.price, 2),
    )


def _num(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",") + " €"


def format_quote(order: OrderRow, customer: CustomerRow | None, priced: list[PricedLine]) -> str:
    english = customer is not None and customer.language == "en"
    units = UNIT_EN if english else UNIT_FR
    title = "Quote" if english else "Devis"
    head = f"*{title} {order.id}*" + (f" (v{order.quote_version})" if order.quote_version > 1 else "")
    lines = [head + (f" · {customer.name}" if customer else "")]
    if order.outlet:
        lines.append(("Site: " if english else "Site : ") + order.outlet)
    if order.delivery_date:
        d = order.delivery_date.strftime("%d/%m")
        lines.append(("Delivery: " if english else "Livraison : ") + d)
    lines.append("")
    for p in priced:
        qty = f"{_num(p.quantity)} {units.get(p.unit, p.unit)}"
        if p.unit != p.selling_unit:
            qty += f" ({_num(p.selling_quantity)} {p.selling_unit})"
        lines.append(f"• {p.name} : {qty} × {_eur(p.unit_price)}/{p.selling_unit} = {_eur(p.total)}")
    total = sum(p.total for p in priced)
    lines.append("")
    lines.append(f"*Total : {_eur(total)} HT*" if not english else f"*Total: {_eur(total)} excl. VAT*")
    lines.append(
        "Reply *YES* to confirm, or just tell us what to change."
        if english
        else "Répondez *OUI* pour confirmer, ou dites-nous simplement quoi changer."
    )
    return "\n".join(lines)


def confirmation_text(order: OrderRow, customer: CustomerRow | None) -> str:
    if customer is not None and customer.language == "en":
        return f"✅ Order {order.id} confirmed. Thank you!"
    return f"✅ Commande {order.id} confirmée. Merci !"


def cancellation_text(order: OrderRow, customer: CustomerRow | None) -> str:
    if customer is not None and customer.language == "en":
        return f"Order {order.id} cancelled."
    return f"Commande {order.id} annulée."
