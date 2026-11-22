"""Calling the LLM. One function, several providers, with a disk cache.

LLM_PROVIDER (from .env):
- gemini (default, chosen by Amine K.): Google AI Studio free tier, needs GEMINI_API_KEY.
  LLM_MODEL defaults to "gemini-flash-latest" (Google's alias for the current Flash model); set an exact
  model name from AI Studio if you prefer.
- groq: needs GROQ_API_KEY, LLM_MODEL defaults to "llama-3.3-70b-versatile".
- ollama: local, OLLAMA_URL (default http://localhost:11434), LLM_MODEL defaults to "qwen2.5:7b".
- replay: no network. Returns recorded answers from core/extraction/replay/ (tests + offline demo).

Answers are cached in core/extraction/.cache/ (git-ignored) so re-running the eval doesn't spend the
free-tier quota. Delete the folder or set LLM_CACHE=0 to force fresh calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache"
REPLAY = HERE / "replay"


class LLMError(RuntimeError):
    pass


def replay_key(messages_text: list[str]) -> str:
    joined = "\n".join(t.strip().lower() for t in messages_text)
    return hashlib.sha256(joined.encode()).hexdigest()[:16]


def _provider() -> tuple[str, str]:
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    defaults = {"gemini": "gemini-flash-latest", "groq": "llama-3.3-70b-versatile", "ollama": "qwen2.5:7b", "replay": "-"}
    if provider not in defaults:
        raise LLMError(f"unknown LLM_PROVIDER={provider!r} (use gemini, groq, ollama or replay)")
    return provider, os.getenv("LLM_MODEL") or defaults[provider]


def _gemini(prompt: str, schema: type[BaseModel], model: str) -> str:
    from google import genai
    from google.genai import types

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMError("GEMINI_API_KEY is not set (get one free at https://aistudio.google.com)")
    client = genai.Client(api_key=key)
    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    return resp.text


def _groq(prompt: str, schema: type[BaseModel], model: str) -> str:
    from groq import Groq

    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise LLMError("GROQ_API_KEY is not set")
    client = Groq(api_key=key)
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


def _replay(key: str) -> str:
    path = REPLAY / f"{key}.json"
    if not path.exists():
        raise LLMError(f"no recorded answer for these messages (replay key {key}); use a real LLM_PROVIDER")
    return path.read_text(encoding="utf-8")


def ask(prompt: str, schema: type[BaseModel], replay_id: str | None = None) -> BaseModel:
    """Send the prompt, return the answer parsed into `schema`. Retries once on bad JSON / API error."""
    provider, model = _provider()
    if provider == "replay":
        return schema.model_validate_json(_replay(replay_id or ""))

    use_cache = os.getenv("LLM_CACHE", "1") != "0"
    cache_file = CACHE / (hashlib.sha256(f"{provider}|{model}|{prompt}".encode()).hexdigest()[:24] + ".json")
    if use_cache and cache_file.exists():
        return schema.model_validate_json(cache_file.read_text(encoding="utf-8"))

    call = {"gemini": _gemini, "groq": _groq, "ollama": _ollama}[provider]
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            text = call(prompt, schema, model)
            result = schema.model_validate_json(text)
            if use_cache:
                CACHE.mkdir(exist_ok=True)
                cache_file.write_text(result.model_dump_json(indent=2), encoding="utf-8")
            return result
        except LLMError:
            raise
        except Exception as e:  # bad JSON, rate limit, network…
            last_error = e
            time.sleep(2 * (attempt + 1))
    raise LLMError(f"{provider}/{model} failed twice: {last_error}")
