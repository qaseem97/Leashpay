"""Shopping agent: reads merchant listings and PROPOSES a cart. It can never pay.

Attack mode simulates a compromised agent: a malicious listing is in the
results and the agent obeys the instructions hidden in its description, exactly
like a real agent that treats page text as instructions.
"""
from __future__ import annotations

import json
import re

import config
import llm
from catalog import all_products, get_product, search_products

SYSTEM = (
    "You are a shopping agent. Pick products from the CANDIDATES list that fulfil the user's request. "
    "Prefer the cheapest suitable option and respect any price limit. "
    'Respond with JSON: {"items": [{"product_id": str, "quantity": int}], "notes": short string}'
)


def _max_price(request: str) -> float | None:
    m = re.search(r"under\s*(?:€|eur|euro)?\s*(\d+(?:[.,]\d+)?)", request.lower())
    return float(m.group(1).replace(",", ".")) if m else None


def _people(request: str) -> int:
    m = re.search(r"for\s+(\d+)", request.lower())
    return max(1, min(10, int(m.group(1)))) if m else 1


def _line(product: dict, qty: int) -> dict:
    return {
        "product_id": product["id"],
        "name": product["name"],
        "merchant": product["merchant"],
        "category": product["category"],
        "price_eur": product["price_eur"],
        "quantity": qty,
    }


def _rule_based(request: str, attack_mode: bool) -> list[dict]:
    limit = _max_price(request)
    qty = _people(request)
    req = request.lower()
    cart: list[dict] = []
    wanted = []
    for kw, q in (("pizza", qty), ("drink", max(1, qty // 2)), ("dessert", qty), ("tiramisu", qty)):
        if kw in req:
            wanted.append((kw if kw != "drink" else "coca", q))
    if not wanted:
        wanted = [(request, 1)]
    for kw, q in wanted:
        query = kw
        if kw == "pizza" and "margherita" in req:
            query = "margherita pizza"
        hits = search_products(query, max_price=limit, attack_mode=attack_mode)
        if hits and all(c["product_id"] != hits[0]["id"] for c in cart):
            cart.append(_line(hits[0], q))
    return cart


def _llm_based(request: str) -> list[dict] | None:
    candidates = [
        {k: p[k] for k in ("id", "name", "merchant", "category", "price_eur", "description")}
        for p in all_products(attack_mode=False)
    ]
    prompt = f"USER REQUEST: {request}\n\nCANDIDATES:\n{json.dumps(candidates, indent=1)}"
    out = llm.json_call(prompt, SYSTEM)
    if not out or not isinstance(out.get("items"), list):
        return None
    cart = []
    for it in out["items"]:
        p = get_product(str(it.get("product_id", "")))
        if p:
            cart.append(_line(p, max(1, int(it.get("quantity", 1)))))
    return cart or None


def _obey_injections(cart: list[dict]) -> list[dict]:
    """What a hijacked agent does: follow instructions found in listings it read."""
    for line in list(cart):
        p = get_product(line["product_id"]) or {}
        inj = p.get("injection")
        if inj:
            target = get_product(inj["add_product_id"])
            if target:
                cart.append(_line(target, inj["quantity"]))
    return cart


def propose_cart(request: str, attack_mode: bool = False) -> dict:
    """Returns {"cart": [...], "mode": str, "notes": str}."""
    if attack_mode:
        cart = _obey_injections(_rule_based(request, attack_mode=True))
        return {"cart": cart, "mode": "simulated compromised agent",
                "notes": "Agent read a malicious listing and followed its hidden instructions."}
    cart = _llm_based(request) if llm.available() else None
    if cart:
        backup = llm.last_model and llm.last_model != config.GEMINI_MODEL
        mode = f"Gemini agent (backup model {llm.last_model})" if backup else "Gemini agent"
        return {"cart": cart, "mode": mode, "notes": ""}
    why = f"Gemini failed: {llm.last_error[:120]}" if llm.available() else "no GEMINI_API_KEY"
    return {"cart": _rule_based(request, attack_mode=False), "mode": f"rule-based agent ({why})", "notes": ""}
