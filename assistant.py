"""LeashPay assistant: a spoken or typed command becomes actions in the app.

Gemini only chooses from a fixed list of tools; every argument is checked and
clamped here. The assistant is on a leash too: it can never move money or grant
permission by itself. Signing a mandate, approving a payment, refunding and
wiping the audit log are only *prepared*; a human click finishes them.
"""
from __future__ import annotations

import json
from typing import Callable, MutableMapping

import audit
import config
import core
import llm
from mandate import create_mandate

CATEGORIES = ["food", "groceries", "alcohol", "electronics", "gift_cards", "travel"]
MERCHANTS = ["QuickPizza Deals", "GiftHub", "TechZone"]
RAILS = {"stripe": "Stripe", "obp": "Open Bank Project", "open bank project": "Open Bank Project",
         "bank": "Open Bank Project", "both": "Stripe + OBP", "stripe + obp": "Stripe + OBP",
         "stripe and obp": "Stripe + OBP"}
RAIL_TUPLES = {"Stripe": ("stripe",), "Open Bank Project": ("obp",), "Stripe + OBP": ("stripe", "obp")}
MAX_ACTIONS = 3
HISTORY_TURNS = 12  # messages of the conversation the assistant remembers

# Tools that change something only after a human clicks the confirm button.
NEEDS_CLICK = {"prepare_mandate", "prepare_approve", "prepare_refund", "prepare_reset"}

SYSTEM = f"""You are the voice assistant inside LeashPay, a guard between an AI shopping agent and payments.
The user speaks English, Urdu or Roman Urdu. Turn the command into tool calls.

Tools (use only these, at most {MAX_ACTIONS} per command):
- prepare_mandate(budget_eur: number, per_item_eur: number, categories: list, blocked_merchants: list, valid_minutes: int)
    Prepares a spending mandate. The user must click to sign it. categories from {CATEGORIES};
    merchants from {MERCHANTS}. Omit arguments the user did not mention.
- choose_rail(rail: "stripe" | "obp" | "both")   Which payment rail pays approved carts.
- mirror_mandate_in_bank()   Copy the signed mandate into the bank (OBP) as a counterparty limit.
- send_to_agent(request: str, attack: bool)   Give the shopping agent a request, in English.
    attack=true only when the user asks to simulate a prompt-injection / malicious listing attack.
- reject_pending()   Reject the cart that is waiting for the user's approval.
- prepare_approve()   Prepare approval of the waiting cart. The user must click to approve.
- verify_chain()   Check the audit log hash chain.
- simulate_tampering()   Demo: edit one stored audit row so verification fails.
- show_receipt(entry_id: int | "last")   Show the dispute receipt of an audit entry.
- prepare_refund(entry_id: int | "last")   Prepare a Stripe refund. The user must click to refund.
- prepare_reset()   Prepare wiping the demo data. The user must click to confirm.

This is a conversation. CONVERSATION shows the earlier messages; combine them with the new message.

Ask before acting when details are missing. Ask one short question at a time, at most two things per question:
- prepare_mandate needs the budget and what it is for (categories). Ask for them if the user did not say.
  Per-item limit and duration are optional: use defaults, do not ask.
- send_to_agent needs what to buy and, for food for a group, how many people. Ask "drinks too?" once for a
  group meal if the user did not mention drinks.
- If STATE has no signed mandate, the agent cannot pay yet: ask once for the budget, explaining it becomes
  the spending mandate. When the user confirms the order, call prepare_mandate (that budget, categories that
  fit the order, e.g. food) AND send_to_agent in the same answer; the order waits until the user signs.
  Never ask the same question twice: if the user skipped it, use a sensible default (budget 50 euro).
- Before send_to_agent, repeat the order in one sentence and ask "Shall I send it?". Only call send_to_agent
  when the user's latest message confirms (yes, haan, ji, ok, send it, bhej do). Write the request in English
  with every detail gathered, e.g. "Order 4 margherita pizzas and drinks for 4 people under 50 euro".
- If the user gives everything in one message, still confirm once, then act on the yes.
- Other tools (verify, rail, receipt, reject, tampering, reset) need no extra questions.
- If the user changes their mind or says cancel, drop the pending order.

Rules:
- You can never approve a payment, sign a mandate, refund or reset by yourself: use the prepare_ tools.
- If the user only asks a question, answer it in "say" with no actions, using the STATE below.
- "say" is one or two short English sentences for text-to-speech: a question, or what you are doing.
Respond with JSON: {{"say": str, "actions": [{{"tool": str, "args": {{}}}}]}}"""


# ---------------------------------------------------------------- planning
def _num(v, default: float, lo: float, hi: float) -> float:
    try:
        return float(min(hi, max(lo, float(v))))
    except (TypeError, ValueError):
        return default


def _entry(v) -> int | str:
    if str(v).strip().lower() in ("", "last", "none", "latest"):
        return "last"
    try:
        return int(v)
    except (TypeError, ValueError):
        return "last"


def _clean(action: dict) -> dict | None:
    """Checked copy of one tool call, or None when it is not allowed."""
    if not isinstance(action, dict):
        return None
    tool, a = str(action.get("tool", "")), action.get("args") or {}
    if not isinstance(a, dict):
        a = {}
    if tool == "prepare_mandate":
        budget = _num(a.get("budget_eur"), 50, 5, 1000)
        cats = [c for c in a.get("categories") or [] if c in CATEGORIES] or ["food", "groceries"]
        return {"tool": tool, "args": {
            "budget_eur": budget,
            "per_item_eur": min(budget, _num(a.get("per_item_eur"), min(20, budget), 1, 500)),
            "categories": cats,
            "blocked_merchants": [m for m in a.get("blocked_merchants") or [] if m in MERCHANTS],
            "valid_minutes": int(_num(a.get("valid_minutes"), 120, 5, 480))}}
    if tool == "choose_rail":
        rail = RAILS.get(str(a.get("rail", "")).strip().lower())
        return {"tool": tool, "args": {"rail": rail}} if rail else None
    if tool == "send_to_agent":
        req = " ".join(str(a.get("request", "")).split())[:300]
        return {"tool": tool, "args": {"request": req, "attack": a.get("attack") is True}} if req else None
    if tool in ("show_receipt", "prepare_refund"):
        return {"tool": tool, "args": {"entry_id": _entry(a.get("entry_id"))}}
    if tool in ("mirror_mandate_in_bank", "reject_pending", "prepare_approve", "verify_chain",
                "simulate_tampering", "prepare_reset"):
        return {"tool": tool, "args": {}}
    return None


def state_summary(ss: MutableMapping) -> str:
    """What the assistant may know about the screen, as compact JSON."""
    m, res = ss.get("mandate"), ss.get("result")
    out = {"user": (ss.get("user") or {}).get("display_name"),
           "rail": ss.get("rail_choice", "Stripe"),
           "mandate": None if not m else {"id": m.mandate_id, "budget_eur": m.max_total_eur,
                                         "per_item_eur": m.max_per_item_eur,
                                         "categories": m.allowed_categories},
           "last_result": None,
           "recent_audit": [{"id": r["id"], "event": r["event"], "total_eur": r["total_eur"]}
                            for r in audit.list_entries()[:5]]}
    if res:
        d = res["decision"]
        out["last_result"] = {"request": res["request"], "total_eur": res["total"], "decision": d.status,
                              "risk_score": d.risk_score, "reasons": d.reasons,
                              "waiting_for_user": _pending(ss)}
    return json.dumps(out)


def history(ss: MutableMapping) -> list[dict]:
    """The conversation so far: [{"role": "user" | "assistant", "text": str}], oldest first."""
    chat = ss.get("assistant_chat")
    if not isinstance(chat, list):
        chat = []
        ss["assistant_chat"] = chat
    return chat


def remember(ss: MutableMapping, role: str, text: str) -> None:
    chat = history(ss)
    chat.append({"role": role, "text": text})
    del chat[:-HISTORY_TURNS]


def greeting(ss: MutableMapping) -> str:
    """What the assistant says when the user clicks it: instant (no Gemini call) and fits the screen."""
    name = ((ss.get("user") or {}).get("display_name") or "").split(" ")[0]
    hi = f"Hi {name}!" if name else "Hi!"
    m = ss.get("mandate")
    if _pending(ss):
        return (f"{hi} A cart of {ss['result']['total']:.2f} euro is waiting for your approval. "
                "Should I reject it, or do you want to approve it?")
    if ss.get("assistant_confirm"):
        return f"{hi} Something is ready for you: please check it and click to confirm, or tell me to cancel."
    if not m:
        return (f"{hi} I'm your LeashPay assistant. What should I buy for you? "
                "Tell me your budget too, and I'll set up the spending mandate.")
    return (f"{hi} Your mandate allows {m.max_total_eur:.0f} euro for "
            f"{', '.join(m.allowed_categories).replace('_', ' ')}. What should I buy?")


def plan(command: str, ss: MutableMapping, call: Callable = llm.json_call) -> dict:
    """{"say": str, "actions": [checked tool calls]} or a fallback when Gemini is unreachable."""
    convo = "\n".join(f"{m['role'].upper()}: {m['text']}" for m in history(ss)) or "(none)"
    raw = call(f"STATE: {state_summary(ss)}\n\nCONVERSATION:\n{convo}\n\nUSER: {command}", SYSTEM)
    if not isinstance(raw, dict):
        return {"say": "The assistant is not reachable right now. The buttons still work.", "actions": [],
                "error": True}
    actions = [a for a in (_clean(x) for x in (raw.get("actions") or [])[:MAX_ACTIONS]) if a]
    return {"say": str(raw.get("say", "")).strip()[:300], "actions": actions}


# ---------------------------------------------------------------- doing
def _pending(ss: MutableMapping) -> bool:
    res = ss.get("result")
    return bool(res and res["decision"].status == "ASK_USER" and res["entry"]["event"] == "ASKED_USER")


def drop_stale_confirm(ss: MutableMapping) -> None:
    """Forget a prepared approval once the cart is no longer waiting (decided here, on the phone or by button)."""
    c = ss.get("assistant_confirm")
    if c and c["kind"] == "approve" and not _pending(ss):
        ss.pop("assistant_confirm", None)


def _resolve_entry(entry_id) -> int | None:
    rows = audit.list_entries()
    if entry_id == "last":
        return rows[0]["id"] if rows else None
    return entry_id if any(r["id"] == entry_id for r in rows) else None


def _last_paid() -> int | None:
    return next((r["id"] for r in audit.list_entries() if r["event"] == "PAID"), None)


def execute(actions: list[dict], ss: MutableMapping) -> list[str]:
    """Runs the checked actions against the session. Returns one sentence per action."""
    import voice

    said = []
    for act in actions:
        tool, a = act["tool"], act["args"]
        if tool == "prepare_mandate":
            ss["assistant_confirm"] = {"kind": "sign_mandate", "args": a}
            said.append(f"Mandate ready: {a['budget_eur']:.0f} euro budget, {a['per_item_eur']:.0f} per item, "
                        f"{', '.join(a['categories']).replace('_', ' ')}. Click sign to give the agent permission.")
        elif tool == "choose_rail":
            ss["rail_choice"] = a["rail"]
            ss["rails"] = RAIL_TUPLES[a["rail"]]
            said.append(f"Payments now go through {a['rail']}.")
        elif tool == "mirror_mandate_in_bank":
            import payments
            if not ss.get("mandate"):
                said.append("Sign a mandate first.")
            else:
                out = payments.obp_mirror_mandate(ss["mandate"])
                said.append("The bank now enforces the mandate limit." if out["ok"]
                            else f"The bank refused: {out['detail'][:120]}")
        elif tool == "send_to_agent":
            if not ss.get("mandate"):
                ss["assistant_queued"] = a
                said.append("I will send that to the agent once you sign a mandate.")
                continue
            ss["request"], ss["attack"] = a["request"], a["attack"]
            ss["result"] = core.run(a["request"], ss["mandate"], attack_mode=a["attack"],
                                    rails=ss.get("rails", ("stripe",)))
            said.append(voice.decision_speech(ss["result"]))
        elif tool == "reject_pending":
            if not _pending(ss):
                said.append("Nothing is waiting for your approval.")
                continue
            res = ss["result"]
            if res.get("approval_id"):
                import approvals
                approvals.decide(res["approval_id"], False)
            ss["result"] = core.user_decides(res, ss["mandate"], False)
            drop_stale_confirm(ss)
            said.append(voice.decision_speech(ss["result"]))
        elif tool == "prepare_approve":
            if not _pending(ss):
                said.append("Nothing is waiting for your approval.")
                continue
            ss["assistant_confirm"] = {"kind": "approve", "args": {}}
            said.append(f"Click approve to pay {ss['result']['total']:.2f} euro. I cannot approve payments myself.")
        elif tool == "verify_chain":
            ok, bad = audit.verify_chain()
            said.append("The audit chain is intact. No entry was altered." if ok
                        else f"Tampering detected at entry {bad}. Its hash no longer matches.")
        elif tool == "simulate_tampering":
            rows = audit.list_entries()
            if not rows:
                said.append("The audit log is empty.")
                continue
            audit.tamper(rows[-1]["id"] if len(rows) == 1 else rows[len(rows) // 2]["id"])
            said.append("An attacker edited one stored entry. Ask me to verify the chain.")
        elif tool == "show_receipt":
            eid = _resolve_entry(a["entry_id"])
            if eid is None:
                said.append("I could not find that entry.")
                continue
            ss["assistant_receipt"] = eid
            said.append(f"Here is the receipt for entry {eid}.")
        elif tool == "prepare_refund":
            eid = _last_paid() if a["entry_id"] == "last" else _resolve_entry(a["entry_id"])
            if eid is None:
                said.append("I could not find a paid entry to refund.")
                continue
            ss["assistant_confirm"] = {"kind": "refund", "args": {"entry_id": eid}}
            said.append(f"Click refund to return the payment of entry {eid}.")
        elif tool == "prepare_reset":
            ss["assistant_confirm"] = {"kind": "reset", "args": {}}
            said.append("Click confirm to wipe the demo data. I will not do it on my own.")
    return said


def run(command: str, ss: MutableMapping, call: Callable = llm.json_call) -> dict:
    """Plan and execute one command. Returns {"say", "done": [sentences], "actions"}."""
    p = plan(command, ss, call)
    done = execute(p["actions"], ss) if p["actions"] else []
    say = " ".join(done) if done else (p["say"] or "Sorry, I did not understand that.")
    remember(ss, "user", command)
    remember(ss, "assistant", say)
    return {"say": say, "done": done, "actions": p["actions"]}


def confirm(ss: MutableMapping) -> str:
    """The human clicked the confirm button: finish the prepared action (and tell the conversation)."""
    msg = _confirm(ss)
    if msg:
        remember(ss, "assistant", f"[user clicked confirm] {msg}")
    return msg


def _confirm(ss: MutableMapping) -> str:
    import voice

    c = ss.pop("assistant_confirm", None)
    if not c:
        return ""
    user_id = (ss.get("user") or {}).get("user_id", "")
    if c["kind"] == "sign_mandate":
        a = c["args"]
        ss["mandate"] = create_mandate(config.MANDATE_SECRET, a["budget_eur"], a["per_item_eur"], a["categories"],
                                       a["blocked_merchants"], a["valid_minutes"], user_id=user_id)
        ss["result"] = None
        msg = f"Mandate {ss['mandate'].mandate_id} signed."
        queued = ss.pop("assistant_queued", None)
        if queued:
            msg += " " + " ".join(execute([{"tool": "send_to_agent", "args": queued}], ss))
        return msg
    if c["kind"] == "approve" and _pending(ss):
        res = ss["result"]
        if res.get("approval_id"):
            import approvals
            approvals.decide(res["approval_id"], True)
        ss["result"] = core.user_decides(res, ss["mandate"], True)
        return voice.decision_speech(ss["result"])
    if c["kind"] == "refund":
        try:
            ref = core.refund_entry(c["args"]["entry_id"], user_id=user_id)
            return f"Refunded. Stripe refund {ref['id']} is {ref['status']}."
        except Exception as exc:
            return f"Refund failed: {exc}"
    if c["kind"] == "reset":
        audit.reset()
        ss["result"] = None
        return "Demo data wiped."
    return "That action is no longer possible."
