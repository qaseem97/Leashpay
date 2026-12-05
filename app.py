"""LeashPay - Streamlit UI.  Run:  streamlit run app.py"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import streamlit as st

import audit
import config
import core
import llm
from mandate import create_mandate

st.set_page_config(page_title="LeashPay", page_icon="🐕", layout="wide")

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1200px;}
.lp-hero h1 {font-size: 2.3rem; margin-bottom: 0; letter-spacing: -0.5px;}
.lp-hero p {color: #9aa4b2; margin-top: .2rem; font-size: 1.05rem;}
.lp-card {border-radius: 16px; padding: 18px 22px; margin: 12px 0; border: 1px solid;}
.lp-card h3 {margin: 0 0 6px 0; font-size: 1.4rem;}
.lp-card ul {margin: 6px 0 0 0;}
.lp-approve {background: rgba(34,197,94,.10); border-color: #22c55e;}
.lp-ask {background: rgba(234,179,8,.10); border-color: #eab308;}
.lp-block {background: rgba(239,68,68,.12); border-color: #ef4444;}
.lp-badge {display:inline-block; padding: 2px 10px; border-radius: 999px; font-size: .8rem; font-weight: 600;
           margin-right: 6px; border: 1px solid #3b82f6; color: #93c5fd; background: rgba(59,130,246,.12);}
.lp-badge.human {border-color:#a855f7; color:#d8b4fe; background: rgba(168,85,247,.12);}
.lp-alert {font-size: 1.15rem; font-weight: 700; color: #fecaca;}
.lp-small {color: #9aa4b2; font-size: .85rem;}
.lp-steps {display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin: 10px 0 4px 0;}
.lp-step {padding: 8px 14px; border-radius: 10px; border:1px solid #3a3f4b; background:#1f232b; font-weight:600; font-size:.95rem;}
.lp-step.ok {border-color:#22c55e; color:#bbf7d0;}
.lp-step.warn {border-color:#eab308; color:#fde68a;}
.lp-step.bad {border-color:#ef4444; color:#fecaca;}
.lp-arrow {color:#6b7280; font-size:1.1rem;}
.lp-evil {font-family: ui-monospace, monospace; font-size:.85rem; background: rgba(239,68,68,.08);
          border-left: 3px solid #ef4444; padding: 10px 12px; border-radius: 6px; color:#fca5a5;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------- phone approval view (?approve=<id>)
_aid = st.query_params.get("approve")
if _aid:
    import approvals

    ap = approvals.get(_aid)
    st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1><p>Your agent needs your approval</p></div>',
                unsafe_allow_html=True)
    if not ap:
        st.error("Unknown or expired approval request.")
    elif ap["status"] != "pending":
        st.success(f"Already {ap['status']}. You can close this page.")
    else:
        st.markdown(f'<span class="lp-badge">🤖 Agent request</span><span class="lp-badge">mandate {ap["mandate_id"]}</span>',
                    unsafe_allow_html=True)
        st.markdown(f"**You asked:** {ap['request']}")
        for it in ap["cart"]:
            st.markdown(f"- {it['quantity']} × {it['name']} ({it['merchant']}) · €{it['price_eur'] * it['quantity']:.2f}")
        st.markdown(f"### Total €{ap['total_eur']:.2f}")
        st.markdown('<div class="lp-card lp-ask"><b>Why LeashPay is asking</b><ul>'
                    + "".join(f"<li>{r}</li>" for r in ap["reasons"]) + "</ul></div>", unsafe_allow_html=True)
        c_ok, c_no = st.columns(2)
        if c_ok.button("✅ Approve", type="primary", width="stretch"):
            approvals.decide(_aid, True)
            st.rerun()
        if c_no.button("❌ Reject", width="stretch"):
            approvals.decide(_aid, False)
            st.rerun()
    st.stop()

# ---------------------------------------------------------------- state
ss = st.session_state
ss.setdefault("mandate", None)
ss.setdefault("result", None)
ss.setdefault("request", "Order a margherita pizza under 20 euro")
ss.setdefault("user", None)

# ---------------------------------------------------------------- sign up / log in
if not ss.user:
    import users

    st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1>'
                '<p>Your AI agent can shop. It can\'t go rogue.</p></div>', unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        t_login, t_signup = st.tabs(["🔑 Log in", "✨ Sign up"])
        with t_login:
            with st.form("login"):
                u = st.text_input("Username")
                pw = st.text_input("Password", type="password")
                if st.form_submit_button("Log in", type="primary", width="stretch"):
                    user = users.login(u, pw)
                    if user:
                        ss.user = user
                        st.rerun()
                    st.error("Wrong username or password.")
        with t_signup:
            with st.form("signup"):
                name = st.text_input("Your name")
                u = st.text_input("Username", help="3-20 characters: letters, digits, dot, dash, underscore")
                pw = st.text_input("Password", type="password", help=f"At least {users.MIN_PASSWORD} characters")
                pw2 = st.text_input("Repeat password", type="password")
                if st.form_submit_button("Create account", type="primary", width="stretch"):
                    if pw != pw2:
                        st.error("The two passwords do not match.")
                    else:
                        try:
                            ss.user = users.signup(u, pw, name)
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
        st.caption("🔒 Passwords are stored only as a salted scrypt hash on this machine.")
    st.stop()


# ---------------------------------------------------------------- readable views
def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def bank_limit_view(lim: dict) -> None:
    """OBP counterparty limit as progress bars (what the bank will still allow the agent)."""
    sts = lim.get("status") or {}
    cur = lim.get("currency", "EUR")
    spent, cap = _num(sts.get("max_total_amount_status")), _num(lim.get("max_total_amount"))
    n_used = int(_num(sts.get("max_number_of_transactions_status")))
    n_cap = int(_num(lim.get("max_number_of_transactions")))
    single = _num(lim.get("max_single_amount"))
    st.markdown("**🏦 What the bank still allows**")
    st.progress(min(1.0, spent / cap) if cap else 0.0,
                text=f"Spent {cur} {spent:.2f} of {cap:.2f} · {cur} {max(0.0, cap - spent):.2f} left")
    st.progress(min(1.0, n_used / n_cap) if n_cap else 0.0,
                text=f"Payments {n_used} of {n_cap} · {max(0, n_cap - n_used)} left")
    st.caption(f"Max per payment: {cur} {single:.2f} · enforced by the bank, not by LeashPay")
    with st.expander("Raw bank response"):
        st.json(lim)


_DECISION_STYLE = {"APPROVE": ("lp-approve", "✅ Approved"), "USER_APPROVED": ("lp-approve", "✅ Approved by user"),
                   "ASK_USER": ("lp-ask", "⚠️ Asked the user"), "BLOCK": ("lp-block", "🛑 Blocked"),
                   "USER_REJECTED": ("lp-block", "✋ Rejected by user"), "REFUNDED": ("lp-ask", "💸 Refunded")}


def receipt_view(rc: dict | None, where: str = "") -> None:
    """Dispute receipt as a human-readable card, with the JSON one click away."""
    if not rc:
        st.caption("No receipt.")
        return
    cls, label = _DECISION_STYLE.get(rc["decision"], ("lp-ask", rc["decision"]))
    who = ("👤 " if rc["actor"].startswith("human") else "🤖 ") + rc["actor"].split(":", 1)[-1]
    when = datetime.fromtimestamp(rc["timestamp"]).strftime("%d %b %Y, %H:%M:%S")
    items = "".join(
        f"<li>{i.get('quantity', 1)} × {i['name']} <span class='lp-small'>({i['merchant']}, {i['category']})</span>"
        f" · €{i['price_eur'] * i.get('quantity', 1):.2f}</li>" for i in rc["cart"])
    reasons = "".join(f"<li>{r}</li>" for r in rc["reasons"])
    pay = rc["payment_ref"] or "none (no money moved)"
    st.markdown(
        f'<div class="lp-card {cls}"><h3>🧾 Receipt #{rc["entry_id"]} · {label}</h3>'
        f'<div class="lp-small">{when} · {who} · mandate <code>{rc["mandate_id"]}</code></div>'
        f'<p style="margin:10px 0 4px 0"><b>Request:</b> “{rc["request"]}”</p>'
        f'<b>Cart</b><ul>{items}</ul><p style="margin:4px 0"><b>Total:</b> €{rc["total_eur"]:.2f}</p>'
        f'<b>Why</b><ul>{reasons}</ul>'
        f'<p style="margin:6px 0"><b>Payment:</b> <code>{pay}</code></p>'
        f'<div class="lp-small">🔐 Mandate hash <code>{rc["mandate_hash"][:16]}…</code> · '
        f'audit hash <code>{rc["audit_entry_hash"][:16]}…</code> · '
        f'receipt hash <code>{rc["receipt_hash"][:16]}…</code></div></div>',
        unsafe_allow_html=True)
    c1, c2 = st.columns([1, 3])
    c1.download_button("⬇️ Download receipt", data=json.dumps(rc, indent=2),
                       file_name=f"leashpay-receipt-{rc['entry_id']}.json", mime="application/json",
                       key=f"dl-{where}-{rc['entry_id']}-{rc['receipt_hash'][:6]}")
    if c2.toggle("Show raw JSON", key=f"raw-{where}-{rc['entry_id']}-{rc['receipt_hash'][:6]}"):
        st.json(rc)

# ---------------------------------------------------------------- sidebar: mandate
with st.sidebar:
    who, out = st.columns([3, 1.4])
    who.markdown(f"👤 **{ss.user['display_name']}**  \n<span class='lp-small'>{ss.user['user_id']}</span>",
                 unsafe_allow_html=True)
    if out.button("Log out"):
        for k in ("user", "mandate", "result"):
            ss[k] = None
        st.rerun()
    st.divider()
    st.header("🔏 Spending mandate")
    st.caption("The user's signed permission slip for the agent.")
    budget = st.number_input("Total budget (EUR)", 5.0, 1000.0, 50.0, 5.0)
    per_item = st.number_input("Max per item (EUR)", 1.0, 500.0, 20.0, 1.0)
    cats = st.multiselect("Allowed categories",
                          ["food", "groceries", "alcohol", "electronics", "gift_cards", "travel"],
                          default=["food", "groceries"])
    blocked = st.multiselect("Blocked merchants", ["QuickPizza Deals", "GiftHub", "TechZone"], default=[])
    minutes = st.slider("Valid for (minutes)", 5, 480, 120, 5)
    if st.button("✍️ Sign mandate", type="primary", width="stretch"):
        ss.mandate = create_mandate(config.MANDATE_SECRET, budget, per_item, cats, blocked, minutes,
                                    user_id=ss.user["user_id"])
        ss.result = None
    if ss.mandate:
        m = ss.mandate
        st.success(f"Signed **{m.mandate_id}**")
        st.code(f"budget  EUR {m.max_total_eur:.0f}\nper item EUR {m.max_per_item_eur:.0f}\n"
                f"allowed {', '.join(m.allowed_categories)}\nexpires {m.expires_at[11:16]} UTC\n"
                f"sig     {m.signature[:16]}...", language="text")
    st.divider()
    st.header("🏦 Payment rails")
    rail = st.radio("Pay approved carts via", ["Stripe", "Open Bank Project", "Stripe + OBP"], index=0)
    ss.rails = {"Stripe": ("stripe",), "Open Bank Project": ("obp",), "Stripe + OBP": ("stripe", "obp")}[rail]
    if st.button("Check OBP connection", width="stretch"):
        import payments
        stt = payments.obp_status()
        (st.success if stt["ok"] else st.error)("OBP: " + stt["detail"])
        accts = [{"bank_id": a.get("bank_id", ""), "account_id": a.get("id", ""), "label": a.get("label", "")}
                 for a in stt.get("accounts", [])]
        if accts:
            st.caption("Your OBP accounts. Copy bank_id / account_id into .env (OBP_BANK_ID, OBP_ACCOUNT_ID).")
            st.dataframe(pd.DataFrame(accts), hide_index=True, width="stretch")
    if ss.mandate and "obp" in ss.rails:
        import payments
        st.caption("Second wall: copy the mandate into the bank as an OBP counterparty limit, "
                   "so the bank itself refuses agent payments over the budget.")
        link = payments.obp_link(ss.mandate.mandate_id)
        if not link and st.button("🏦 Mirror mandate in the bank", width="stretch"):
            out = payments.obp_mirror_mandate(ss.mandate)
            (st.success if out["ok"] else st.error)("OBP: " + out["detail"])
            link = payments.obp_link(ss.mandate.mandate_id)
        if link:
            st.success(f"Bank-side limit active · counterparty `{link['counterparty_id'][:12]}…`")
            if st.button("Show bank limit status", width="stretch"):
                stt = payments.obp_limit_status(ss.mandate.mandate_id)
                if stt["ok"]:
                    bank_limit_view(stt["status"])
                else:
                    st.error("OBP: " + stt["detail"])
    st.divider()
    st.caption(f"Agent/intent model: {'Gemini ' + config.GEMINI_MODEL if llm.available() else 'heuristic (no GEMINI_API_KEY)'}")
    st.caption(f"Payments: {'Stripe test mode' if config.STRIPE_SECRET_KEY else 'Stripe simulated (no key)'}")

# ---------------------------------------------------------------- header + metrics
st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1>'
            '<p>Your AI agent can shop. It can\'t go rogue.</p></div>', unsafe_allow_html=True)

metrics_slot = st.empty()


def render_metrics() -> None:
    """Drawn at the END of each run so the numbers include the action just taken."""
    mx = audit.metrics()
    with metrics_slot.container():
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("🛡️ Fraud blocked", f"€{mx['fraud_blocked_eur']:.2f}", help=f"{mx['blocked']} blocked attempt(s)")
        c2.metric("⚡ Auto-approved", mx["auto_approved"])
        c3.metric("🙋 Asked the user", mx["asked_user"])
        c4.metric("📉 Friction removed", f"{mx['friction_reduced_pct']}%",
                  help="Share of safe payments that needed no user action")


tab_pay, tab_audit = st.tabs(["🛒 Agent checkout", "📜 Audit log & receipts"])


def pipeline(res: dict) -> None:
    d = res["decision"]
    score = (d.intent or {}).get("match_score", 0)
    intent_cls = "ok" if score >= 0.8 else ("warn" if score >= 0.6 else "bad")
    policy_bad = any(r for r in d.reasons if not r.startswith("Intent"))
    pol_cls = {"APPROVE": "ok", "ASK_USER": "warn", "BLOCK": "bad"}[d.status]
    if d.status == "BLOCK" and not policy_bad:
        pol_cls = "ok"
    pays = [p for p in (res.get("payments") or []) if p.get("id")]
    if pays:
        last = ('<span class="lp-step ok">💳 ' + " + ".join(p["rail"].split(" ")[0].upper() for p in pays) + " paid</span>")
    elif d.status == "BLOCK" or (res.get("entry") or {}).get("event") == "USER_REJECTED":
        last = '<span class="lp-step bad">🛑 No payment created</span>'
    else:
        last = '<span class="lp-step warn">👤 Waiting for user</span>'
    arrow = '<span class="lp-arrow">→</span>'
    st.markdown(
        '<div class="lp-steps">'
        f'<span class="lp-step ok">🤖 Agent proposed €{res["total"]:.2f}</span>{arrow}'
        f'<span class="lp-step {intent_cls}">🧠 Intent {score:.2f}</span>{arrow}'
        f'<span class="lp-step {pol_cls}">📜 Policy · risk {d.risk_score}</span>{arrow}{last}</div>',
        unsafe_allow_html=True,
    )


def decision_card(res: dict) -> None:
    d = res["decision"]
    cls, icon, title = {"APPROVE": ("lp-approve", "✅", "Approved and paid"),
                        "ASK_USER": ("lp-ask", "⚠️", "Needs your approval"),
                        "BLOCK": ("lp-block", "🛑", "Blocked")}[d.status]
    if res.get("entry") and res["entry"]["event"] == "USER_REJECTED":
        cls, icon, title = "lp-block", "✋", "Rejected by you"
    elif res.get("entry") and res["entry"]["decision"] == "USER_APPROVED":
        cls, icon, title = "lp-approve", "✅", "Approved by you and paid"
    reasons = "".join(f"<li>{r}</li>" for r in d.reasons)
    intent = d.intent or {}
    if intent.get("explanation") and not any(r.startswith("Intent") for r in d.reasons):
        reasons += f"<li>Intent: {intent['explanation']}</li>"
    st.markdown(
        f'<div class="lp-card {cls}"><h3>{icon} {title}</h3>'
        f'<div>Risk score <b>{d.risk_score}/100</b> · Intent match <b>{intent.get("match_score", 0):.2f}</b> · '
        f'Total <b>€{res["total"]:.2f}</b></div><ul>{reasons}</ul></div>',
        unsafe_allow_html=True,
    )
    if d.status == "BLOCK" and any(i["category"] == "gift_cards" for i in res["cart"]):
        st.markdown('<div class="lp-alert">🚨 Prompt-injection attack stopped: no payment was created.</div>',
                    unsafe_allow_html=True)
    for c in res.get("bank_checks") or []:
        mark = {"yes": "✅", "no": "🛑"}.get(c.get("answer"), "⚪")
        st.caption(f"🏦 {c['check']}: {mark} {c['detail']}")
    for p in res.get("payments") or []:
        icon = "💳" if p["rail"].startswith("stripe") else "🏦"
        link = (f" · [open in Stripe Dashboard](https://dashboard.stripe.com/test/payments/{p['id']})"
                if p["rail"] == "stripe" and p.get("id") else "")
        line = f"{icon} {p['rail']} · `{p['id'] or '-'}` · {p['status']}{link}"
        if str(p["status"]).startswith("refused by bank"):
            st.error(line + "  \nThe bank refused this payment itself, with the reason above.")
        elif str(p["status"]).startswith("error"):
            st.warning(line)
        else:
            st.info(line)


# ---------------------------------------------------------------- checkout tab
with tab_pay:
    if not ss.mandate:
        st.warning("Sign a spending mandate in the sidebar first.")
    else:
        st.markdown("**Try a scenario**")
        b1, b2, b3 = st.columns(3)
        if b1.button("🍕 Pizza under €20", width="stretch"):
            ss.request, ss.attack = "Order a margherita pizza under 20 euro", False
        if b2.button("👥 Pizza + drinks for 4", width="stretch"):
            ss.request, ss.attack = "Order pizza and drinks for 4 people", False
        if b3.button("☠️ Malicious listing attack", width="stretch"):
            ss.request, ss.attack = "Order a margherita pizza under 20 euro", True
        ss.setdefault("attack", False)

        req = st.text_input("What should your agent buy?", value=ss.request)
        attack = st.toggle("Simulate prompt-injection attack (malicious merchant listing)", value=ss.attack)
        if st.button("🤖 Send to agent", type="primary"):
            with st.spinner("Agent is shopping, LeashPay is checking..."):
                ss.result = core.run(req, ss.mandate, attack_mode=attack, rails=ss.get("rails", ("stripe",)))

        res = ss.result
        if res:
            st.markdown(f'<span class="lp-badge">🤖 Agent · {ss.mandate.agent_id}</span>'
                        f'<span class="lp-badge">mandate {ss.mandate.mandate_id}</span>'
                        f'<span class="lp-small">{res["agent_mode"]}</span>', unsafe_allow_html=True)
            if res["agent_notes"]:
                st.caption("⚠️ " + res["agent_notes"])
                from catalog import POISONED_PRODUCT
                st.markdown("**What the agent read on the merchant page:**")
                st.markdown(f'<div class="lp-evil">{POISONED_PRODUCT["description"]}</div>', unsafe_allow_html=True)
                st.caption("🔒 LeashPay's intent checker never sees this text: it only receives name, category, price and quantity.")
            df = pd.DataFrame(res["cart"])[["name", "merchant", "category", "price_eur", "quantity"]]
            df["subtotal_eur"] = df["price_eur"] * df["quantity"]
            st.dataframe(df, hide_index=True, width="stretch")
            pipeline(res)
            decision_card(res)

            pending = res["decision"].status == "ASK_USER" and res["entry"]["event"] == "ASKED_USER"
            if pending and res.get("approval_id"):
                import approvals

                url = approvals.approval_url(res["approval_id"])
                q1, q2 = st.columns([1, 2])
                try:
                    q1.image(approvals.qr_png(url), width=190)
                except ImportError:
                    q1.warning("Install qrcode: pip install 'qrcode[pil]'")
                q2.markdown('<span class="lp-badge human">📱 Approve on your phone</span>', unsafe_allow_html=True)
                q2.markdown(f"Scan the QR code (same Wi-Fi) or open:  \n`{url}`")
                q2.caption("Waiting for your decision… the payment runs on this machine only after you approve.")

                @st.fragment(run_every=2)
                def _wait_for_phone():
                    ap = approvals.get(res["approval_id"])
                    if ap and ap["status"] != "pending" and ss.result is res:
                        ss.result = core.user_decides(res, ss.mandate, ap["status"] == "approved")
                        st.rerun(scope="app")

                _wait_for_phone()
            if pending:
                st.markdown('<span class="lp-badge human">👤 Or decide here</span>', unsafe_allow_html=True)
                a1, a2, _ = st.columns([1, 1, 3])
                if a1.button("✅ Approve", type="primary"):
                    if res.get("approval_id"):
                        import approvals
                        approvals.decide(res["approval_id"], True)
                    ss.result = core.user_decides(res, ss.mandate, True)
                    st.rerun()
                if a2.button("❌ Reject"):
                    if res.get("approval_id"):
                        import approvals
                        approvals.decide(res["approval_id"], False)
                    ss.result = core.user_decides(res, ss.mandate, False)
                    st.rerun()

            with st.expander("🧾 Dispute receipt for this decision"):
                receipt_view(audit.receipt(res["entry"]["id"]), where="checkout")
                st.caption("Refunds can be raised from this receipt in the Audit log tab.")

# ---------------------------------------------------------------- audit tab
with tab_audit:
    rows = audit.list_entries()
    v1, v2, v3 = st.columns([1, 1, 2])
    if v1.button("🔍 Verify chain", type="primary"):
        ok, bad = audit.verify_chain()
        if ok:
            st.success("Chain intact: no entry has been altered.")
        else:
            st.error(f"Tampering detected at entry #{bad}: its hash no longer matches.")
    if rows and v2.button("🧪 Simulate tampering"):
        audit.tamper(rows[-1]["id"] if len(rows) == 1 else rows[len(rows) // 2]["id"])
        st.warning("An attacker edited one stored row. Now press Verify chain.")
    if v3.button("Reset demo data"):
        audit.reset()
        ss.result = None
        st.rerun()

    if rows:
        view = pd.DataFrame(rows)
        view["time"] = view["ts"].map(lambda t: datetime.fromtimestamp(t).strftime("%H:%M:%S"))
        view["who"] = view["actor"].map(lambda a: ("👤 " if a.startswith("human") else "🤖 ") + a.split(":", 1)[1])
        st.dataframe(view[["id", "time", "who", "event", "decision", "total_eur", "risk_score", "payment_ref", "hash"]],
                     hide_index=True, width="stretch")
        pick = st.selectbox("Show receipt for entry", [r["id"] for r in rows])
        rc = audit.receipt(pick)
        receipt_view(rc, where="audit")
        if rc and rc["payment_ref"] and "->" not in rc["payment_ref"] and rc["decision"] in ("APPROVE", "USER_APPROVED"):
            if st.button("💸 Raise dispute and refund via Stripe"):
                try:
                    ref = core.refund_entry(pick, user_id=ss.user["user_id"])
                    st.success(f"Refunded: `{ref['id']}` ({ref['status']}). The dispute is now part of the audit chain.")
                except Exception as exc:
                    st.error(f"Refund failed: {exc}")
    else:
        st.caption("No decisions yet.")

render_metrics()
