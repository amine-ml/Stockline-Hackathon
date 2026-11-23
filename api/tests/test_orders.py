"""Order lifecycle (AGENTS.md section 3) through the simulator, with the fake Core from conftest.py."""

BISTROT = "+33611111111"  # C001, no open quote in the fixtures


def say(client, text, phone=BISTROT):
    r = client.post("/simulator/send", data={"phone": phone, "text": text})
    assert r.status_code == 200, r.text


def conversation(client, phone=BISTROT):
    return client.get("/simulator/conversation", params={"phone": phone}).json()


def latest_order(client, customer_id="C001"):
    orders = [o for o in client.get("/api/orders", params={"customer_id": customer_id}).json() if o["id"].startswith("Q-")]
    assert orders, "no order created"
    return orders[0]


def test_clean_order_sends_a_priced_quote(client):
    say(client, "2 cagettes de tomates et 5 kg de saumon")
    order = latest_order(client)
    assert order["status"] == "quote_sent"
    assert [(l["sku"], l["quantity"], l["unit"]) for l in order["lines"]] == [("TOM-GRA", 2.0, "cagette"), ("SAU-FIL", 5.0, "kg")]
    quote = conversation(client)[-1]
    assert quote["direction"] == "out"
    # 2 cagettes = 12 kg × 3,40 € = 40,80 € ; 5 kg × 24,50 € = 122,50 € ; total 163,30 €
    assert "2 cagette(s) (12 kg)" in quote["text"] and "40,80 €" in quote["text"]
    assert "Total : 163,30 € HT" in quote["text"] and order["id"] in quote["text"]


def test_yes_confirms_the_open_quote(client):
    say(client, "5 kg de saumon")
    say(client, "oui")
    order = latest_order(client)
    assert order["status"] == "confirmed"
    assert "confirmée" in conversation(client)[-1]["text"]


def test_cancel_rejects_the_open_quote(client):
    say(client, "5 kg de saumon")
    say(client, "annule")
    assert latest_order(client)["status"] == "rejected"
    assert "annulée" in conversation(client)[-1]["text"]


def test_correction_sends_quote_version_2(client):
    say(client, "5 kg de saumon")
    first = latest_order(client)
    say(client, "plutot 3 kg de saumon")
    order = latest_order(client)
    assert order["id"] == first["id"] and order["quote_version"] == 2 and order["status"] == "quote_sent"
    assert order["lines"][0]["quantity"] == 3.0
    assert "(v2)" in conversation(client)[-1]["text"]


def test_flagged_order_waits_for_the_wholesaler(client):
    say(client, "50 kg de saumon !")
    order = latest_order(client)
    assert order["status"] == "needs_review"
    assert any("quantity_anomaly" in r for r in order["review_reasons"])
    assert [m["direction"] for m in conversation(client)] == ["in"]  # nothing sent to the customer


def test_wholesaler_approves_then_quote_is_sent(client):
    say(client, "50 kg de saumon !")
    order_id = latest_order(client)["id"]
    r = client.post(f"/api/orders/{order_id}/approve")
    assert r.status_code == 200 and r.json()["status"] == "quote_sent"
    assert conversation(client)[-1]["direction"] == "out"


def test_unknown_product_can_be_fixed_then_approved(client):
    say(client, "2 kg de truffe")
    order = latest_order(client)
    assert order["status"] == "needs_review"
    assert client.post(f"/api/orders/{order['id']}/approve").status_code == 409  # can't price an unknown product
    fixed = client.put(f"/api/orders/{order['id']}/lines", json=[{"sku": "SAU-FIL", "quantity": 2, "unit": "kg"}])
    assert fixed.status_code == 200 and fixed.json()["review_reasons"] == []
    assert client.post(f"/api/orders/{order['id']}/approve").json()["status"] == "quote_sent"


def test_wholesaler_rejects_without_messaging_the_customer(client):
    say(client, "50 kg de saumon !")
    order_id = latest_order(client)["id"]
    assert client.post(f"/api/orders/{order_id}/reject").json()["status"] == "rejected"
    assert [m["direction"] for m in conversation(client)] == ["in"]


def test_unknown_customer_goes_to_review(client):
    say(client, "5 kg de saumon", phone="+33699999999")
    orders = [o for o in client.get("/api/orders").json() if o["customer_id"] == "unknown:+33699999999"]
    assert orders and orders[0]["status"] == "needs_review"


def test_question_creates_no_order(client):
    say(client, "vous livrez le dimanche ?")
    assert not [o for o in client.get("/api/orders", params={"customer_id": "C001"}).json() if o["id"].startswith("Q-")]


def test_voice_note_without_transcript_waits_for_stt(client):
    r = client.post("/simulator/send", data={"phone": BISTROT}, files={"file": ("v.ogg", b"OggS", "audio/ogg")})
    assert r.status_code == 200
    assert not [o for o in client.get("/api/orders", params={"customer_id": "C001"}).json() if o["id"].startswith("Q-")]
