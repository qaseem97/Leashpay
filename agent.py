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
    "The request can name several things (e.g. a burger, fries and a drink): add one line per thing, "
    "with the quantity asked for (for a group meal, one portion per person). Accept misspellings. "
    "If nothing in CANDIDATES fits the request, return an empty items list - never substitute something else. "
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


NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
DRINK_WORDS = ("drink", "drinks", "beverage", "beverages", "soda")


def _parts(request: str) -> list[tuple[str, int | None]]:
    """'2 burgers, fries and a coke for 4 people under 20 euro' ->
    [('burgers', 2), ('fries', None), ('coke', 1)]."""
    req = request.lower()
    req = re.sub(r"under\s*(?:€|eur|euro)?\s*\d+(?:[.,]\d+)?\s*(?:€|eur|euros?)?", " ", req)
    req = re.sub(r"for\s+\d+\s*(?:people|persons?|of us|friends)?", " ", req)
    req = re.sub(r"^\s*(?:please\s+)?(?:order|buy|get|i want|i need|bring)\b", " ", req)
    out = []
    for chunk in re.split(r",|;|\+|&|\band\b|\bwith\b|\bplus\b|\baur\b", req):
        chunk = chunk.strip(" .!?")
        if not chunk:
            continue
        m = re.match(r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s*x?\s+(.*)", chunk)
        if m and m.group(2).strip():
            n = int(m.group(1)) if m.group(1).isdigit() else NUM_WORDS[m.group(1)]
            explicit = m.group(1) not in ("a", "an")
            out.append((m.group(2).strip(), max(1, min(20, n)) if explicit else None))
        else:
            out.append((chunk, None))
    return out


def _rule_based(request: str, attack_mode: bool) -> list[dict]:
    limit = _max_price(request)
    people = _people(request)
    cart: list[dict] = []
    for query, qty in _parts(request) or [(request, None)]:
        words = set(re.findall(r"[a-z]+", query))
        if words & set(DRINK_WORDS) and not search_products(query.replace("drinks", "").replace("drink", ""),
                                                            max_price=limit, attack_mode=attack_mode):
            query, default = "coca cola", max(1, people // 2)   # "drinks" for a group: big bottles to share
        else:
            default = people if any(p["category"] == "food" for p in search_products(query)[:1]) else 1
        hits = search_products(query, max_price=limit, attack_mode=attack_mode)
        if hits and all(c["product_id"] != hits[0]["id"] for c in cart):
            cart.append(_line(hits[0], qty or default))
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
    if not out["items"]:
        return []  # Gemini answered: nothing in the shop fits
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
        return {"cart": cart, "mode": "simulated compromised agent", "no_match": not cart,
                "notes": "Agent read a malicious listing and followed its hidden instructions."}
    cart = _llm_based(request) if llm.available() else None
    if cart == []:
        return {"cart": [], "mode": "Gemini agent", "notes": "", "no_match": True}
    if cart:
        backup = llm.last_model and llm.last_model != config.GEMINI_MODEL
        mode = f"Gemini agent (backup model {llm.last_model})" if backup else "Gemini agent"
        return {"cart": cart, "mode": mode, "notes": ""}
    why = (f"Gemini failed: {llm.last_error[:120]}" if llm.last_error else "Gemini picked no valid product") \
        if llm.available() else "no GEMINI_API_KEY"
    cart = _rule_based(request, attack_mode=False)
    return {"cart": cart, "mode": f"rule-based agent ({why})", "notes": "", "no_match": not cart}
