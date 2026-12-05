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
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------- state
ss = st.session_state
ss.setdefault("mandate", None)
ss.setdefault("result", None)
ss.setdefault("request", "Order a margherita pizza under 20 euro")

# ---------------------------------------------------------------- sidebar: mandate
with st.sidebar:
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
        ss.mandate = create_mandate(config.MANDATE_SECRET, budget, per_item, cats, blocked, minutes)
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
                    st.json(stt["status"])
                else:
                    st.error("OBP: " + stt["detail"])
    st.divider()
    st.caption(f"Agent/intent model: {'Gemini ' + config.GEMINI_MODEL if llm.available() else 'heuristic (no GEMINI_API_KEY)'}")
    st.caption(f"Payments: {'Stripe test mode' if config.STRIPE_SECRET_KEY else 'Stripe simulated (no key)'}")

# ---------------------------------------------------------------- header + metrics
st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1>'
            '<p>Your AI agent can shop. It can\'t go rogue.</p></div>', unsafe_allow_html=True)

mx = audit.metrics()
c1, c2, c3, c4 = st.columns(4)
c1.metric("🛡️ Fraud blocked", f"€{mx['fraud_blocked_eur']:.2f}", f"{mx['blocked']} attempts", delta_color="off")
c2.metric("⚡ Auto-approved", mx["auto_approved"])
c3.metric("🙋 Asked the user", mx["asked_user"])
c4.metric("📉 Friction removed", f"{mx['friction_reduced_pct']}%", help="Share of safe payments that needed no user action")

tab_pay, tab_audit = st.tabs(["🛒 Agent checkout", "📜 Audit log & receipts"])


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
        line = f"{icon} {p['rail']} · `{p['id'] or '-'}` · {p['status']}"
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
            df = pd.DataFrame(res["cart"])[["name", "merchant", "category", "price_eur", "quantity"]]
            df["subtotal_eur"] = df["price_eur"] * df["quantity"]
            st.dataframe(df, hide_index=True, width="stretch")
            decision_card(res)

            pending = res["decision"].status == "ASK_USER" and res["entry"]["event"] == "ASKED_USER"
            if pending:
                st.markdown('<span class="lp-badge human">👤 Human decision required</span>', unsafe_allow_html=True)
                a1, a2, _ = st.columns([1, 1, 3])
                if a1.button("✅ Approve", type="primary"):
                    ss.result = core.user_decides(res, ss.mandate, True)
                    st.rerun()
                if a2.button("❌ Reject"):
                    ss.result = core.user_decides(res, ss.mandate, False)
                    st.rerun()

            with st.expander("🧾 Dispute receipt for this decision"):
                st.json(audit.receipt(res["entry"]["id"]))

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
        st.json(audit.receipt(pick))
    else:
        st.caption("No decisions yet.")
