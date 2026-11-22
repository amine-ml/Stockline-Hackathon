"""Calling the LLM. One function, several providers and models, with a disk cache.

LLM_PROVIDER (from the environment / .env):
- gemini (default, chosen by Amine K.): Google AI Studio free tier, needs GEMINI_API_KEY.
- groq: needs GROQ_API_KEY.
- ollama: local, OLLAMA_URL (default http://localhost:11434).
- replay: no network. Returns recorded answers from core/extraction/replay/ (tests + offline demo).

LLM_MODEL can be ONE model or a comma-separated FALLBACK LIST, tried in order:
    LLM_MODEL=gemini-3.5-flash-lite,gemini-3.7-flash,gemini-3.8-flash
If a model is overloaded (503), out of quota (429) or unknown (404), the next one is used for that request.
Default for gemini: the list above (lite first: fastest, biggest free quota, 15/15 on our cases).
Free-tier quotas are per model, so the fallbacks also multiply the requests available per day.

Retries (to keep quota use predictable: at most 2 requests per model per message):
- daily quota reached (429 "per day") or model not found (404) -> no retry, next model straight away
- overloaded / per-minute limit / network -> next model; the LAST model gets one retry after a short wait
- bad JSON from the model -> one retry on the same model, then next model
- invalid / missing API key -> stop immediately (every model would fail the same way)
Google's library's own hidden retries are turned off.

After each call, `LAST_CALL` says which model answered or why everything failed (used by the eval).
Answers are cached in core/extraction/.cache/ (git-ignored); LLM_CACHE=0 forces fresh calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from pydantic import BaseModel, ValidationError

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache"
REPLAY = HERE / "replay"

DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite,gemini-3.7-flash,gemini-3.8-flash",
    "groq": "llama-3.3-70b-versatile",
    "ollama": "qwen2.5:7b",
    "replay": "-",
}

# What happened during the last ask(): {"provider", "model" (that answered or None), "cached", "error", "tried"}
LAST_CALL: dict = {}


class LLMError(RuntimeError):
    """No model could answer. The message says why, model by model."""


class _Fatal(Exception):
    """Configuration problem (missing / invalid key, missing library): stop, don't try other models."""


# ---------- configuration ----------


def replay_key(messages_text: list[str]) -> str:
    joined = "\n".join(t.strip().lower() for t in messages_text)
    return hashlib.sha256(joined.encode()).hexdigest()[:16]


def settings() -> tuple[str, list[str]]:
    """(provider, [models in fallback order]) from LLM_PROVIDER / LLM_MODEL."""
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider not in DEFAULT_MODELS:
        raise LLMError(f"unknown LLM_PROVIDER={provider!r} (use gemini, groq, ollama or replay)")
    raw = os.getenv("LLM_MODEL") or DEFAULT_MODELS[provider]
    models = [m.strip().removeprefix("models/") for m in raw.split(",") if m.strip()]
    return provider, models


# ---------- providers: each returns the raw JSON text ----------


def _gemini(prompt: str, schema: type[BaseModel], model: str) -> str:
    try:
        from google import genai
        from google.genai import types
    except ImportError as e:
        raise _Fatal("google-genai is not installed: pip install -r core/extraction/requirements.txt") from e

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise _Fatal("GEMINI_API_KEY is not set (get one free at https://aistudio.google.com)")
    client = genai.Client(
        api_key=key,
        # attempts=1: no hidden retries inside Google's library, we decide here
        http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1), timeout=60_000),
    )
    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    if not resp.text:
        raise ValueError("empty answer (the model may have spent its whole budget thinking)")
    return resp.text


def _groq(prompt: str, schema: type[BaseModel], model: str) -> str:
    try:
        from groq import Groq
    except ImportError as e:
        raise _Fatal("groq is not installed: pip install groq") from e
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise _Fatal("GROQ_API_KEY is not set (get one free at https://console.groq.com)")
    client = Groq(api_key=key, max_retries=0)
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "Answer with JSON only, following this JSON schema:\n"
             + json.dumps(schema.model_json_schema())},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content


def _ollama(prompt: str, schema: type[BaseModel], model: str) -> str:
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/chat"
    body = {
        "model": model,
        "stream": False,
        "format": schema.model_json_schema(),
        "options": {"temperature": 0},
        "messages": [{"role": "user", "content": prompt}],
    }
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["message"]["content"]


PROVIDERS = {"gemini": _gemini, "groq": _groq, "ollama": _ollama}


# ---------- error classification ----------


def classify(error: Exception) -> tuple[str, str]:
    """(kind, short human message). kind: daily_quota, not_found, busy, bad_answer, fatal, other."""
    if isinstance(error, _Fatal):
        return "fatal", str(error)
    if isinstance(error, (ValidationError, ValueError, json.JSONDecodeError)):
        return "bad_answer", f"answer not in the expected format ({str(error).splitlines()[0][:100]})"
    code = getattr(error, "code", None) or getattr(error, "status_code", None)
    if isinstance(error, urllib.error.HTTPError):
        code = error.code
    try:
        code = int(code)
    except (TypeError, ValueError):
        code = None
    text = str(error)
    low = text.lower()
    if code == 429 or "resource_exhausted" in low or "rate limit" in low:
        if "per day" in low or "perday" in low or "daily" in low:
            return "daily_quota", "429 daily free-tier limit reached for this model (resets after midnight Pacific time)"
        return "busy", "429 too many requests per minute"
    if code == 404 or "not_found" in low or "not found" in low:
        return "not_found", "404 model not found for this API key (check the name with models.list())"
    if code in (401, 403) or "api key not valid" in low or "permission_denied" in low or "invalid api key" in low:
        return "fatal", f"{code or ''} API key rejected: check the key".strip()
    if code in (500, 502, 503, 504) or "unavailable" in low or "overloaded" in low or "high demand" in low:
        return "busy", f"{code or ''} model overloaded, try again later".strip()
    if isinstance(error, (TimeoutError, ConnectionError, urllib.error.URLError)) or "timeout" in low or "timed out" in low:
        return "busy", "network problem / timeout"
    return "other", f"{type(error).__name__}: {text.splitlines()[0][:120] if text else ''}"


# ---------- main entry ----------


def _cache_file(provider: str, model: str, prompt: str) -> Path:
    return CACHE / (hashlib.sha256(f"{provider}|{model}|{prompt}".encode()).hexdigest()[:24] + ".json")


def ask(prompt: str, schema: type[BaseModel], replay_id: str | None = None) -> BaseModel:
    """Send the prompt, return the answer parsed into `schema`, trying the fallback models in order.

    Raises LLMError (with the reason for every model tried) if none could answer.
    """
    LAST_CALL.clear()
    LAST_CALL.update(provider=os.getenv("LLM_PROVIDER", "gemini").lower(), model=None, cached=False,
                     error=None, tried=[])
    try:
        provider, models = settings()
    except LLMError as e:
        LAST_CALL["error"] = str(e)
        raise

    if provider == "replay":
        path = REPLAY / f"{replay_id or ''}.json"
        if not path.exists():
            LAST_CALL["error"] = f"no recorded answer for these messages (replay key {replay_id})"
            raise LLMError(LAST_CALL["error"] + "; use a real LLM_PROVIDER")
        LAST_CALL["model"] = "replay"
        return schema.model_validate_json(path.read_text(encoding="utf-8"))

    use_cache = os.getenv("LLM_CACHE", "1") != "0"
    if use_cache:
        for model in models:
            f = _cache_file(provider, model, prompt)
            if f.exists():
                LAST_CALL.update(model=model, cached=True)
                return schema.model_validate_json(f.read_text(encoding="utf-8"))

    call = PROVIDERS[provider]
    reasons: list[str] = []
    for i, model in enumerate(models):
        is_last = i == len(models) - 1
        attempt = 0
        while True:
            attempt += 1
            LAST_CALL["tried"].append(model)
            try:
                result = schema.model_validate_json(call(prompt, schema, model))
            except Exception as e:  # noqa: BLE001 – every failure is classified below
                kind, msg = classify(e)
                if kind == "fatal":
                    LAST_CALL["error"] = f"{provider}: {msg}"
                    raise LLMError(LAST_CALL["error"]) from e
                retry = attempt == 1 and (kind == "bad_answer" or (kind in ("busy", "other") and is_last))
                if retry:
                    time.sleep(2)
                    continue
                reasons.append(f"{model}: {msg}")
                break
            if use_cache:
                CACHE.mkdir(exist_ok=True)
                _cache_file(provider, model, prompt).write_text(result.model_dump_json(indent=2), encoding="utf-8")
            LAST_CALL["model"] = model
            return result

    LAST_CALL["error"] = "; ".join(reasons)
    raise LLMError(f"no model could answer – {LAST_CALL['error']}")
