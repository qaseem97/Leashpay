"""LeashPay pipeline: agent proposes -> policy + intent decide -> pay or ask or block -> audit."""
from __future__ import annotations

import audit
import config
import payments
from agent import propose_cart
from intent import check_intent
from mandate import Mandate
from policy import APPROVE, ASK_USER, BLOCK, apply_funds_check, apply_intent, cart_total, evaluate


def run(request: str, mandate: Mandate, attack_mode: bool = False, rails: tuple = ("stripe",)) -> dict:
    proposal = propose_cart(request, attack_mode=attack_mode)
    cart = proposal["cart"]
    if not cart:  # nothing in the shop matches: no decision, no payment, nothing to log
        return {"request": request, "cart": [], "total": 0.0, "agent_mode": proposal["mode"],
                "agent_notes": proposal["notes"], "decision": None, "payment": None, "payments": [],
                "entry": None, "rails": tuple(rails), "bank_checks": [], "no_match": True}
    decision = evaluate(cart, mandate, config.MANDATE_SECRET, audit.recent_payments(mandate.mandate_id))
    decision = apply_intent(decision, check_intent(request, cart))
    bank_checks = []
    if "obp" in rails and decision.status != BLOCK and payments.obp_configured():
        funds = payments.obp_funds_check(cart_total(cart))
        bank_checks.append({"check": "OBP confirmation of funds", **funds})
        decision = apply_funds_check(decision, funds)
    result = {
        "request": request, "cart": cart, "total": cart_total(cart), "agent_mode": proposal["mode"],
        "agent_notes": proposal["notes"], "decision": decision, "payment": None, "payments": [], "entry": None,
        "rails": tuple(rails), "bank_checks": bank_checks,
    }
    common = dict(mandate_id=mandate.mandate_id, mandate_hash=mandate.mandate_hash(), request=request,
                  cart=cart, total_eur=result["total"], decision=decision.status,
                  risk_score=decision.risk_score, reasons=decision.reasons)
    actor = f"agent:{mandate.agent_id}"
    if decision.status == APPROVE:
        result["payment"] = _pay(result, mandate, decision.status, decision.risk_score)
        result["entry"] = audit.append("PAID", actor, payment_ref=result["payment"]["id"], **common)
    elif decision.status == ASK_USER:
        import approvals
        result["entry"] = audit.append("ASKED_USER", actor, **common)
        result["approval_id"] = approvals.create(mandate.mandate_id, request, cart, result["total"], decision.reasons)
    else:
        result["entry"] = audit.append("BLOCKED", actor, **common)
    return result


def user_decides(result: dict, mandate: Mandate, approved: bool) -> dict:
    d = result["decision"]
    common = dict(mandate_id=mandate.mandate_id, mandate_hash=mandate.mandate_hash(), request=result["request"],
                  cart=result["cart"], total_eur=result["total"], risk_score=d.risk_score,
                  reasons=d.reasons + [f"User {'approved' if approved else 'rejected'} after review"])
    actor = f"human:{mandate.user_id}"
    if approved:
        result["payment"] = _pay(result, mandate, "USER_APPROVED", d.risk_score)
        result["entry"] = audit.append("PAID", actor, decision="USER_APPROVED",
                                       payment_ref=result["payment"]["id"], **common)
    else:
        result["entry"] = audit.append("USER_REJECTED", actor, decision="USER_REJECTED", **common)
    return result


def _pay(result: dict, mandate: Mandate, decision: str, risk: int) -> dict:
    result["payments"] = payments.pay(
        result["total"],
        description=f"LeashPay agent purchase: {result['request']}",
        metadata={"mandate_id": mandate.mandate_id, "agent_id": mandate.agent_id, "decision": decision,
                  "risk_score": risk, "initiator": "ai_agent"},
        rails=result.get("rails", ("stripe",)),
    )
    refs = [p for p in result["payments"] if p.get("id")]
    primary = refs[0] if refs else (result["payments"][0] if result["payments"] else
                                    {"rail": "none", "id": "", "status": "no rail"})
    return {**primary, "id": ",".join(p["id"] for p in refs) or primary.get("id", "")}


def refund_entry(entry_id: int, user_id: str = "") -> dict:
    """Dispute flow: refund the Stripe payment behind an audit entry and log it.

    user_id is the logged-in user who raised the dispute; it becomes the actor of the REFUNDED entry."""
    import json as _json
    rows = [r for r in audit.list_entries() if r["id"] == entry_id]
    if not rows:
        raise ValueError("Unknown entry")
    r = rows[0]
    if r["event"] != "PAID":
        raise ValueError("Only paid entries can be refunded")
    if any(x["event"] == "REFUNDED" and x["payment_ref"].endswith(r["payment_ref"]) for x in audit.list_entries()):
        raise ValueError("Already refunded")
    pi = next((p for p in r["payment_ref"].split(",") if p.startswith("pi_")), "")
    if not pi:
        raise ValueError("No Stripe payment on this entry")
    ref = payments.stripe_refund(pi)
    rec = audit.receipt(entry_id)
    fallback = r["actor"].split(":")[-1] if r["actor"].startswith("human") else "user-akash"
    audit.append("REFUNDED", f"human:{user_id or fallback}",
                 r["mandate_id"], r["mandate_hash"], r["request"], _json.loads(r["cart_json"]), r["total_eur"],
                 "REFUNDED", r["risk_score"],
                 [f"Dispute raised on entry #{entry_id}", f"Receipt hash {rec['receipt_hash'][:16]}...",
                  f"Refund {ref['id']} ({ref['status']})"],
                 payment_ref=f"{ref['id']}->{r['payment_ref']}")
    return ref
