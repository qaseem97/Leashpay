"""Payment rails. Stripe (test mode) is the main rail; OBP sandbox is the second rail.

Only called AFTER LeashPay approved a cart - the agent never touches this module.
"""
from __future__ import annotations

import uuid

import requests

import config


def stripe_pay(amount_eur: float, description: str, metadata: dict) -> dict:
    """Create + confirm a test-mode PaymentIntent. Simulates if no key is set."""
    if not config.STRIPE_SECRET_KEY:
        return {"rail": "stripe (simulated - no key)", "id": "pi_sim_" + uuid.uuid4().hex[:12], "status": "succeeded"}
    if not config.STRIPE_SECRET_KEY.startswith("sk_test_"):
        raise RuntimeError("Refusing to run with a live Stripe key. Use sk_test_...")
    import stripe

    stripe.api_key = config.STRIPE_SECRET_KEY
    pi = stripe.PaymentIntent.create(
        amount=int(round(amount_eur * 100)),
        currency="eur",
        payment_method="pm_card_visa",
        confirm=True,
        automatic_payment_methods={"enabled": True, "allow_redirects": "never"},
        description=description[:200],
        metadata={k: str(v)[:450] for k, v in metadata.items()},
    )
    return {"rail": "stripe", "id": pi.id, "status": pi.status}


class OBPClient:
    """Minimal Open Bank Project sandbox client (DirectLogin)."""

    def __init__(self):
        self.base = config.OBP_BASE_URL.rstrip("/")
        self.v = config.OBP_API_VERSION
        self.token = None

    def login(self) -> str:
        r = requests.post(
            f"{self.base}/my/logins/direct",
            headers={
                "Content-Type": "application/json",
                "directlogin": f"username={config.OBP_USERNAME}, password={config.OBP_PASSWORD}, "
                               f"consumer_key={config.OBP_CONSUMER_KEY}",
            },
            timeout=20,
        )
        r.raise_for_status()
        self.token = r.json()["token"]
        return self.token

    def _h(self) -> dict:
        if not self.token:
            self.login()
        return {"Authorization": f'DirectLogin token="{self.token}"', "Content-Type": "application/json"}

    def my_accounts(self) -> dict:
        r = requests.get(f"{self.base}/obp/{self.v}/my/accounts", headers=self._h(), timeout=20)
        r.raise_for_status()
        return r.json()

    def pay(self, bank_id: str, account_id: str, to_bank_id: str, to_account_id: str,
            amount_eur: float, description: str) -> dict:
        url = (f"{self.base}/obp/{self.v}/banks/{bank_id}/accounts/{account_id}/owner/"
               f"transaction-request-types/SANDBOX_TAN/transaction-requests")
        body = {"to": {"bank_id": to_bank_id, "account_id": to_account_id},
                "value": {"currency": "EUR", "amount": f"{amount_eur:.2f}"},
                "description": description[:100]}
        r = requests.post(url, headers=self._h(), json=body, timeout=20)
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    c = OBPClient()
    print("token ok:", bool(c.login()))
    print(c.my_accounts())
