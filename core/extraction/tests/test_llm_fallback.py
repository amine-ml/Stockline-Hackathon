"""LLM fallback and error handling, with fake providers (no network)."""

import pytest

from core.extraction import llm
from core.extraction.prompt import LlmAnswer

GOOD = '{"language": "fr", "intent": "question", "orders": []}'


class FakeAPIError(Exception):
    def __init__(self, code, message):
        super().__init__(f"{code} {message}")
        self.code = code


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """Install a fake 'gemini' provider driven by a dict model -> list of outcomes (str answer or exception)."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", "m1,m2,m3")
    monkeypatch.setattr(llm, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    calls = []

    def install(plan):
        def provider(prompt, schema, model):
            calls.append(model)
            outcome = plan[model].pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        monkeypatch.setitem(llm.PROVIDERS, "gemini", provider)
        return calls

    return install


def test_settings_reads_a_fallback_list(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", " models/a , b,c ")
    assert llm.settings() == ("gemini", ["a", "b", "c"])
    monkeypatch.delenv("LLM_MODEL")
    assert llm.settings()[1][0] == "gemini-3.5-flash-lite"


@pytest.mark.parametrize(
    "error, kind",
    [
        (FakeAPIError(429, "RESOURCE_EXHAUSTED Generate content requests per day limit exceeded"), "daily_quota"),
        (FakeAPIError(429, "RESOURCE_EXHAUSTED per minute"), "busy"),
        (FakeAPIError(503, "UNAVAILABLE This model is currently experiencing high demand"), "busy"),
        (FakeAPIError(404, "NOT_FOUND models/x is not found"), "not_found"),
        (FakeAPIError(400, "API key not valid. Please pass a valid API key."), "fatal"),
        (ValueError("empty answer"), "bad_answer"),
    ],
)
def test_classify(error, kind):
    assert llm.classify(error)[0] == kind


def test_first_model_answers(fake):
    calls = fake({"m1": [GOOD]})
    assert llm.ask("p", LlmAnswer).intent == "question"
    assert calls == ["m1"] and llm.LAST_CALL["model"] == "m1"


def test_daily_quota_and_overload_go_to_next_model_without_retry(fake):
    calls = fake({
        "m1": [FakeAPIError(429, "RESOURCE_EXHAUSTED requests per day limit")],
        "m2": [FakeAPIError(503, "UNAVAILABLE high demand")],
        "m3": [GOOD],
    })
    llm.ask("p", LlmAnswer)
    assert calls == ["m1", "m2", "m3"] and llm.LAST_CALL["model"] == "m3"


def test_last_model_gets_one_retry_when_busy(fake):
    calls = fake({"m1": [FakeAPIError(404, "NOT_FOUND")], "m2": [FakeAPIError(404, "NOT_FOUND")],
                  "m3": [FakeAPIError(503, "UNAVAILABLE"), GOOD]})
    llm.ask("p", LlmAnswer)
    assert calls == ["m1", "m2", "m3", "m3"]


def test_bad_json_retries_same_model_once(fake):
    calls = fake({"m1": ['{"not": "valid"}', GOOD]})
    llm.ask("p", LlmAnswer)
    assert calls == ["m1", "m1"]


def test_bad_key_stops_immediately(fake):
    calls = fake({"m1": [FakeAPIError(400, "API key not valid")], "m2": [GOOD], "m3": [GOOD]})
    with pytest.raises(llm.LLMError, match="key"):
        llm.ask("p", LlmAnswer)
    assert calls == ["m1"]


def test_all_models_fail_gives_every_reason(fake):
    calls = fake({"m1": [FakeAPIError(429, "per day")], "m2": [FakeAPIError(404, "not found")],
                  "m3": [FakeAPIError(503, "UNAVAILABLE"), FakeAPIError(503, "UNAVAILABLE")]})
    with pytest.raises(llm.LLMError) as e:
        llm.ask("p", LlmAnswer)
    msg = str(e.value)
    assert "m1: 429 daily" in msg and "m2: 404" in msg and "m3: 503" in msg
    assert calls == ["m1", "m2", "m3", "m3"]  # at most 2 requests on the last model, 1 on the others


def test_cache_is_used_for_any_model_of_the_list(fake):
    calls = fake({"m1": [FakeAPIError(503, "UNAVAILABLE")], "m2": [GOOD]})
    llm.ask("p", LlmAnswer)
    calls.clear()
    llm.ask("p", LlmAnswer)  # second time: from cache, no call at all
    assert calls == [] and llm.LAST_CALL["cached"] and llm.LAST_CALL["model"] == "m2"
