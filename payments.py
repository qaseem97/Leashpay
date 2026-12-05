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


def stripe_refund(payment_intent_id: str, reason: str = "requested_by_customer") -> dict:
    """Refund a test-mode PaymentIntent (used when a dispute is raised from a receipt)."""
    if payment_intent_id.startswith("pi_sim_") or not config.STRIPE_SECRET_KEY:
        return {"rail": "stripe (simulated)", "id": "re_sim_" + uuid.uuid4().hex[:12], "status": "succeeded"}
    import stripe

    stripe.api_key = config.STRIPE_SECRET_KEY
    r = stripe.Refund.create(payment_intent=payment_intent_id, reason=reason,
                             metadata={"source": "leashpay_dispute"})
    return {"rail": "stripe", "id": r.id, "status": r.status}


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

    def _acct(self, bank_id: str, account_id: str) -> str:
        return f"{self.base}/obp/{self.v}/banks/{bank_id}/accounts/{account_id}"

    def _send(self, method: str, url: str, **kw) -> dict:
        r = requests.request(method, url, headers=self._h(), timeout=20, **kw)
        if not r.ok:
            raise OBPError(_obp_message(r))
        return r.json()

    def pay(self, bank_id: str, account_id: str, to_bank_id: str, to_account_id: str,
            amount_eur: float, description: str) -> dict:
        url = (f"{self._acct(bank_id, account_id)}/{config.OBP_VIEW_ID}/"
               f"transaction-request-types/SANDBOX_TAN/transaction-requests")
        body = {"to": {"bank_id": to_bank_id, "account_id": to_account_id},
                "value": {"currency": "EUR", "amount": f"{amount_eur:.2f}"},
                "description": description[:100]}
        return self._send("POST", url, json=body)

    # ---- bank-side guard rails ------------------------------------------
    def funds_available(self, bank_id: str, account_id: str, amount_eur: float) -> str:
        """PSD2 Confirmation of Funds: returns 'yes' or 'no'."""
        url = f"{self._acct(bank_id, account_id)}/{config.OBP_VIEW_ID}/funds-available"
        return str(self._send("GET", url, params={"amount": f"{amount_eur:.2f}", "currency": "EUR"})
                   .get("answer", "")).lower()

    def create_counterparty(self, bank_id: str, account_id: str, name: str,
                            to_bank_id: str, to_account_id: str) -> dict:
        url = f"{self._acct(bank_id, account_id)}/{config.OBP_VIEW_ID}/counterparties"
        # The sandbox rejects descriptions over ~36 chars (its error text wrongly says 2000), so keep both short.
        body = {"name": name[:30], "description": "LeashPay agent merchant", "currency": "EUR",
                "is_beneficiary": True, "bespoke": [],
                "other_bank_routing_scheme": "OBP", "other_bank_routing_address": to_bank_id,
                "other_account_routing_scheme": "OBP", "other_account_routing_address": to_account_id,
                "other_account_secondary_routing_scheme": "", "other_account_secondary_routing_address": "",
                "other_branch_routing_scheme": "", "other_branch_routing_address": ""}
        return self._send("POST", url, json=body)

    def _limits_url(self, bank_id: str, account_id: str, counterparty_id: str) -> str:
        return (f"{self._acct(bank_id, account_id)}/views/{config.OBP_VIEW_ID}/"
                f"counterparties/{counterparty_id}")

    def create_counterparty_limit(self, bank_id: str, account_id: str, counterparty_id: str,
                                  limit: dict) -> dict:
        return self._send("POST", self._limits_url(bank_id, account_id, counterparty_id) + "/limits", json=limit)

    def counterparty_limit_status(self, bank_id: str, account_id: str, counterparty_id: str) -> dict:
        return self._send("GET", self._limits_url(bank_id, account_id, counterparty_id) + "/limit-status")

    def pay_counterparty(self, bank_id: str, account_id: str, counterparty_id: str, amount_eur: float,
                         description: str, attributes: list[dict]) -> dict:
        """COUNTERPARTY transaction request: the bank enforces the counterparty limit on it."""
        url = (f"{self._acct(bank_id, account_id)}/{config.OBP_VIEW_ID}/"
               f"transaction-request-types/COUNTERPARTY/transaction-requests")
        body = {"to": {"counterparty_id": counterparty_id},
                "value": {"currency": "EUR", "amount": f"{amount_eur:.2f}"},
                "description": description[:100], "charge_policy": "SHARED",
                "attributes": attributes}
        return self._send("POST", url, json=body)


class OBPError(RuntimeError):
    """An OBP API call was refused; the message is the bank's own error text."""


def _obp_message(r: requests.Response) -> str:
    try:
        msg = r.json().get("message") or r.text
    except ValueError:
        msg = r.text
    return f"HTTP {r.status_code}: {str(msg)[:200]}"


def mandate_limit(mandate) -> dict:
    """The mandate expressed as an OBP counterparty limit (the bank-side copy of the leash)."""
    total = f"{mandate.max_total_eur:.2f}"
    return {"currency": "EUR", "max_single_amount": total,
            "max_monthly_amount": total, "max_yearly_amount": total, "max_total_amount": total,
            "max_number_of_monthly_transactions": config.OBP_MAX_TRANSACTIONS,
            "max_number_of_yearly_transactions": config.OBP_MAX_TRANSACTIONS,
            "max_number_of_transactions": config.OBP_MAX_TRANSACTIONS}


def payment_attributes(metadata: dict) -> list[dict]:
    """Tags carried by the bank payment, so the bank knows an agent initiated it and under which mandate."""
    names = {"mandate_id": "LEASHPAY_MANDATE_ID", "agent_id": "LEASHPAY_AGENT_ID", "initiator": "INITIATED_BY",
             "decision": "LEASHPAY_DECISION", "risk_score": "LEASHPAY_RISK_SCORE"}
    return [{"name": n, "attribute_type": "STRING", "value": str(metadata[k])[:250]}
            for k, n in names.items() if k in metadata]


def obp_configured() -> bool:
    return all([config.OBP_USERNAME, config.OBP_PASSWORD, config.OBP_CONSUMER_KEY,
                config.OBP_BANK_ID, config.OBP_ACCOUNT_ID, config.OBP_TO_BANK_ID, config.OBP_TO_ACCOUNT_ID])


# mandate_id -> {"counterparty_id", "limit"}: which OBP counterparty carries this mandate's bank-side limit
_mandate_links: dict[str, dict] = {}


def obp_link(mandate_id: str) -> dict | None:
    return _mandate_links.get(mandate_id)


def obp_mirror_mandate(mandate) -> dict:
    """Copy the mandate into the bank: a counterparty for the merchant plus a counterparty limit
    equal to the mandate budget. Afterwards the bank itself refuses agent payments over the leash."""
    if not obp_configured():
        return {"ok": False, "detail": "OBP is not configured in .env"}
    try:
        c = OBPClient()
        cp_id = config.OBP_COUNTERPARTY_ID
        if not cp_id:
            try:
                cp = c.create_counterparty(config.OBP_BANK_ID, config.OBP_ACCOUNT_ID,
                                           f"LeashPay {mandate.mandate_id}",
                                           config.OBP_TO_BANK_ID, config.OBP_TO_ACCOUNT_ID)
            except OBPError as exc:
                raise OBPError(f"create counterparty: {exc}") from exc
            cp_id = cp["counterparty_id"]
        try:
            limit = c.create_counterparty_limit(config.OBP_BANK_ID, config.OBP_ACCOUNT_ID, cp_id,
                                                mandate_limit(mandate))
        except OBPError as exc:
            raise OBPError(f"create counterparty limit: {exc}") from exc
        _mandate_links[mandate.mandate_id] = {"counterparty_id": cp_id, "limit": limit}
        return {"ok": True, "detail": f"bank limit EUR {mandate.max_total_eur:.2f} on counterparty {cp_id}",
                "counterparty_id": cp_id, "limit": limit}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)[:200]}


def obp_limit_status(mandate_id: str) -> dict:
    link = obp_link(mandate_id)
    if not link:
        return {"ok": False, "detail": "mandate is not mirrored in OBP yet"}
    try:
        st = OBPClient().counterparty_limit_status(config.OBP_BANK_ID, config.OBP_ACCOUNT_ID,
                                                   link["counterparty_id"])
        return {"ok": True, "detail": "limit status from the bank", "status": st}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)[:200]}


def obp_funds_check(amount_eur: float) -> dict:
    """Confirmation of Funds before paying. answer: 'yes' / 'no' / None when it could not be checked."""
    if not obp_configured():
        return {"answer": None, "detail": "OBP not configured"}
    try:
        ans = OBPClient().funds_available(config.OBP_BANK_ID, config.OBP_ACCOUNT_ID, amount_eur)
        return {"answer": ans, "detail": f"bank says funds available: {ans}"}
    except Exception as exc:
        return {"answer": None, "detail": f"funds check failed: {str(exc)[:150]}"}


def obp_pay(amount_eur: float, description: str, metadata: dict | None = None) -> dict:
    """Bank transfer through the OBP sandbox (open banking rail).

    If the mandate was mirrored into OBP, pay the limited counterparty (the bank enforces the limit
    and the payment carries the mandate tags); otherwise fall back to a plain SANDBOX_TAN transfer."""
    if not obp_configured():
        return {"rail": "obp (not configured)", "id": "", "status": "skipped"}
    metadata = metadata or {}
    link = obp_link(metadata.get("mandate_id", ""))
    try:
        c = OBPClient()
        if link:
            tr = c.pay_counterparty(config.OBP_BANK_ID, config.OBP_ACCOUNT_ID, link["counterparty_id"],
                                    amount_eur, description, payment_attributes(metadata))
            rail = "obp counterparty (bank-limited)"
        else:
            tr = c.pay(config.OBP_BANK_ID, config.OBP_ACCOUNT_ID, config.OBP_TO_BANK_ID,
                       config.OBP_TO_ACCOUNT_ID, amount_eur, description)
            rail = "obp sandbox_tan"
        return {"rail": rail, "id": tr.get("id", ""), "status": tr.get("status", "submitted")}
    except OBPError as exc:
        return {"rail": "obp", "id": "", "status": f"refused by bank: {exc}"}
    except Exception as exc:
        return {"rail": "obp", "id": "", "status": f"error: {str(exc)[:120]}"}


def obp_status() -> dict:
    """Connection check for the UI: login + number of accounts."""
    if not (config.OBP_USERNAME and config.OBP_PASSWORD and config.OBP_CONSUMER_KEY):
        return {"ok": False, "detail": "OBP credentials missing in .env"}
    try:
        c = OBPClient()
        c.login()
        accounts = c.my_accounts().get("accounts", [])
        return {"ok": True, "detail": f"logged in, {len(accounts)} account(s)", "accounts": accounts}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)[:150]}


def pay(amount_eur: float, description: str, metadata: dict, rails: tuple[str, ...] = ("stripe",)) -> list[dict]:
    """Execute an APPROVED payment on the chosen rails. Never called for blocked carts."""
    out = []
    if "stripe" in rails:
        out.append(stripe_pay(amount_eur, description, metadata))
    if "obp" in rails:
        out.append(obp_pay(amount_eur, description, metadata))
    return out


if __name__ == "__main__":
    c = OBPClient()
    print("token ok:", bool(c.login()))
    print(c.my_accounts())
