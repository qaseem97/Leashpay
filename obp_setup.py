"""One-time OBP sandbox setup for LeashPay.

Run it yourself (it logs in to OBP with the credentials in .env):

    .\\.venv\\Scripts\\python.exe obp_setup.py

What it does, all self-service on the sandbox:
  1. logs in (DirectLogin) and reads your user_id
  2. uses your own sandbox bank, or creates one (POST /my/banks, max 2 per user)
  3. grants you, in that bank only, the roles needed below
  4. creates two accounts: your wallet and a merchant ("Pizzeria Da Mario")
  5. funds your wallet with a historical transaction from the merchant account
  6. writes OBP_BANK_ID / OBP_ACCOUNT_ID / OBP_TO_BANK_ID / OBP_TO_ACCOUNT_ID into .env
  7. asks the bank "funds available for EUR 10?" as a final check

If accounts are already set in .env it only runs the final check.
"""
from __future__ import annotations

import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config
import payments

V7 = "v7.0.0"
ROLES = ("CanCreateAccount", "CanCreateHistoricalTransactionAtBank")
FUND_EUR = "500.00"
ENV_FILE = Path(__file__).with_name(".env")


class Api:
    """Thin wrapper over OBPClient for v7.0.0 calls."""

    def __init__(self):
        self.c = payments.OBPClient()

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        url = f"{self.c.base}/obp/{V7}{path}"
        kw = {} if body is None else {"json": body}
        return self.c._send(method, url, **kw)


def _ok_if_exists(exc: Exception) -> bool:
    return bool(re.search(r"already|exist|duplicate", str(exc), re.I))


def ensure_bank(api, log) -> str:
    banks = api.call("GET", "/my/banks").get("banks", [])
    if banks:
        bank_id = banks[0]["bank_id"]
        log(f"2. Using your existing sandbox bank: {bank_id}")
        return bank_id
    bank_id = api.call("POST", "/my/banks", {})["bank_id"]
    log(f"2. Created your own sandbox bank: {bank_id}")
    return bank_id


def grant_roles(api, user_id: str, bank_id: str, log) -> None:
    for role in ROLES:
        try:
            api.call("POST", f"/users/{user_id}/entitlements", {"bank_id": bank_id, "role_name": role})
            log(f"3. Granted {role} at {bank_id}")
        except payments.OBPError as exc:
            if not _ok_if_exists(exc):
                raise
            log(f"3. {role} already granted")


def create_account(api, user_id: str, bank_id: str, label: str) -> str:
    account_id = str(uuid.uuid4())
    body = {"user_id": user_id, "label": label, "product_code": "LEASHPAY",
            "balance": {"currency": "EUR", "amount": "0"}, "branch_id": "", "account_routings": []}
    out = api.call("PUT", f"/banks/{bank_id}/accounts/{account_id}", body)
    return out.get("account_id", account_id)


def fund(api, bank_id: str, from_account: str, to_account: str, amount: str) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {"from_account_id": from_account, "to_account_id": to_account,
            "value": {"currency": "EUR", "amount": amount}, "description": "LeashPay demo opening balance",
            "posted": now, "completed": now, "type": "SANDBOX_TAN", "charge_policy": "SHARED"}
    return api.call("POST", f"/banks/{bank_id}/management/historical/transactions", body).get("transaction_id", "")


def write_env(values: dict, env_file: Path = ENV_FILE) -> None:
    """Set KEY=value lines in .env, keeping every other line as it is."""
    lines = env_file.read_text(encoding="utf-8-sig").splitlines() if env_file.exists() else []
    done = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in values:
            lines[i] = f"{key}={values[key]}"
            done.add(key)
    lines += [f"{k}={v}" for k, v in values.items() if k not in done]
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_setup(api, log=print, env_file: Path = ENV_FILE) -> dict:
    user = api.call("GET", "/users/current")
    user_id = user["user_id"]
    log(f"1. Logged in as {user.get('username') or user.get('email')} (user_id {user_id})")

    bank_id = ensure_bank(api, log)
    grant_roles(api, user_id, bank_id, log)

    wallet = create_account(api, user_id, bank_id, "LeashPay user wallet")
    merchant = create_account(api, user_id, bank_id, "Pizzeria Da Mario (merchant)")
    log(f"4. Created accounts: wallet {wallet}, merchant {merchant}")

    tx = fund(api, bank_id, merchant, wallet, FUND_EUR)
    log(f"5. Funded the wallet with EUR {FUND_EUR} (transaction {tx or '-'})")

    values = {"OBP_BANK_ID": bank_id, "OBP_ACCOUNT_ID": wallet,
              "OBP_TO_BANK_ID": bank_id, "OBP_TO_ACCOUNT_ID": merchant}
    write_env(values, env_file)
    log("6. Wrote OBP_BANK_ID, OBP_ACCOUNT_ID, OBP_TO_BANK_ID, OBP_TO_ACCOUNT_ID into .env")
    return values


def final_check(log=print) -> None:
    res = payments.obp_funds_check(10.0)
    log(f"7. Funds check for EUR 10: {res['detail']}")


def main() -> int:
    if not (config.OBP_USERNAME and config.OBP_PASSWORD and config.OBP_CONSUMER_KEY):
        print("OBP_USERNAME, OBP_PASSWORD and OBP_CONSUMER_KEY must be set in .env first.")
        return 1
    if config.OBP_ACCOUNT_ID and config.OBP_TO_ACCOUNT_ID:
        print("Accounts are already set in .env; running the final check only.")
        final_check()
        return 0
    try:
        values = run_setup(Api())
    except payments.OBPError as exc:
        print(f"\nOBP refused a step: {exc}")
        print("Nothing else was changed after that step. Send this message to Claude or a mentor.")
        return 1
    for k, v in values.items():
        setattr(config, k, v)
    final_check()
    print("\nDone. Restart the app so it picks up the new .env, then choose 'Stripe + OBP'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
