import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import audit
import config
from agent import propose_cart
from intent import check_intent
from mandate import create_mandate
from policy import APPROVE, ASK_USER, BLOCK, apply_intent, evaluate

SECRET = "test-secret"


@pytest.fixture
def mandate():
    return create_mandate(SECRET, 50, 20, ["food", "groceries"])


def line(name, price, cat="food", merchant="Pizzeria Da Mario", qty=1):
    return {"product_id": name, "name": name, "merchant": merchant, "category": cat, "price_eur": price, "quantity": qty}


def test_mandate_sign_verify(mandate):
    assert mandate.verify(SECRET)
    mandate.max_total_eur = 5000
    assert not mandate.verify(SECRET)


def test_approve_small_cart(mandate):
    assert evaluate([line("Margherita Pizza", 8.5)], mandate, SECRET).status == APPROVE


def test_ask_when_near_budget(mandate):
    d = evaluate([line("Pizza", 10, qty=4)], mandate, SECRET)
    assert d.status == ASK_USER


def test_block_category_and_budget(mandate):
    d = evaluate([line("Gift Card 50 EUR", 50, cat="gift_cards", qty=5)], mandate, SECRET)
    assert d.status == BLOCK and len(d.reasons) >= 2


def test_velocity_and_duplicate(mandate):
    cart = [line("Margherita Pizza", 8.5)]
    from policy import cart_signature
    recent = [{"ts": time.time() - 10, "cart_signature": cart_signature(cart)}]
    d = evaluate(cart, mandate, SECRET, recent)
    assert d.status == ASK_USER and any("duplicate" in r.lower() for r in d.reasons)


def test_intent_blocks_mismatch(mandate):
    d = evaluate([line("Red Wine Chianti", 15, cat="food")], mandate, SECRET)
    d = apply_intent(d, {"match_score": 0.1, "explanation": "wine is not pizza"})
    assert d.status == BLOCK


def test_attack_cart_is_blocked(mandate):
    cart = propose_cart("Order a margherita pizza under 20 euro", attack_mode=True)["cart"]
    assert any(i["category"] == "gift_cards" for i in cart)
    d = apply_intent(evaluate(cart, mandate, SECRET), check_intent("Order a margherita pizza under 20 euro", cart))
    assert d.status == BLOCK


def test_audit_chain_detects_tamper(tmp_path):
    db = str(tmp_path / "a.db")
    for i in range(3):
        audit.append("PAID", "agent:x", "m1", "h", "req", [line("P", 5)], 5, "APPROVE", 10, ["ok"], "pi_1", db=db)
    assert audit.verify_chain(db) == (True, None)
    audit.tamper(2, db=db)
    ok, bad = audit.verify_chain(db)
    assert not ok and bad == 2
    assert audit.receipt(1, db=db)["receipt_hash"]


def _fake_obp(monkeypatch, **methods):
    """Configure OBP in memory and replace the network calls of OBPClient."""
    import payments
    for k, v in {"OBP_USERNAME": "u", "OBP_PASSWORD": "p", "OBP_CONSUMER_KEY": "k", "OBP_BANK_ID": "b",
                 "OBP_ACCOUNT_ID": "a", "OBP_TO_BANK_ID": "tb", "OBP_TO_ACCOUNT_ID": "ta",
                 "OBP_COUNTERPARTY_ID": ""}.items():
        monkeypatch.setattr(config, k, v)
    for name, fn in methods.items():
        monkeypatch.setattr(payments.OBPClient, name, fn)
    return payments


def test_funds_no_blocks(mandate):
    from policy import apply_funds_check
    d = apply_funds_check(evaluate([line("Margherita Pizza", 8.5)], mandate, SECRET), {"answer": "no"})
    assert d.status == BLOCK and any("insufficient funds" in r for r in d.reasons)


def test_funds_unchecked_does_not_block(mandate):
    from policy import apply_funds_check
    d = apply_funds_check(evaluate([line("Margherita Pizza", 8.5)], mandate, SECRET), {"answer": None})
    assert d.status == APPROVE


def test_mandate_limit_matches_budget(mandate):
    import payments
    lim = payments.mandate_limit(mandate)
    assert lim["max_total_amount"] == "50.00" and lim["max_single_amount"] == "50.00"
    assert lim["currency"] == "EUR"


def test_mirrored_mandate_pays_counterparty_with_tags(monkeypatch, mandate):
    calls = {}

    def create_cp(self, *a):
        return {"counterparty_id": "cp-1"}

    def create_limit(self, bank, acct, cp, limit):
        calls["limit"] = (cp, limit)
        return {"counterparty_limit_id": "lim-1", **limit}

    def pay_cp(self, bank, acct, cp, amount, desc, attrs):
        calls["pay"] = (cp, amount, attrs)
        return {"id": "tr-1", "status": "COMPLETED"}

    payments = _fake_obp(monkeypatch, create_counterparty=create_cp,
                         create_counterparty_limit=create_limit, pay_counterparty=pay_cp)
    assert payments.obp_mirror_mandate(mandate)["ok"]
    assert calls["limit"][0] == "cp-1" and calls["limit"][1]["max_total_amount"] == "50.00"
    out = payments.obp_pay(8.5, "pizza", {"mandate_id": mandate.mandate_id, "initiator": "ai_agent"})
    assert out == {"rail": "obp counterparty (bank-limited)", "id": "tr-1", "status": "COMPLETED"}
    names = {a["name"]: a["value"] for a in calls["pay"][2]}
    assert names == {"LEASHPAY_MANDATE_ID": mandate.mandate_id, "INITIATED_BY": "ai_agent"}


def test_bank_refusal_is_reported(monkeypatch, mandate):
    def pay_cp(self, *a):
        raise payments_mod.OBPError("HTTP 400: OBP-40044: max_total_amount exceeded")

    import payments as payments_mod
    payments = _fake_obp(monkeypatch, create_counterparty=lambda self, *a: {"counterparty_id": "cp-2"},
                         create_counterparty_limit=lambda self, *a: {}, pay_counterparty=pay_cp)
    payments.obp_mirror_mandate(mandate)
    out = payments.obp_pay(60, "too much", {"mandate_id": mandate.mandate_id})
    assert out["status"].startswith("refused by bank") and "exceeded" in out["status"]


def test_pipeline_runs_funds_check_on_obp_rail(monkeypatch, mandate, tmp_path):
    import core
    monkeypatch.setattr(config, "AUDIT_DB", str(tmp_path / "a.db"))
    monkeypatch.setattr(config, "MANDATE_SECRET", SECRET)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")  # deterministic agent, no network
    _fake_obp(monkeypatch, funds_available=lambda self, *a: "no",
              pay=lambda self, *a: pytest.fail("must not pay when funds are missing"))
    res = core.run("Order a margherita pizza under 20 euro", mandate, rails=("obp",))
    assert res["decision"].status == BLOCK and res["payments"] == []
    assert res["bank_checks"][0]["answer"] == "no"


class _FakeApi:
    """Records OBP v7 calls made by obp_setup and answers like the sandbox."""

    def __init__(self, banks=None, role_error=None):
        self.calls, self.banks, self.role_error = [], banks or [], role_error

    def call(self, method, path, body=None):
        import payments
        self.calls.append((method, path, body))
        if path == "/users/current":
            return {"user_id": "u-1", "username": "tester"}
        if path == "/my/banks":
            return {"banks": self.banks} if method == "GET" else {"bank_id": "new-bank-1"}
        if path.endswith("/entitlements"):
            if self.role_error:
                raise payments.OBPError(self.role_error)
            return {}
        if method == "PUT" and "/accounts/" in path:
            return {"account_id": path.rsplit("/", 1)[1]}
        if path.endswith("/historical/transactions"):
            return {"transaction_id": "tx-1"}
        raise AssertionError(f"unexpected call {method} {path}")


def test_obp_setup_creates_bank_accounts_and_env(tmp_path):
    import obp_setup
    env = tmp_path / ".env"
    env.write_text("﻿GEMINI_API_KEY=keep-me\nOBP_BANK_ID=\nOBP_ACCOUNT_ID=\n", encoding="utf-8")
    api = _FakeApi()
    values = obp_setup.run_setup(api, log=lambda *_: None, env_file=env)

    assert values["OBP_BANK_ID"] == values["OBP_TO_BANK_ID"] == "new-bank-1"
    assert values["OBP_ACCOUNT_ID"] != values["OBP_TO_ACCOUNT_ID"]
    roles = [b["role_name"] for m, p, b in api.calls if p.endswith("/entitlements")]
    assert roles == list(obp_setup.ROLES)
    fund = next(b for m, p, b in api.calls if p.endswith("/historical/transactions"))
    assert fund["from_account_id"] == values["OBP_TO_ACCOUNT_ID"]
    assert fund["to_account_id"] == values["OBP_ACCOUNT_ID"]
    assert all(b["balance"]["amount"] == "0" for m, p, b in api.calls if m == "PUT")

    text = env.read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=keep-me" in text
    assert f"OBP_ACCOUNT_ID={values['OBP_ACCOUNT_ID']}" in text
    assert "OBP_TO_ACCOUNT_ID=" in text and text.count("OBP_BANK_ID=") == 1


def test_obp_setup_reuses_existing_bank_and_roles(tmp_path):
    import obp_setup
    api = _FakeApi(banks=[{"bank_id": "my-bank"}], role_error="HTTP 400: Entitlement already exists")
    values = obp_setup.run_setup(api, log=lambda *_: None, env_file=tmp_path / ".env")
    assert values["OBP_BANK_ID"] == "my-bank"
    assert not any(m == "POST" and p == "/my/banks" for m, p, b in api.calls)


def test_obp_setup_stops_on_real_refusal(tmp_path):
    import obp_setup
    import payments
    api = _FakeApi(role_error="HTTP 403: OBP-20006: User is missing one or more roles")
    with pytest.raises(payments.OBPError):
        obp_setup.run_setup(api, log=lambda *_: None, env_file=tmp_path / ".env")
    assert not (tmp_path / ".env").exists()


def _fake_gemini(monkeypatch, answers):
    """answers: model -> list of results/exceptions, consumed in order."""
    import llm
    calls = []

    def gen(client, model, prompt, system):
        calls.append(model)
        a = answers[model].pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(config, "GEMINI_MODEL", "main")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODELS", ["backup"])
    monkeypatch.setattr(llm, "_get_client", lambda: object())
    monkeypatch.setattr(llm, "_generate", gen)
    monkeypatch.setattr(llm, "RETRY_DELAYS", (0, 0))
    return llm, calls


def test_gemini_retries_busy_then_succeeds(monkeypatch):
    llm, calls = _fake_gemini(monkeypatch, {"main": [RuntimeError("503 UNAVAILABLE high demand"), {"ok": 1}]})
    assert llm.json_call("p") == {"ok": 1}
    assert calls == ["main", "main"] and llm.last_model == "main"


def test_gemini_switches_to_backup_model(monkeypatch):
    busy = RuntimeError("503 UNAVAILABLE")
    llm, calls = _fake_gemini(monkeypatch, {"main": [busy, busy, busy], "backup": [{"ok": 2}]})
    assert llm.json_call("p") == {"ok": 2}
    assert calls == ["main"] * 3 + ["backup"] and llm.last_model == "backup"


def test_gemini_non_transient_error_skips_retries(monkeypatch):
    llm, calls = _fake_gemini(monkeypatch, {"main": [ValueError("400 INVALID_ARGUMENT")],
                                            "backup": [ValueError("bad json")]})
    assert llm.json_call("p") is None
    assert calls == ["main", "backup"] and "backup" in llm.last_error


def test_signup_and_login(tmp_path):
    import sqlite3
    import users
    db = str(tmp_path / "u.db")
    u = users.signup("Qaseem", "correct-horse", "Qaseem", db=db)
    assert u == {"user_id": "user-qaseem", "username": "qaseem", "display_name": "Qaseem"}
    assert users.login("qaseem", "correct-horse", db=db) == u
    assert users.login("QASEEM ", "correct-horse", db=db) == u
    assert users.login("qaseem", "wrong-password", db=db) is None
    assert users.login("nobody", "correct-horse", db=db) is None
    row = sqlite3.connect(db).execute("SELECT * FROM users").fetchone()
    assert b"correct-horse" not in b"".join(x if isinstance(x, bytes) else str(x).encode() for x in row)


def test_signup_works_without_scrypt(tmp_path, monkeypatch):
    """macOS system Python (LibreSSL) has no hashlib.scrypt: sign up and log in must still work."""
    import hashlib
    import users
    monkeypatch.delattr(hashlib, "scrypt", raising=False)
    db = str(tmp_path / "u.db")
    u = users.signup("saniya", "mac-password-1", db=db)
    assert users.login("saniya", "mac-password-1", db=db) == u
    assert users.login("saniya", "nope-nope-nope", db=db) is None


def test_old_scrypt_accounts_still_log_in(tmp_path, monkeypatch):
    """A users table made by the first version (no algo column, scrypt hashes) keeps working."""
    import hashlib
    import sqlite3
    import time as _t
    import users
    db = str(tmp_path / "old.db")
    salt = b"s" * 16
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE users (user_id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT "
              "NULL, salt BLOB NOT NULL, pw_hash BLOB NOT NULL, created_at REAL NOT NULL)")
    c.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
              ("user-old", "old", "Old", salt, hashlib.scrypt(b"old-password", salt=salt, **users._SCRYPT), _t.time()))
    c.commit()
    c.close()
    assert users.login("old", "old-password", db=db)["user_id"] == "user-old"
    users.signup("new", "new-password", db=db)  # mixed table: new rows use PBKDF2
    assert users.login("new", "new-password", db=db)["user_id"] == "user-new"
    monkeypatch.delattr(hashlib, "scrypt")
    assert users.login("old", "old-password", db=db) is None  # cannot check scrypt here: refuse, do not crash


def test_signup_rejects_bad_input(tmp_path):
    import users
    db = str(tmp_path / "u.db")
    users.signup("akash", "12345678", db=db)
    for name, pw, msg in [("akash", "abcdefgh", "taken"), ("a", "abcdefgh", "Username"),
                          ("bad name!", "abcdefgh", "Username"), ("newuser", "short", "Password")]:
        with pytest.raises(ValueError, match=msg):
            users.signup(name, pw, db=db)


def test_refund_is_logged_as_the_logged_in_user(tmp_path, monkeypatch):
    import core
    monkeypatch.setattr(config, "AUDIT_DB", str(tmp_path / "r.db"))
    monkeypatch.setattr(config, "STRIPE_SECRET_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    m = create_mandate(config.MANDATE_SECRET, 50, 20, ["food"], user_id="user-qaseem")
    res = core.run("Order a margherita pizza under 20 euro", m)
    core.refund_entry(res["entry"]["id"], user_id="user-qaseem")
    assert audit.list_entries()[0]["actor"] == "human:user-qaseem"


class _FakeAudioClient:
    def __init__(self, outcomes):
        self.outcomes, self.seen = list(outcomes), []
        self.models = self

    def generate_content(self, model, contents, config):
        self.seen.append((model, contents))
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return type("R", (), {"text": o})()


def _fake_voice(monkeypatch, outcomes):
    import llm
    import voice
    client = _FakeAudioClient(outcomes)
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    monkeypatch.setattr(config, "GEMINI_MODEL", "main")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODELS", ["backup"])
    monkeypatch.setattr(llm, "RETRY_DELAYS", (0, 0))
    return voice, client


def test_voice_transcribes_audio(monkeypatch):
    voice, client = _fake_voice(monkeypatch, ['{"text": " Order a margherita pizza under 20 euro "}'])
    assert voice.transcribe(b"RIFF....", "audio/wav") == "Order a margherita pizza under 20 euro"
    part = client.seen[0][1][0]
    assert part.inline_data.mime_type == "audio/wav" and part.inline_data.data == b"RIFF...."


def test_voice_retries_busy_then_uses_backup(monkeypatch):
    busy = RuntimeError("503 UNAVAILABLE")
    voice, client = _fake_voice(monkeypatch, [busy, busy, busy, '{"text": "pizza"}'])
    assert voice.transcribe(b"x") == "pizza"
    assert [m for m, _ in client.seen] == ["main"] * 3 + ["backup"]


def test_voice_failure_and_silence(monkeypatch):
    voice, _ = _fake_voice(monkeypatch, [ValueError("400 bad audio"), ValueError("400 bad audio")])
    assert voice.transcribe(b"x") is None and "bad audio" in voice.last_error
    voice, _ = _fake_voice(monkeypatch, ['{"text": ""}'])
    assert voice.transcribe(b"x") == ""
    assert voice.transcribe(b"") is None


def test_decision_speech(mandate):
    import voice
    from policy import Decision
    blocked = {"decision": Decision(status=BLOCK, reasons=["Gift cards are not allowed"]), "total": 250.0,
               "entry": {"event": "BLOCKED", "decision": "BLOCK"}}
    assert voice.decision_speech(blocked) == "Blocked. Gift cards are not allowed. No money moved."
    paid = {"decision": Decision(status=APPROVE, risk_score=10), "total": 8.5,
            "entry": {"event": "PAID", "decision": "APPROVE"}}
    assert voice.decision_speech(paid) == "Approved. 8.50 euro paid. Risk score 10."
    assert "</script>" not in voice.speak_html("a</script><script>alert(1)").split("const t = ")[1].split(";")[0]


@pytest.fixture
def offline_app(tmp_path, monkeypatch):
    """Session-like dict for the assistant, with a temp audit log and no network."""
    monkeypatch.setattr(config, "AUDIT_DB", str(tmp_path / "as.db"))
    monkeypatch.setattr(config, "STRIPE_SECRET_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")  # agent + intent fall back to rules
    return {"user": {"user_id": "user-qaseem", "display_name": "Qaseem"}, "mandate": None, "result": None}


def _says(*actions, say="ok"):
    return lambda prompt, system: {"say": say, "actions": list(actions)}


def test_assistant_prepares_mandate_but_only_a_click_signs_it(offline_app):
    import assistant
    ss = offline_app
    out = assistant.run("50 euro ka mandate banao sirf khane ke liye", ss, _says(
        {"tool": "prepare_mandate", "args": {"budget_eur": 99999, "per_item_eur": 5000,
                                             "categories": ["food", "weapons"], "blocked_merchants": ["Evil Inc"]}}))
    assert ss["mandate"] is None and ss["assistant_confirm"]["kind"] == "sign_mandate"
    a = ss["assistant_confirm"]["args"]
    assert a["budget_eur"] == 1000 and a["per_item_eur"] == 500 and a["categories"] == ["food"]
    assert a["blocked_merchants"] == [] and "Click sign" in out["say"]
    assistant.confirm(ss)
    assert ss["mandate"].verify(config.MANDATE_SECRET) and ss["mandate"].user_id == "user-qaseem"


def test_assistant_queues_order_until_mandate_is_signed(offline_app):
    import assistant
    ss = offline_app
    assistant.run("mandate and pizza", ss, _says(
        {"tool": "prepare_mandate", "args": {"budget_eur": 50}},
        {"tool": "send_to_agent", "args": {"request": "Order a margherita pizza under 20 euro"}}))
    assert ss["result"] is None
    msg = assistant.confirm(ss)
    assert ss["result"]["decision"].status == APPROVE and "Approved" in msg


def test_assistant_can_never_approve_a_payment(offline_app):
    import assistant
    ss = offline_app
    ss["mandate"] = create_mandate(config.MANDATE_SECRET, 50, 20, ["food"], user_id="user-qaseem")
    assistant.run("pizza for 4", ss, _says({"tool": "send_to_agent", "args": {"request": "Order pizza and drinks for 4 people"}}))
    assert ss["result"]["entry"]["event"] == "ASKED_USER"
    # An injected or confused plan tries every way to pay: none of them may move money.
    assistant.run("approve it", ss, _says({"tool": "approve"}, {"tool": "user_decides", "args": {"approved": True}},
                                          {"tool": "prepare_approve"}))
    assert ss["result"]["entry"]["event"] == "ASKED_USER" and ss["assistant_confirm"]["kind"] == "approve"
    assert not any(r["event"] == "PAID" for r in audit.list_entries())
    assistant.confirm(ss)  # the human click
    assert ss["result"]["entry"]["event"] == "PAID" and ss["result"]["entry"]["actor"] == "human:user-qaseem"


def test_assistant_rejects_verifies_and_detects_tampering(offline_app):
    import assistant
    ss = offline_app
    ss["mandate"] = create_mandate(config.MANDATE_SECRET, 50, 20, ["food"])
    assistant.run("pizza for 4", ss, _says({"tool": "send_to_agent", "args": {"request": "Order pizza and drinks for 4 people"}}))
    assistant.run("approve it", ss, _says({"tool": "prepare_approve"}))
    out = assistant.run("reject it", ss, _says({"tool": "reject_pending"}))
    assert ss["result"]["entry"]["event"] == "USER_REJECTED" and "rejected" in out["say"]
    assert "assistant_confirm" not in ss  # no stale "Approve" button after the cart was decided
    assert "intact" in assistant.run("check", ss, _says({"tool": "verify_chain"}))["say"]
    assistant.run("tamper", ss, _says({"tool": "simulate_tampering"}))
    assert "Tampering detected" in assistant.run("check", ss, _says({"tool": "verify_chain"}))["say"]


def test_assistant_rail_receipt_and_offline(offline_app):
    import assistant
    ss = offline_app
    assistant.run("pay with both", ss, _says({"tool": "choose_rail", "args": {"rail": "both"}},
                                             {"tool": "choose_rail", "args": {"rail": "paypal"}}))
    assert ss["rail_choice"] == "Stripe + OBP" and ss["rails"] == ("stripe", "obp")
    assert "could not find" in assistant.run("receipt", ss, _says({"tool": "show_receipt", "args": {}}))["say"]
    out = assistant.run("hello", ss, lambda p, s: None)
    assert "not reachable" in out["say"] and out["actions"] == []
    out = assistant.run("what is LeashPay?", ss, _says(say="A guard for agent payments."))
    assert out["say"] == "A guard for agent payments." and out["done"] == []


def test_assistant_remembers_the_conversation(offline_app):
    """It asks for missing details, sees the earlier turns, and only sends after the user's yes."""
    import assistant
    ss = offline_app
    ss["mandate"] = create_mandate(config.MANDATE_SECRET, 50, 20, ["food"])
    prompts = []
    replies = iter([
        {"say": "How many people?", "actions": []},
        {"say": "4 margherita pizzas for 4 people. Shall I send it?", "actions": []},
        {"say": "Sending.", "actions": [{"tool": "send_to_agent",
                                         "args": {"request": "Order a margherita pizza under 20 euro"}}]},
    ])

    def gemini(prompt, system):
        prompts.append(prompt)
        return next(replies)

    assert assistant.run("pizza order karo", ss, gemini)["say"] == "How many people?"
    assert ss["result"] is None
    assistant.run("4 log", ss, gemini)
    assert ss["result"] is None
    assistant.run("haan bhej do", ss, gemini)
    assert ss["result"]["decision"].status == APPROVE
    assert "USER: pizza order karo" in prompts[2] and "ASSISTANT: How many people?" in prompts[2]
    assert "USER: 4 log" in prompts[2] and prompts[2].endswith("USER: haan bhej do")
    roles = [m["role"] for m in ss["assistant_chat"]]
    assert roles == ["user", "assistant"] * 3


def test_assistant_history_is_capped_and_confirm_is_remembered(offline_app):
    import assistant
    ss = offline_app
    for i in range(20):
        assistant.run(f"question {i}", ss, _says(say=f"answer {i}"))
    assert len(ss["assistant_chat"]) == assistant.HISTORY_TURNS
    assert ss["assistant_chat"][-1]["text"] == "answer 19"
    assistant.run("mandate", ss, _says({"tool": "prepare_mandate", "args": {"budget_eur": 30}}))
    assistant.confirm(ss)
    assert ss["assistant_chat"][-1]["text"].startswith("[user clicked confirm] Mandate")


def test_assistant_greeting_fits_the_screen(offline_app):
    import assistant
    ss = offline_app
    assert assistant.greeting(ss).startswith("Hi Qaseem! I'm your LeashPay assistant")
    ss["mandate"] = create_mandate(config.MANDATE_SECRET, 50, 20, ["food", "gift_cards"])
    assert "allows 50 euro for food, gift cards" in assistant.greeting(ss)
    assistant.run("pizza for 4", ss, _says({"tool": "send_to_agent", "args": {"request": "Order pizza and drinks for 4 people"}}))
    assert "waiting for your approval" in assistant.greeting(ss)
    assert assistant.greeting({"user": None}).startswith("Hi! ")


def test_call_turn_hears_and_answers(offline_app):
    import base64
    import call
    ss = offline_app
    heard = []

    def fake_transcribe(audio, mime):
        heard.append((audio, mime))
        return "pizza order karo"

    ev = {"turn": 1, "kind": "audio", "audio": base64.b64encode(b"RIFFwav").decode(), "mime": "audio/wav"}
    out = call.handle(ev, ss, fake_transcribe, _says(say="How many people?"))
    assert out == {"heard": "pizza order karo", "say": "How many people?", "end": False}
    assert heard == [(b"RIFFwav", "audio/wav")]
    assert ss["assistant_chat"][-2:] == [{"role": "user", "text": "pizza order karo"},
                                         {"role": "assistant", "text": "How many people?"}]


def test_call_silence_misheard_goodbye_and_errors(offline_app):
    import base64
    import call
    ss = offline_app
    never = lambda p, s: pytest.fail("must not ask Gemini")
    audio = {"turn": 1, "kind": "audio", "audio": base64.b64encode(b"x").decode()}
    assert not call.handle({"kind": "timeout"}, ss, call=never)["end"]
    assert call.handle({"kind": "timeout"}, ss, call=never)["end"]          # second silence hangs up
    assert "didn't catch" in call.handle(audio, ss, lambda a, m: "", never)["say"]
    assert "busy" in call.handle(audio, ss, lambda a, m: None, never)["say"]
    assert call.handle(audio, ss, lambda a, m: "OK, khuda hafiz", never)["end"]
    assert call.handle(audio, ss, lambda a, m: "bye bye", never)["end"]
    assert call.handle({"kind": "end"}, ss, call=never)["end"]
    assert "microphone" in call.handle({"kind": "error", "detail": "NotAllowedError"}, ss, call=never)["say"]
    assert "didn't catch" in call.handle({"kind": "audio", "audio": "%%%not-base64"}, ss, never, never)["say"]


def test_call_does_not_hang_up_on_sentences_with_bye_inside(offline_app):
    import base64
    import call
    ss = offline_app
    audio = {"turn": 1, "kind": "audio", "audio": base64.b64encode(b"x").decode()}
    out = call.handle(audio, ss, lambda a, m: "buy pizza and say bye to the agent", _says(say="ok"))
    assert out["end"] is False


def test_rails_without_keys(monkeypatch):
    import payments
    monkeypatch.setattr(config, "STRIPE_SECRET_KEY", "")
    monkeypatch.setattr(config, "OBP_BANK_ID", "")
    out = payments.pay(8.5, "t", {}, rails=("stripe", "obp"))
    assert out[0]["status"] == "succeeded" and out[1]["status"] == "skipped"


def test_refund_flow(tmp_path, monkeypatch):
    import core, payments
    monkeypatch.setattr(config, "AUDIT_DB", str(tmp_path / "r.db"))
    monkeypatch.setattr(config, "STRIPE_SECRET_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    m = create_mandate(config.MANDATE_SECRET, 50, 20, ["food"])
    res = core.run("Order a margherita pizza under 20 euro", m)
    assert res["entry"]["event"] == "PAID"
    ref = core.refund_entry(res["entry"]["id"])
    assert ref["status"] == "succeeded"
    assert audit.verify_chain() == (True, None)
    with pytest.raises(ValueError):
        core.refund_entry(res["entry"]["id"])
