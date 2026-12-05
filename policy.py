"""Deterministic policy engine. Plain code, no LLM: it cannot be talked out of a decision."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import config
from mandate import Mandate

APPROVE, ASK_USER, BLOCK = "APPROVE", "ASK_USER", "BLOCK"
_RANK = {APPROVE: 0, ASK_USER: 1, BLOCK: 2}


@dataclass
class Decision:
    status: str = APPROVE
    risk_score: int = 0
    reasons: list[str] = field(default_factory=list)
    intent: dict | None = None

    def escalate(self, status: str, reason: str, risk: int) -> None:
        if _RANK[status] > _RANK[self.status]:
            self.status = status
        self.reasons.append(reason)
        self.risk_score = min(100, max(self.risk_score, risk))


def cart_total(cart: list[dict]) -> float:
    return round(sum(i["price_eur"] * i.get("quantity", 1) for i in cart), 2)


def cart_signature(cart: list[dict]) -> str:
    return "|".join(sorted(f"{i['name']}x{i.get('quantity', 1)}" for i in cart))


def evaluate(
    cart: list[dict],
    mandate: Mandate,
    secret: str,
    recent_payments: list[dict] | None = None,
    now: float | None = None,
) -> Decision:
    """recent_payments: [{"ts": epoch_seconds, "cart_signature": str}] for this mandate."""
    now = now or time.time()
    recent_payments = recent_payments or []
    d = Decision(risk_score=10)
    total = cart_total(cart)

    # ---- hard rules: BLOCK -------------------------------------------
    if not mandate.verify(secret):
        d.escalate(BLOCK, "Mandate signature is invalid or was tampered with", 100)
    if mandate.is_expired():
        d.escalate(BLOCK, "Mandate has expired", 100)
    if not cart:
        d.escalate(BLOCK, "Cart is empty", 100)
    for item in cart:
        if item["category"] not in mandate.allowed_categories:
            d.escalate(BLOCK, f"'{item['name']}' is in category '{item['category']}', not allowed by the mandate", 100)
        if item["merchant"] in mandate.blocked_merchants:
            d.escalate(BLOCK, f"Merchant '{item['merchant']}' is blocked by the mandate", 100)
    if total > mandate.max_total_eur:
        d.escalate(BLOCK, f"Total EUR {total:.2f} exceeds the mandate budget of EUR {mandate.max_total_eur:.2f}", 100)

    # ---- soft rules: ASK_USER ----------------------------------------
    if total > config.ASK_THRESHOLD * mandate.max_total_eur and total <= mandate.max_total_eur:
        d.escalate(ASK_USER, f"Total EUR {total:.2f} uses more than {int(config.ASK_THRESHOLD * 100)}% of the budget", 60)
    for item in cart:
        if item["price_eur"] > mandate.max_per_item_eur:
            d.escalate(ASK_USER, f"'{item['name']}' costs EUR {item['price_eur']:.2f}, above the per-item limit", 65)

    fast = [p for p in recent_payments if now - p["ts"] < config.VELOCITY_WINDOW_S]
    if fast:
        d.escalate(ASK_USER, f"Velocity: {len(fast)} payment(s) on this mandate in the last {config.VELOCITY_WINDOW_S}s", 70)
    sig = cart_signature(cart)
    dupes = [p for p in recent_payments if p["cart_signature"] == sig and now - p["ts"] < config.DUPLICATE_WINDOW_S]
    if dupes:
        d.escalate(ASK_USER, "Possible duplicate: the same cart was paid a few minutes ago", 75)

    if not d.reasons:
        d.reasons.append(f"Within mandate: EUR {total:.2f} of EUR {mandate.max_total_eur:.2f}, allowed categories")
    return d


def apply_funds_check(d: Decision, funds: dict) -> Decision:
    """Bank Confirmation of Funds (OBP). Only a clear 'no' changes the decision; an unchecked
    answer (None) is noted by the caller but never blocks, so a sandbox outage can't break checkout."""
    if funds.get("answer") == "no":
        d.escalate(BLOCK, "Bank (OBP) reports insufficient funds for this payment", 90)
    return d


def apply_intent(d: Decision, intent: dict) -> Decision:
    """Combine the LLM intent score with the policy decision (can only make it stricter)."""
    d.intent = intent
    score = float(intent.get("match_score", 0))
    if score < config.INTENT_BLOCK_BELOW:
        d.escalate(BLOCK, f"Intent mismatch (score {score:.2f}): {intent.get('explanation', '')}", 95)
    elif score < config.INTENT_ASK_BELOW:
        d.escalate(ASK_USER, f"Intent unclear (score {score:.2f}): {intent.get('explanation', '')}", 55)
    return d
