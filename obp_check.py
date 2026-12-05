"""End-to-end check of LeashPay's OBP features against the sandbox.

Run it yourself (it logs in to OBP with the credentials in .env):

    .\\.venv\\Scripts\\python.exe obp_check.py

It runs every OBP step the app uses, in order, and prints PASS / FAIL for each:
  1. login and list your accounts
  2. confirmation of funds for a small amount (expects "yes")
  3. mirror a fresh EUR 50 mandate into the bank as a counterparty limit
  4. read the limit status back
  5. pay EUR 8.50 to the limited counterparty, with agent tags (expects success)
  6. try to pay EUR 60 on the same counterparty, over the limit (expects the BANK to refuse)
  7. read the limit status again
Step 6 calls the bank directly, skipping LeashPay's own checks, to show the bank-side wall on its own.
"""
from __future__ import annotations

import json
import sys

import config
import payments
from mandate import create_mandate

results: list[tuple[str, bool, str]] = []


def step(name: str, ok: bool, detail: str) -> bool:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    return ok


def short(obj) -> str:
    return json.dumps(obj, default=str)[:400]


def main() -> int:
    if not payments.obp_configured():
        print("OBP is not fully configured in .env (run obp_setup.py first).")
        return 1

    st = payments.obp_status()
    accts = [(a.get("bank_id"), a.get("id"), a.get("label")) for a in st.get("accounts", [])]
    if not step("1. login + accounts", st["ok"] and len(accts) >= 2, f"{st['detail']} {accts}"):
        return 1

    funds = payments.obp_funds_check(8.50)
    step("2. confirmation of funds (EUR 8.50)", funds["answer"] == "yes", funds["detail"])

    mandate = create_mandate(config.MANDATE_SECRET, 50, 20, ["food"], valid_minutes=30)
    mirror = payments.obp_mirror_mandate(mandate)
    if not step("3. mirror mandate as bank limit (EUR 50)", mirror["ok"], mirror["detail"]):
        return 1

    status = payments.obp_limit_status(mandate.mandate_id)
    step("4. limit status", status["ok"], short(status.get("status") or status["detail"]))

    meta = {"mandate_id": mandate.mandate_id, "agent_id": mandate.agent_id, "initiator": "ai_agent",
            "decision": "APPROVE", "risk_score": 10}
    ok_pay = payments.obp_pay(8.50, "LeashPay check: margherita pizza", meta)
    step("5. bank-limited payment EUR 8.50", bool(ok_pay["id"]) and not ok_pay["status"].startswith(("error", "refused")),
         short(ok_pay))

    over = payments.obp_pay(60.00, "LeashPay check: over the mandate limit", {**meta, "decision": "TEST_OVER_LIMIT"})
    step("6. bank refuses EUR 60 over the EUR 50 limit", over["status"].startswith("refused by bank"), short(over))

    status2 = payments.obp_limit_status(mandate.mandate_id)
    step("7. limit status after payments", status2["ok"], short(status2.get("status") or status2["detail"]))

    failed = [n for n, ok, _ in results if not ok]
    print("\nSummary:", "all OBP steps passed" if not failed else f"{len(failed)} step(s) failed: {', '.join(failed)}")
    print("Send this whole output to Claude.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
