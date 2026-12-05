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
