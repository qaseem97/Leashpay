"""One-time OBP sandbox setup: create two accounts for the logged-in user, test a transfer,
and write the account IDs into .env.

    python obp_setup.py            # uses bank "Algo"
    python obp_setup.py test-bank  # or any other bank id from /banks
"""
from __future__ import annotations

import json
import re
import sys
import uuid

import requests

import config
from payments import OBPClient

BANK = sys.argv[1] if len(sys.argv) > 1 else "Algo"


def show(title: str, r: requests.Response) -> dict:
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:300]}
    ok = r.status_code < 300
    print(f"{'OK ' if ok else 'ERR'} {title}: HTTP {r.status_code}")
    if not ok:
        print("    ", json.dumps(body)[:400])
    return body if ok else {}


def main() -> None:
    c = OBPClient()
    c.login()
    print("OK  logged in as", config.OBP_USERNAME)
    base, v, h = c.base, c.v, c._h()

    me = show("current user", requests.get(f"{base}/obp/{v}/users/current", headers=h, timeout=20))
    uid = me.get("user_id")
    if not uid:
        sys.exit("Could not read your user_id.")

    accounts = []
    for label in ("LeashPay user wallet", "LeashPay merchant"):
        body = {
            "user_id": uid,
            "label": label,
            "product_code": "LEASHPAY",
            "balance": {"currency": "EUR", "amount": "0"},
            "branch_id": "",
            "account_routings": [{"scheme": "AccountNumber", "address": uuid.uuid4().hex[:12]}],
        }
        acc = show(f"create account '{label}' in {BANK}",
                   requests.post(f"{base}/obp/{v}/banks/{BANK}/accounts", headers=h, json=body, timeout=20))
        if acc.get("account_id"):
            accounts.append(acc["account_id"])
    if len(accounts) < 2:
        sys.exit("Could not create two accounts. Paste this output to Claude, or ask a mentor for test accounts.")

    tr = show("test transfer EUR 1.00",
              requests.post(f"{base}/obp/{v}/banks/{BANK}/accounts/{accounts[0]}/owner/"
                            f"transaction-request-types/SANDBOX_TAN/transaction-requests",
                            headers=h, json={"to": {"bank_id": BANK, "account_id": accounts[1]},
                                             "value": {"currency": "EUR", "amount": "1.00"},
                                             "description": "LeashPay setup test"}, timeout=20))
    print("    transfer status:", tr.get("status", "failed"))

    env = open(".env").read()
    for key, val in (("OBP_BANK_ID", BANK), ("OBP_ACCOUNT_ID", accounts[0]),
                     ("OBP_TO_BANK_ID", BANK), ("OBP_TO_ACCOUNT_ID", accounts[1])):
        if re.search(rf"^{key}=", env, flags=re.M):
            env = re.sub(rf"^{key}=.*$", f"{key}={val}", env, flags=re.M)
        else:
            env += f"\n{key}={val}"
    open(".env", "w").write(env.rstrip("\n") + "\n")
    print("OK  .env updated with the two account IDs. Restart ./run.sh and pick 'Stripe + OBP'.")


if __name__ == "__main__":
    main()
