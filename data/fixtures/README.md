# data/fixtures – fake business for tests and the demo (owner: C2)

Invented but realistic data. Every file loads into the models of `contracts/models.py`.
The Platform pair can build against it before the real database exists; P2 can reuse it in `data/seed/`.
"Today" in this world is **Monday 23 November 2026**.

| File | Content |
| --- | --- |
| `catalog.json` | 35 `Product`s: fish (supplier S-MAREE), meat (S-VIANDE), dairy (S-CREMERIE), fruit and veg (S-PRIMEUR). French + English names, aliases, selling unit, `conversions` (e.g. tomatoes: cagette = 6 kg, carton = 10 kg; mozzarella: carton = 12 pieces), price, shelf life |
| `customers.json` | 5 `Customer`s (below) |
| `history.json` | 21 `PastOrder`s: one confirmed order per customer per week for 4 weeks (26 Oct – 16 Nov), plus open quote `Q-1001` |
| `stock.json` | Stock per SKU, in the selling unit. `THO-ROU` (tuna) and `AVO-HAS` (avocados) are at 0, `CIT-JAU` (lemons) at 8 kg |
| `cases/*.json` | 18 test cases: `messages` (list of `InboundMessage`) + `expected` (`ExtractionResult`) |

## Customers

| Id | Name | Phone | Notes |
| --- | --- | --- | --- |
| C001 | Le Petit Bistrot | +33611111111 | Usually ~5 kg salmon, 3 kg vine tomatoes, 2 bunches parsley, 1 kg lemons. Delivered Mon/Thu |
| C002 | Brasserie des Halles | +33622222222 | Two outlets: **Bastille** (mussels, shrimp, salmon) and **Oberkampf** (rib-eye, cod, potatoes) |
| C003 | The Green Fork | +33633333333 | Orders in English: tomatoes, lemons, mozzarella, basil |
| C004 | Poissonnerie Marie | +33644444444 | Has open quote **Q-1001**: 10 kg salmon, 5 kg shrimp, 2 kg lemons |
| C005 | Chez Nadia | +33655555555 | New customer, no history |

## Test cases

| Case | What it tests | Expected intent / flags |
| --- | --- | --- |
| 01 | Simple French order with "pour jeudi" | `new_order`, delivery 26 Nov |
| 02 | Voice-note style text, fillers, "deux kilos et demi… non, trois" | keeps the correction (3 kg) |
| 03 | English order | `language: en` |
| 04 | French + English in one message | `language: mixed` |
| 05 | "truffes noires" (not in catalog) | `unknown_product`, `sku: null` |
| 06 | "5 de saumon" (no unit) | `ambiguous_unit` + clarification question |
| 07 | 50 kg salmon (usual ~5 kg) | `quantity_anomaly` |
| 08 | Bluefin tuna (stock 0) | `out_of_stock` |
| 09 | "Oui c'est parfait" with open quote | `confirm_quote`, reference `Q-1001` |
| 10 | "Non, 3 kg de crevettes pas 5, et ajoute…" | `modify_order`, full updated quote |
| 11 | "Annule tout" | `reject_quote`, no orders |
| 12 | "Comme la semaine dernière mais double les tomates" | `repeat_order`, reference `O-C001-4` |
| 13 | Three messages with corrections | one merged order |
| 14 | One message for Bastille and Oberkampf | two orders |
| 15 | New customer, no history | plain order, no anomaly possible |

When comparing a result to `expected`, check `intent`, `reference`, and per line `sku` + `quantity` + `unit`
+ the main flags. `raw_text`, `confidence`, `transcript` and the exact clarification wording can differ.

To regenerate or change: edit the JSON directly (keep SKUs consistent with `catalog.json`), then run
`pytest core/extraction`, which checks every case against the contract and the catalog.
