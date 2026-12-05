"""Thin Gemini wrapper. Returns None when no key or on error, so callers can fall back.

Busy errors (503 / 429) are retried with a short backoff, then the backup models
are tried, and only after all of them fail does the caller fall back to rules.
"""
from __future__ import annotations

import json
import time

import config

_client = None
last_error = ""
last_model = ""

TRANSIENT = ("503", "429", "unavailable", "overloaded", "resource_exhausted", "high demand",
             "timeout", "timed out", "deadline", "connection")
RETRY_DELAYS = (0.6, 1.5)  # seconds before the 2nd and 3rd try on the same model


def _get_client():
    global _client
    if _client is None and config.GEMINI_API_KEY:
        from google import genai

        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def available() -> bool:
    return bool(config.GEMINI_API_KEY)


def models() -> list[str]:
    out = []
    for m in [config.GEMINI_MODEL, *config.GEMINI_FALLBACK_MODELS]:
        if m and m not in out:
            out.append(m)
    return out


def _is_transient(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(t in text for t in TRANSIENT)


def _generate(client, model: str, prompt: str, system: str) -> dict:
    from google.genai import types

    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system or None,
            response_mime_type="application/json",
            temperature=0,
        ),
    )
    return json.loads(resp.text)


def _log(model: str, exc: Exception):
    global last_error
    last_error = f"{model}: {str(exc)[:300]}"
    print(f"[llm] Gemini call failed ({model}): {exc}")
    try:
        with open(".llm_error.log", "a") as fh:
            fh.write(f"{model}: {exc}\n")
    except OSError:
        pass


def json_call(prompt: str, system: str = "") -> dict | None:
    global last_model, last_error
    client = _get_client()
    if client is None:
        return None
    for model in models():
        for attempt in range(len(RETRY_DELAYS) + 1):
            try:
                out = _generate(client, model, prompt, system)
                last_model, last_error = model, ""
                return out
            except Exception as exc:  # network, quota, bad JSON
                _log(model, exc)
                if not _is_transient(exc) or attempt == len(RETRY_DELAYS):
                    break  # next model
                time.sleep(RETRY_DELAYS[attempt])
    last_model = ""
    return None
