"""Thin Gemini wrapper. Returns None when no key or on error, so callers can fall back."""
from __future__ import annotations

import json

import config

_client = None
last_error = ""


def _get_client():
    global _client
    if _client is None and config.GEMINI_API_KEY:
        from google import genai

        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def available() -> bool:
    return bool(config.GEMINI_API_KEY)


def json_call(prompt: str, system: str = "") -> dict | None:
    client = _get_client()
    if client is None:
        return None
    try:
        from google.genai import types

        resp = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system or None,
                response_mime_type="application/json",
                temperature=0,
            ),
        )
        return json.loads(resp.text)
    except Exception as exc:  # network, quota, bad JSON
        global last_error
        last_error = str(exc)[:300]
        print(f"[llm] Gemini call failed: {exc}")
        try:
            with open(".llm_error.log", "a") as fh:
                fh.write(f"{config.GEMINI_MODEL}: {exc}\n")
        except OSError:
            pass
        return None
