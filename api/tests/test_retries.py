"""When the AI (Gemini) can't answer: 3 retries 30 s apart, customer kept informed, wholesaler alerted."""

import pipeline

BISTROT = "+33611111111"
OVERLOADED = "gemini-3.5-flash-lite: 503 model overloaded, try again later"


def failing_for(n_failures, monkeypatch):
    """The fake AI fails n times, then works."""
    calls = {"n": 0}

    def error():
        return OVERLOADED if calls["n"] <= n_failures else None

    real = pipeline.PROCESS

    def process(messages, memory):
        calls["n"] += 1
        return real(messages, memory)

    monkeypatch.setattr(pipeline, "PROCESS", process)
    monkeypatch.setattr(pipeline, "CORE_ERROR", error)
    return calls


def outgoing(client):
    conv = client.get("/simulator/conversation", params={"phone": BISTROT}).json()
    return [m["text"] for m in conv if m["direction"] == "out"]


def incoming(client):
    return [m for m in client.get("/api/messages", params={"phone": BISTROT}).json() if m["direction"] == "in"]


def test_works_on_second_try(client, monkeypatch):
    calls = failing_for(1, monkeypatch)
    client.post("/simulator/send", data={"phone": BISTROT, "text": "5 kg de saumon"})
    assert calls["n"] == 2
    texts = outgoing(client)
    assert texts[0].startswith("Bien reçu ✅ Petit souci technique")  # customer informed at once
    assert texts[1].startswith("*Devis Q-")  # then the real quote
    m = incoming(client)[0]
    assert m["processing_status"] == "done" and m["attempts"] == 2


def test_gives_up_after_three_retries_and_alerts(client, monkeypatch):
    calls = failing_for(99, monkeypatch)
    client.post("/simulator/send", data={"phone": BISTROT, "text": "5 kg de saumon"})
    assert calls["n"] == 4  # first try + 3 retries
    texts = outgoing(client)
    assert len(texts) == 2 and "Petit souci technique" in texts[0] and "manuellement" in texts[1]
    alerts = client.get("/api/alerts").json()
    assert len(alerts["unprocessed_messages"]) == 1
    err = alerts["unprocessed_messages"][0]["processing_error"]
    assert "Gemini is overloaded" in err and "attempt 4" in err
    assert not [o for o in client.get("/api/orders", params={"customer_id": "C001"}).json() if o["id"].startswith("Q-")]


def test_last_retry_uses_groq_when_a_key_is_set(client, monkeypatch):
    seen = []
    monkeypatch.setenv("GROQ_API_KEY", "test")
    real = pipeline.PROCESS

    def process(messages, memory):
        import os

        seen.append(os.environ.get("LLM_PROVIDER", "gemini"))
        return real(messages, memory)

    monkeypatch.setattr(pipeline, "PROCESS", process)
    monkeypatch.setattr(pipeline, "CORE_ERROR", lambda: OVERLOADED if len(seen) < 4 else None)
    client.post("/simulator/send", data={"phone": BISTROT, "text": "5 kg de saumon"})
    assert seen == ["gemini", "gemini", "gemini", "groq"]
    import os

    assert os.environ.get("LLM_PROVIDER", "gemini") != "groq"  # setting restored afterwards


def test_error_explanations():
    assert pipeline.explain_ai_error("503 model overloaded").startswith("Gemini is overloaded")
    assert pipeline.explain_ai_error("429 quota per day").startswith("Gemini quota")
    assert pipeline.explain_ai_error("GEMINI_API_KEY is not set").startswith("Gemini API key")
