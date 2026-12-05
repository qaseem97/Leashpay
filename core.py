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
        result["entry"] = audit.append("ASKED_USER", actor, **common)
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
