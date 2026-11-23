"""What we ask the LLM, and the shape of its answer.

The LLM reads the messages and the business context, and answers with `LlmAnswer`: the intent, which
past order / quote is meant, and for each line the words said + quantity + unit + a *suggested* sku.
process.py then checks every suggestion with the matcher and computes flags itself.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from contracts.models import Customer, InboundMessage, PastOrder, Product, Unit

from .matcher import normalise

# ---------- the answer we want from the LLM ----------


class LlmLine(BaseModel):
    product_words: str  # the product as the customer said it, e.g. "tomates grappe"
    sku_hint: str | None = None  # suggested code from the catalog list, or null if unsure / not listed
    quantity: float | None = None
    unit: Unit | None = None  # null when the customer gave no unit ("5 de saumon")
    notes: str | None = None  # preparation etc. ("écaillé et vidé")
    raw_text: str = ""  # the exact piece of the message for this line


class LlmOrder(BaseModel):
    outlet: str | None = None
    delivery_date: str | None = None  # YYYY-MM-DD, only if the customer said a day
    lines: list[LlmLine]


class LlmAnswer(BaseModel):
    language: Literal["fr", "en", "mixed"]
    intent: Literal["new_order", "modify_order", "repeat_order", "confirm_quote", "reject_quote", "question"]
    reference_type: Literal["last_week", "order_id", "usual", "open_quote"] | None = None
    reference_value: str | None = None  # order / quote id when known
    orders: list[LlmOrder]
    clarifications_needed: list[str] = []


# ---------- building the prompt ----------

DAYS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MAX_PRODUCTS = 60  # keep the prompt small for the free tier


def _product_line(p: Product) -> str:
    aliases = f" (aussi: {', '.join(p.aliases)})" if p.aliases else ""
    packs = f" ; {', '.join(f'{u} = {q:g} {p.unit}' for u, q in p.conversions.items())}" if p.conversions else ""
    return f"- {p.sku}: {p.name_fr} / {p.name_en}{aliases} – vendu au {p.unit}{packs}"


def relevant_products(catalog: list[Product], text: str, usual_skus: set[str]) -> list[Product]:
    """Whole catalog if small; otherwise products sharing a word with the messages + the usual ones."""
    if len(catalog) <= MAX_PRODUCTS:
        return catalog
    words = set(normalise(text).split())
    keep = [p for p in catalog if p.sku in usual_skus or words & set(normalise(" ".join([p.name_fr, p.name_en, *p.aliases])).split())]
    return keep[:MAX_PRODUCTS]


def _order_block(o: PastOrder, names: dict[str, str]) -> str:
    lines = ", ".join(f"{l.quantity:g} {l.unit} {names.get(l.sku, l.sku)} [{l.sku}]" for l in o.lines)
    where = f", établissement {o.outlet}" if o.outlet else ""
    return f"- {o.id} (livraison {o.delivery_date}{where}): {lines}"


def build_prompt(
    messages: list[InboundMessage],
    customer: Customer | None,
    history: list[PastOrder],
    open_quotes: list[PastOrder],
    catalog: list[Product],
) -> str:
    msgs = sorted(messages, key=lambda m: m.received_at)
    now: datetime = msgs[-1].received_at
    text = " ".join(m.text or "" for m in msgs)
    usual = {l.sku for o in history for l in o.lines}
    products = relevant_products(catalog, text, usual)
    names = {p.sku: p.name_fr for p in catalog}

    parts = [
        "Tu es l'assistant de prise de commande d'un grossiste alimentaire (poisson, viande, crèmerie, fruits et légumes).",
        "Un client restaurateur a envoyé un ou plusieurs messages WhatsApp (français, anglais ou mélangés, souvent "
        "transcrits depuis un vocal donc avec des hésitations). Comprends ce qu'il veut et réponds en JSON.",
        "",
        f"Date et heure actuelles : {DAYS_FR[now.weekday()]} {now:%Y-%m-%d %H:%M}.",
    ]
    if customer:
        outlets = f" Établissements : {', '.join(customer.outlets)}." if customer.outlets else ""
        parts.append(f"Client : {customer.name} (id {customer.id}).{outlets}")
    else:
        parts.append("Client : inconnu (numéro non enregistré).")

    parts += ["", "Catalogue (code: nom FR / nom EN – unité de vente) :", *map(_product_line, products)]
    if history:
        parts += ["", "Dernières commandes de ce client (la plus récente en premier) :",
                  *[_order_block(o, names) for o in history[:4]]]
    if open_quotes:
        parts += ["", "Devis envoyé au client, en attente de sa réponse :",
                  *[_order_block(q, names) for q in open_quotes[:1]]]

    parts += ["", "Messages du client, dans l'ordre :"]
    for m in msgs:
        parts.append(f'[{m.received_at:%H:%M}] "{m.text}"')

    parts += [
        "",
        "Règles :",
        "- intent : new_order (nouvelle commande) ; repeat_order (\"comme la semaine dernière\", \"comme d'habitude\", "
        "\"même chose que la commande X\") ; confirm_quote / reject_quote / modify_order quand il répond au devis en "
        "attente (\"oui\", \"annule\", \"non, 3 kg pas 5\") ; question s'il ne commande rien.",
        "- reference_type / reference_value : open_quote + id du devis s'il répond au devis ; last_week, usual ou "
        "order_id + id de la commande reprise pour repeat_order ; sinon null.",
        "- Plusieurs messages = une seule commande : applique les corrections dans l'ordre (\"non attends, 3 kg\", "
        "\"annule le saumon\") et ne garde que le résultat final.",
        "- Pour repeat_order et modify_order : renvoie la commande COMPLÈTE après modification (toutes les lignes, "
        "pas seulement celles qui changent). Pour confirm_quote et reject_quote : orders = [].",
        "- Une commande par établissement si le client en cite plusieurs (outlet = nom exact de l'établissement).",
        "- product_words : le produit avec les mots du client. sku_hint : le code du catalogue qui correspond, "
        "ou null si tu n'es pas sûr ou si le produit n'est pas au catalogue. N'invente jamais de code.",
        "- quantity en nombre (\"deux kilos et demi\" = 2.5). unit parmi kg, g, piece, colis, cagette, carton, "
        "botte, douzaine, litre ; \"kilos\" = kg, \"bunch\"/\"bottes\" = botte, \"boxes\" = carton, "
        "\"crates\" = cagette. Garde l'unité dite par le client (\"2 cagettes\" = quantity 2, unit cagette : "
        "ne convertis pas en kg). Si le client ne dit pas d'unité, unit = null (ne devine pas).",
        "- delivery_date : seulement si le client donne un jour (\"jeudi\", \"demain\") ; sinon null.",
        "- clarifications_needed : questions courtes à poser au client, dans sa langue, si quelque chose est "
        "ambigu (unité manquante, produit inconnu). Sinon [].",
        "- language : fr, en, ou mixed si les deux langues sont utilisées.",
    ]
    return "\n".join(parts)
