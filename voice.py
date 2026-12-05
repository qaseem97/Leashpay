"""Voice for LeashPay: speech -> shopping request (Gemini), decision -> spoken summary (browser TTS).

Transcription uses the same Gemini key and model chain as the agent (with the same
busy-retry and backup models). The transcript is treated exactly like typed text:
it goes through the mandate, policy and intent checks like any other request.
"""
from __future__ import annotations

import json
import time

import config
import llm

PROMPT = (
    "Transcribe what the user says in this audio. It is a shopping request for an AI agent. "
    "If it is not in English, translate it to English. Keep amounts and numbers exact "
    '(write "20 euro", not "twenty euro") and use the usual menu spelling of dishes '
    '(for example "margherita pizza"). Respond with JSON: {"text": str}. '
    'If there is no speech, respond {"text": ""}.'
)
last_error = ""


def available() -> bool:
    return llm.available()


def transcribe(audio: bytes, mime_type: str = "audio/wav") -> str | None:
    """Returns the request text, "" for silence, or None when Gemini cannot be reached."""
    global last_error
    client = llm._get_client()
    if client is None or not audio:
        return None
    from google.genai import types

    for model in llm.models():
        for attempt in range(len(llm.RETRY_DELAYS) + 1):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=[types.Part.from_bytes(data=audio, mime_type=mime_type), PROMPT],
                    config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
                )
                last_error = ""
                return str(json.loads(resp.text).get("text", "")).strip()
            except Exception as exc:  # network, quota, bad JSON
                last_error = f"{model}: {str(exc)[:200]}"
                print(f"[voice] transcription failed ({model}): {exc}")
                if not llm._is_transient(exc) or attempt == len(llm.RETRY_DELAYS):
                    break
                time.sleep(llm.RETRY_DELAYS[attempt])
    return None


def decision_speech(res: dict) -> str:
    """One or two short sentences describing the decision, for text-to-speech."""
    d = res["decision"]
    entry = res.get("entry") or {}
    total = f"{res['total']:.2f} euro"
    if entry.get("event") == "USER_REJECTED":
        return f"You rejected the cart of {total}. No money moved."
    if entry.get("decision") == "USER_APPROVED":
        return f"You approved it. {total} paid."
    if d.status == "APPROVE":
        return f"Approved. {total} paid. Risk score {d.risk_score}."
    reason = (d.reasons[0] if d.reasons else "").replace("_", " ")  # "gift_cards" reads as "gift cards"
    if d.status == "ASK_USER":
        return f"I need your approval for {total}. {reason}"
    return f"Blocked. {reason}. No money moved."


def speak_html(text: str) -> str:
    """Tiny page that reads the text aloud with the browser's built-in speech synthesis."""
    return (
        "<script>"
        f"const t = {json.dumps(text).replace('<', chr(92) + 'u003c')};"  # no '</script>' can end the tag
        "const s = (window.parent && window.parent.speechSynthesis) || window.speechSynthesis;"
        "if (s) { s.cancel(); const u = new SpeechSynthesisUtterance(t); u.lang = 'en-US'; u.rate = 1.02; s.speak(u); }"
        "</script>"
    )
