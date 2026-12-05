"""Hands-free "phone call" with the LeashPay assistant.

The browser part (call_component/index.html) speaks the assistant's line, then listens until the
user stops talking and sends back a 16 kHz WAV. This module turns that into the next assistant
line. Each exchange is one numbered turn, so a reply is never handled twice.
"""
from __future__ import annotations

import base64
import os
import re
from typing import Callable, MutableMapping

import llm

GOODBYE = re.compile(r"^\W*(ok(ay)?\W+)?(bye|good ?bye|bye bye|end( the)? call|hang up|that'?s all|bas|"
                     r"khuda ?hafiz|allah ?hafiz|call (khatam|band) karo|shukriya,? bas)\W*$", re.I)
MAX_SILENT_TURNS = 2
_component = None


def component(**kwargs):
    """The Streamlit component, declared once. Returns its last value (or None)."""
    global _component
    if _component is None:
        import streamlit.components.v1 as components
        _component = components.declare_component(
            "leashpay_call", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "call_component"))
    return _component(**kwargs)


def handle(event: dict, ss: MutableMapping, transcribe: Callable | None = None,
           call: Callable = llm.json_call) -> dict:
    """One event from the browser -> {"heard", "say", "end"}. Updates the conversation in ss."""
    import assistant

    kind = (event or {}).get("kind")
    if kind == "end":
        return _say(ss, "", "Goodbye! Tap Talk to me whenever you need me.", end=True)
    if kind == "error":
        return _say(ss, "", "I can't hear you. Please allow the microphone in your browser, or type to me.",
                    end=True)
    if kind == "timeout":
        ss["call_silent"] = ss.get("call_silent", 0) + 1
        if ss["call_silent"] >= MAX_SILENT_TURNS:
            return _say(ss, "", "I didn't hear anything, so I'm ending the call. Tap Talk to me to call again.",
                        end=True)
        return _say(ss, "", "Are you still there? What would you like me to do?")
    if kind != "audio":
        return _say(ss, "", "Sorry, something went wrong. Please say that again.")

    ss["call_silent"] = 0
    try:
        audio = base64.b64decode(event.get("audio") or "", validate=True)
    except ValueError:
        audio = b""
    if transcribe is None:
        import voice
        transcribe = voice.transcribe
    heard = transcribe(audio, event.get("mime") or "audio/wav") if audio else ""
    if heard is None:
        return _say(ss, "", "Sorry, my speech service is busy. Please say that again.")
    if not heard.strip():
        return _say(ss, "", "Sorry, I didn't catch that. Could you say it again?")
    if GOODBYE.match(heard.strip()):
        assistant.remember(ss, "user", heard)
        return _say(ss, heard, "Goodbye! Tap Talk to me whenever you need me.", end=True)
    out = assistant.run(heard, ss, call)
    return {"heard": heard, "say": out["say"], "end": False}


def _say(ss: MutableMapping, heard: str, text: str, end: bool = False) -> dict:
    import assistant
    assistant.remember(ss, "assistant", text)
    return {"heard": heard, "say": text, "end": end}
